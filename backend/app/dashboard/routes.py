"""Dashboard KPIs and Chart.js aggregation routes (role-scoped)."""

from datetime import date, datetime, time, timedelta
from flask import Blueprint, current_app, g, jsonify, request

from ..auth import role_required
from ..db import db_cursor
from ..rent.service import is_month_overdue

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")

STATUS_ORDER = ("Reported", "Triaged", "Scheduled", "Resolved")


def _week_buckets(today):
    """Return 8 Monday-aligned week start dates from 7 weeks ago through this week."""
    current_week_monday = today - timedelta(days=today.weekday())
    return [current_week_monday - timedelta(weeks=offset) for offset in range(7, -1, -1)]


@dashboard_bp.get("/summary")
@role_required("manager", "contractor")
def get_summary():
    """Return real database KPIs and chart datasets scoped to the viewer's role."""
    user = g.current_user
    today = date.today()
    raw_as_of = request.args.get("as_of")
    if raw_as_of and current_app.config.get("TESTING"):
        try:
            today = date.fromisoformat(raw_as_of.strip())
        except ValueError:
            return jsonify({"error": "as_of must be formatted as YYYY-MM-DD"}), 400

    current_month = date(today.year, today.month, 1)
    week_starts = _week_buckets(today)
    this_week_dt = datetime.combine(week_starts[-1], time.min)
    eight_weeks_ago_dt = datetime.combine(week_starts[0], time.min)
    grace_days = current_app.config["RENT_GRACE_PERIOD_DAYS"]

    with db_cursor(dictionary=True) as (_conn, cursor):
        if user["role"] == "manager":
            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM maintenance_requests WHERE status != 'Resolved'"
            )
            open_requests = cursor.fetchone()["cnt"]

            cursor.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM maintenance_requests
                WHERE status = 'Resolved' AND resolved_at >= %s
                """,
                (this_week_dt,),
            )
            resolved_this_week = cursor.fetchone()["cnt"]

            cursor.execute(
                """
                SELECT COALESCE(SUM(amount_paid), 0) AS total
                FROM rent_payments
                WHERE billing_month = %s
                """,
                (current_month,),
            )
            rent_collected = float(cursor.fetchone()["total"])

            if is_month_overdue(current_month, today=today, grace_period_days=grace_days):
                cursor.execute(
                    """
                    SELECT COUNT(*) AS cnt
                    FROM units u
                    LEFT JOIN rent_payments rp
                        ON rp.unit_id = u.id AND rp.billing_month = %s
                    WHERE u.is_archived = 0
                      AND (rp.id IS NULL OR rp.classification = 'underpaid')
                    """,
                    (current_month,),
                )
                overdue_units = cursor.fetchone()["cnt"]
            else:
                overdue_units = 0

            cursor.execute(
                "SELECT status, COUNT(*) AS cnt FROM maintenance_requests GROUP BY status"
            )
            status_map = {row["status"]: row["cnt"] for row in cursor.fetchall()}

            cursor.execute(
                """
                SELECT u.id, u.name, COUNT(ra.request_id) AS cnt
                FROM users u
                LEFT JOIN request_assignments ra ON ra.contractor_id = u.id
                WHERE u.role = 'contractor' AND u.is_active = 1
                GROUP BY u.id, u.name
                ORDER BY u.name ASC
                """
            )
            by_contractor = [
                {"id": r["id"], "name": r["name"], "count": r["cnt"]}
                for r in cursor.fetchall()
            ]

            cursor.execute(
                """
                SELECT DATE_SUB(DATE(resolved_at), INTERVAL WEEKDAY(resolved_at) DAY) AS week_start,
                       COUNT(*) AS cnt
                FROM maintenance_requests
                WHERE status = 'Resolved' AND resolved_at >= %s
                GROUP BY week_start
                """,
                (eight_weeks_ago_dt,),
            )
            weekly_counts = {
                (r["week_start"].isoformat() if hasattr(r["week_start"], "isoformat") else str(r["week_start"])): r["cnt"]
                for r in cursor.fetchall()
                if r["week_start"] is not None
            }

            return (
                jsonify(
                    {
                        "role": "manager",
                        "billing_month": current_month.isoformat()[:7],
                        "kpis": {
                            "open_requests": open_requests,
                            "overdue_units_this_month": overdue_units,
                            "requests_resolved_this_week": resolved_this_week,
                            "total_rent_collected_this_month": round(rent_collected, 2),
                        },
                        "charts": {
                            "by_status": [
                                {"status": s, "count": status_map.get(s, 0)}
                                for s in STATUS_ORDER
                            ],
                            "by_contractor": by_contractor,
                            "resolved_last_8_weeks": [
                                {
                                    "week_start": ws.isoformat(),
                                    "label": ws.strftime("%b %d"),
                                    "count": weekly_counts.get(ws.isoformat(), 0),
                                }
                                for ws in week_starts
                            ],
                        },
                    }
                ),
                200,
            )

        # Contractor-scoped dashboard (never exposes any rent data)
        cid = user["id"]
        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM maintenance_requests mr
            JOIN request_assignments ra ON ra.request_id = mr.id
            WHERE ra.contractor_id = %s AND mr.status != 'Resolved'
            """,
            (cid,),
        )
        open_requests = cursor.fetchone()["cnt"]

        cursor.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM maintenance_requests mr
            JOIN request_assignments ra ON ra.request_id = mr.id
            WHERE ra.contractor_id = %s AND mr.status = 'Resolved' AND mr.resolved_at >= %s
            """,
            (cid, this_week_dt),
        )
        resolved_this_week = cursor.fetchone()["cnt"]

        cursor.execute(
            """
            SELECT mr.status, COUNT(*) AS cnt
            FROM maintenance_requests mr
            JOIN request_assignments ra ON ra.request_id = mr.id
            WHERE ra.contractor_id = %s
            GROUP BY mr.status
            """,
            (cid,),
        )
        status_map = {row["status"]: row["cnt"] for row in cursor.fetchall()}
        total_assigned = sum(status_map.values())

        cursor.execute(
            """
            SELECT DATE_SUB(DATE(mr.resolved_at), INTERVAL WEEKDAY(mr.resolved_at) DAY) AS week_start,
                   COUNT(*) AS cnt
            FROM maintenance_requests mr
            JOIN request_assignments ra ON ra.request_id = mr.id
            WHERE ra.contractor_id = %s AND mr.status = 'Resolved' AND mr.resolved_at >= %s
            GROUP BY week_start
            """,
            (cid, eight_weeks_ago_dt),
        )
        weekly_counts = {
            (r["week_start"].isoformat() if hasattr(r["week_start"], "isoformat") else str(r["week_start"])): r["cnt"]
            for r in cursor.fetchall()
            if r["week_start"] is not None
        }

        return (
            jsonify(
                {
                    "role": "contractor",
                    "kpis": {
                        "open_requests": open_requests,
                        "requests_resolved_this_week": resolved_this_week,
                        "total_assigned": total_assigned,
                    },
                    "charts": {
                        "by_status": [
                            {"status": s, "count": status_map.get(s, 0)}
                            for s in STATUS_ORDER
                        ],
                        "resolved_last_8_weeks": [
                            {
                                "week_start": ws.isoformat(),
                                "label": ws.strftime("%b %d"),
                                "count": weekly_counts.get(ws.isoformat(), 0),
                            }
                            for ws in week_starts
                        ],
                    },
                }
            ),
            200,
        )
