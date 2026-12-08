"""Rent payment tracking, bulk processing, and CSV export routes (Manager only)."""

import csv
from datetime import date
import io
from flask import Blueprint, Response, current_app, g, jsonify, request
from mysql.connector import IntegrityError

from ..auth import role_required
from ..db import db_cursor
from .service import (
    classify_rent_payment,
    get_active_rent_alerts,
    is_month_overdue,
    parse_billing_month,
    parse_positive_money,
)

rent_bp = Blueprint("rent", __name__, url_prefix="/api/rent")


def _parse_payment_date(raw_date):
    if not raw_date:
        return date.today()
    try:
        return date.fromisoformat(str(raw_date).strip())
    except ValueError as exc:
        raise ValueError("payment_date must be formatted as YYYY-MM-DD") from exc


def _csv_safe(value):
    """Neutralize leading spreadsheet formula characters in exported CSV cells."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _build_rent_roll(cursor, month_date, grace_period_days, owner_id, today=None):
    cursor.execute(
        """
        SELECT
            u.id AS unit_id,
            u.unit_number,
            u.address,
            u.tenant_name,
            u.monthly_rent,
            rp.id AS payment_id,
            rp.expected_rent,
            rp.amount_paid,
            rp.classification,
            rp.payment_date,
            rp.notes
        FROM units u
        LEFT JOIN rent_payments rp
            ON rp.unit_id = u.id AND rp.billing_month = %s
        WHERE u.owner_id = %s AND u.is_archived = 0
        ORDER BY u.unit_number ASC
        """,
        (month_date, owner_id),
    )
    rows = cursor.fetchall()
    overdue_flag = is_month_overdue(month_date, today=today, grace_period_days=grace_period_days)

    roll = []
    summary = {
        "total_units": len(rows),
        "total_expected": 0.0,
        "total_collected": 0.0,
        "matched": 0,
        "underpaid": 0,
        "overpaid": 0,
        "unpaid": 0,
        "overdue": 0,
    }

    for r in rows:
        monthly_rent = float(r["monthly_rent"])
        summary["total_expected"] += monthly_rent

        if r["payment_id"] is not None:
            status = r["classification"]
            amount_paid = float(r["amount_paid"])
            summary["total_collected"] += amount_paid
            summary[status] += 1
        else:
            amount_paid = 0.0
            status = "overdue" if overdue_flag else "unpaid"
            summary["unpaid"] += 1
            if overdue_flag:
                summary["overdue"] += 1

        roll.append(
            {
                "unit_id": r["unit_id"],
                "unit_number": r["unit_number"],
                "address": r["address"],
                "tenant_name": r["tenant_name"],
                "monthly_rent": monthly_rent,
                "billing_month": month_date.isoformat()[:7],
                "payment_id": r["payment_id"],
                "amount_paid": amount_paid if r["payment_id"] is not None else None,
                "status": status,
                "payment_date": r["payment_date"].isoformat() if r["payment_date"] else None,
                "notes": r["notes"],
            }
        )

    summary["total_expected"] = round(summary["total_expected"], 2)
    summary["total_collected"] = round(summary["total_collected"], 2)
    return roll, summary


@rent_bp.get("/roll")
@role_required("manager")
def get_rent_roll():
    """Return active units with their payment status for a given month."""
    raw_month = request.args.get("month") or date.today().strftime("%Y-%m")
    try:
        month_date = parse_billing_month(raw_month)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    grace_days = current_app.config["RENT_GRACE_PERIOD_DAYS"]
    workspace_id = g.current_user["workspace_id"]
    with db_cursor(dictionary=True) as (_conn, cursor):
        roll, summary = _build_rent_roll(cursor, month_date, grace_days, workspace_id)

    return (
        jsonify(
            {
                "billing_month": month_date.isoformat()[:7],
                "grace_period_days": grace_days,
                "summary": summary,
                "rent_roll": roll,
            }
        ),
        200,
    )


@rent_bp.get("/payments")
@role_required("manager")
def list_payments():
    """List recorded rent payments, optionally filtered by month or unit_id."""
    raw_month = request.args.get("month")
    unit_id = request.args.get("unit_id")

    conditions = ["u.owner_id = %s"]
    params = [g.current_user["workspace_id"]]

    if raw_month:
        try:
            month_date = parse_billing_month(raw_month)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        conditions.append("rp.billing_month = %s")
        params.append(month_date)

    if unit_id:
        try:
            conditions.append("rp.unit_id = %s")
            params.append(int(unit_id))
        except ValueError:
            return jsonify({"error": "unit_id must be an integer"}), 400

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with db_cursor(dictionary=True) as (_conn, cursor):
        cursor.execute(
            f"""
            SELECT rp.id, rp.unit_id, u.unit_number, u.address, u.tenant_name,
                   rp.billing_month, rp.expected_rent, rp.amount_paid,
                   rp.classification, rp.payment_date, rp.notes,
                   rp.recorded_by, usr.name AS recorded_by_name, rp.created_at
            FROM rent_payments rp
            JOIN units u ON u.id = rp.unit_id
            JOIN users usr ON usr.id = rp.recorded_by
            {where_sql}
            ORDER BY rp.billing_month DESC, u.unit_number ASC
            """,
            tuple(params),
        )
        payments = [
            {
                "id": p["id"],
                "unit_id": p["unit_id"],
                "unit_number": p["unit_number"],
                "address": p["address"],
                "tenant_name": p["tenant_name"],
                "billing_month": p["billing_month"].isoformat()[:7],
                "expected_rent": float(p["expected_rent"]),
                "amount_paid": float(p["amount_paid"]),
                "classification": p["classification"],
                "payment_date": p["payment_date"].isoformat() if p["payment_date"] else None,
                "notes": p["notes"],
                "recorded_by": p["recorded_by"],
                "recorded_by_name": p["recorded_by_name"],
                "created_at": p["created_at"].isoformat() if p["created_at"] else None,
            }
            for p in cursor.fetchall()
        ]

    return jsonify({"payments": payments}), 200


@rent_bp.post("/payments")
@role_required("manager")
def record_payment():
    """Record a single monthly rent payment for a unit."""
    data = request.get_json(silent=True) or {}

    try:
        unit_id = int(data.get("unit_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid unit_id is required"}), 400

    try:
        month_date = parse_billing_month(data.get("billing_month"))
        amount_paid = parse_positive_money(data.get("amount_paid"), "amount_paid")
        payment_date = _parse_payment_date(data.get("payment_date"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    notes = (data.get("notes") or "").strip()[:255] or None

    workspace_id = g.current_user["workspace_id"]
    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        cursor.execute(
            "SELECT id, unit_number, monthly_rent, is_archived FROM units WHERE id = %s AND owner_id = %s",
            (unit_id, workspace_id),
        )
        unit = cursor.fetchone()
        if not unit:
            return jsonify({"error": "Unit not found"}), 404
        if unit["is_archived"]:
            return (
                jsonify(
                    {"error": "Cannot record payment for an archived unit; restore it first"}
                ),
                400,
            )

        expected_rent = unit["monthly_rent"]
        classification = classify_rent_payment(amount_paid, expected_rent)

        try:
            cursor.execute(
                """
                INSERT INTO rent_payments (
                    unit_id, billing_month, expected_rent, amount_paid,
                    classification, payment_date, recorded_by, notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    unit_id,
                    month_date,
                    expected_rent,
                    amount_paid,
                    classification,
                    payment_date,
                    g.current_user["id"],
                    notes,
                ),
            )
            payment_id = cursor.lastrowid
        except IntegrityError:
            return (
                jsonify(
                    {
                        "error": (
                            f"Rent payment already recorded for unit "
                            f"{unit['unit_number']} in {month_date.isoformat()[:7]}"
                        )
                    }
                ),
                409,
            )

    return (
        jsonify(
            {
                "payment": {
                    "id": payment_id,
                    "unit_id": unit_id,
                    "unit_number": unit["unit_number"],
                    "billing_month": month_date.isoformat()[:7],
                    "expected_rent": float(expected_rent),
                    "amount_paid": float(amount_paid),
                    "classification": classification,
                    "payment_date": payment_date.isoformat(),
                    "notes": notes,
                }
            }
        ),
        201,
    )


@rent_bp.post("/bulk")
@role_required("manager")
def bulk_record_payments():
    """Bulk-record monthly rent payments for multiple units in one transaction."""
    data = request.get_json(silent=True) or {}

    try:
        month_date = parse_billing_month(data.get("billing_month"))
        payment_date = _parse_payment_date(data.get("payment_date"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    rows = data.get("rows")
    if not isinstance(rows, list) or len(rows) == 0:
        return jsonify({"error": "rows must be a non-empty list of unit payment entries"}), 400
    if len(rows) > 500:
        return jsonify({"error": "Maximum 500 rows allowed per bulk upload"}), 400

    summary = {
        "total_rows": len(rows),
        "recorded_count": 0,
        "matched": 0,
        "underpaid": 0,
        "overpaid": 0,
        "unmatched": 0,
        "duplicate": 0,
        "invalid": 0,
    }
    results = []

    workspace_id = g.current_user["workspace_id"]
    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        cursor.execute(
            "SELECT id, unit_number, monthly_rent, is_archived FROM units WHERE owner_id = %s",
            (workspace_id,),
        )
        units_by_number = {
            row["unit_number"].strip().lower(): row for row in cursor.fetchall()
        }

        cursor.execute(
            """
            SELECT rp.unit_id
            FROM rent_payments rp
            JOIN units u ON u.id = rp.unit_id
            WHERE rp.billing_month = %s AND u.owner_id = %s
            """,
            (month_date, workspace_id),
        )
        existing_unit_ids = {row["unit_id"] for row in cursor.fetchall()}
        seen_in_batch = set()

        for idx, item in enumerate(rows, start=1):
            if not isinstance(item, dict):
                summary["invalid"] += 1
                results.append(
                    {
                        "row_number": idx,
                        "unit_identifier": "",
                        "status": "invalid",
                        "recorded": False,
                        "reason": "Row must be an object",
                    }
                )
                continue

            identifier = str(item.get("unit_identifier") or "").strip()
            raw_amount = item.get("amount")
            notes = str(item.get("notes") or "").strip()[:255] or None

            if not identifier:
                summary["invalid"] += 1
                results.append(
                    {
                        "row_number": idx,
                        "unit_identifier": "",
                        "status": "invalid",
                        "recorded": False,
                        "reason": "Missing unit identifier",
                    }
                )
                continue

            try:
                amount_paid = parse_positive_money(raw_amount, "amount")
            except ValueError as exc:
                summary["invalid"] += 1
                results.append(
                    {
                        "row_number": idx,
                        "unit_identifier": identifier,
                        "status": "invalid",
                        "recorded": False,
                        "reason": str(exc),
                    }
                )
                continue

            unit = units_by_number.get(identifier.lower())
            if not unit or unit["is_archived"]:
                summary["unmatched"] += 1
                results.append(
                    {
                        "row_number": idx,
                        "unit_identifier": identifier,
                        "amount_paid": float(amount_paid),
                        "status": "unmatched",
                        "recorded": False,
                        "reason": (
                            "Unit is archived"
                            if unit and unit["is_archived"]
                            else "Unit identifier not found"
                        ),
                    }
                )
                continue

            if unit["id"] in existing_unit_ids or unit["id"] in seen_in_batch:
                summary["duplicate"] += 1
                results.append(
                    {
                        "row_number": idx,
                        "unit_id": unit["id"],
                        "unit_identifier": unit["unit_number"],
                        "amount_paid": float(amount_paid),
                        "status": "duplicate",
                        "recorded": False,
                        "reason": (
                            "Duplicate entry in batch"
                            if unit["id"] in seen_in_batch
                            else f"Payment already exists for {month_date.isoformat()[:7]}"
                        ),
                    }
                )
                continue

            expected_rent = unit["monthly_rent"]
            classification = classify_rent_payment(amount_paid, expected_rent)

            cursor.execute(
                """
                INSERT INTO rent_payments (
                    unit_id, billing_month, expected_rent, amount_paid,
                    classification, payment_date, recorded_by, notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    unit["id"],
                    month_date,
                    expected_rent,
                    amount_paid,
                    classification,
                    payment_date,
                    g.current_user["id"],
                    notes,
                ),
            )
            seen_in_batch.add(unit["id"])
            summary["recorded_count"] += 1
            summary[classification] += 1
            results.append(
                {
                    "row_number": idx,
                    "unit_id": unit["id"],
                    "unit_identifier": unit["unit_number"],
                    "expected_rent": float(expected_rent),
                    "amount_paid": float(amount_paid),
                    "status": classification,
                    "recorded": True,
                }
            )

    return (
        jsonify(
            {
                "billing_month": month_date.isoformat()[:7],
                "summary": summary,
                "results": results,
            }
        ),
        200,
    )


@rent_bp.get("/export-csv")
@role_required("manager")
def export_rent_roll_csv():
    """Export the current/selected month's rent roll as a downloadable CSV."""
    raw_month = request.args.get("month") or date.today().strftime("%Y-%m")
    try:
        month_date = parse_billing_month(raw_month)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    grace_days = current_app.config["RENT_GRACE_PERIOD_DAYS"]
    workspace_id = g.current_user["workspace_id"]
    with db_cursor(dictionary=True) as (_conn, cursor):
        roll, _summary = _build_rent_roll(cursor, month_date, grace_days, workspace_id)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Unit Number",
            "Address",
            "Tenant Name",
            "Monthly Rent",
            "Billing Month",
            "Amount Paid",
            "Payment Status",
            "Payment Date",
            "Notes",
        ]
    )
    for item in roll:
        writer.writerow(
            [
                _csv_safe(item["unit_number"]),
                _csv_safe(item["address"]),
                _csv_safe(item["tenant_name"]),
                f"{item['monthly_rent']:.2f}",
                item["billing_month"],
                f"{item['amount_paid']:.2f}" if item["amount_paid"] is not None else "0.00",
                item["status"],
                item["payment_date"] or "",
                _csv_safe(item["notes"] or ""),
            ]
        )

    month_label = month_date.isoformat()[:7]
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=rent-roll-{month_label}.csv"
        },
    )


def _resolve_ref_date():
    raw_as_of = request.args.get("as_of")
    if raw_as_of and current_app.config.get("TESTING"):
        try:
            return date.fromisoformat(raw_as_of.strip())
        except ValueError as exc:
            raise ValueError("as_of must be formatted as YYYY-MM-DD") from exc
    return date.today()


@rent_bp.get("/alerts")
@role_required("manager")
def get_alerts():
    """Return active overdue/unmatched rent alerts past the grace period (Manager only)."""
    try:
        ref_date = _resolve_ref_date()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    grace_days = current_app.config["RENT_GRACE_PERIOD_DAYS"]
    workspace_id = g.current_user["workspace_id"]
    with db_cursor(dictionary=True) as (_conn, cursor):
        result = get_active_rent_alerts(cursor, grace_days, workspace_id, ref_date=ref_date)

    return jsonify(result), 200


@rent_bp.post("/alerts/dismiss")
@role_required("manager")
def dismiss_alert():
    """Dismiss a unit's rent alert for a specific billing month only (Manager only)."""
    data = request.get_json(silent=True) or {}
    try:
        unit_id = int(data.get("unit_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid unit_id is required"}), 400

    try:
        ref_date = _resolve_ref_date()
        if data.get("billing_month"):
            month_date = parse_billing_month(data.get("billing_month"))
        else:
            month_date = date(ref_date.year, ref_date.month, 1)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    grace_days = current_app.config["RENT_GRACE_PERIOD_DAYS"]
    if not is_month_overdue(month_date, today=ref_date, grace_period_days=grace_days):
        return (
            jsonify(
                {"error": "Cannot dismiss an alert before the month's grace period passes"}
            ),
            400,
        )

    workspace_id = g.current_user["workspace_id"]
    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        cursor.execute(
            "SELECT id, is_archived FROM units WHERE id = %s AND owner_id = %s",
            (unit_id, workspace_id),
        )
        unit = cursor.fetchone()
        if not unit:
            return jsonify({"error": "Unit not found"}), 404
        if unit["is_archived"]:
            return jsonify({"error": "Archived units do not have active rent alerts"}), 400

        try:
            cursor.execute(
                """
                INSERT INTO rent_alert_dismissals (unit_id, billing_month, dismissed_by)
                VALUES (%s, %s, %s)
                """,
                (unit_id, month_date, g.current_user["id"]),
            )
        except IntegrityError:
            pass  # Already dismissed for this month

        updated_alerts = get_active_rent_alerts(
            cursor, grace_days, workspace_id, ref_date=ref_date
        )

    return (
        jsonify(
            {
                "dismissed": {
                    "unit_id": unit_id,
                    "billing_month": month_date.isoformat()[:7],
                },
                **updated_alerts,
            }
        ),
        200,
    )
