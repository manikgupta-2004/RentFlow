"""Idempotent realistic demo data seeder for RentFlow (Section 10)."""

import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import bcrypt, create_app  # noqa: E402
from app.config import Config  # noqa: E402
from app.db import db_cursor  # noqa: E402


DEMO_MANAGER_EMAIL = "manager@rentflow.demo"
DEMO_MANAGER_PASSWORD = "Manager@123"
DEMO_CONTRACTOR_PASSWORD = "Contractor@123"


def seed_demo_data(app=None, reset=False):
    """Populate realistic demo accounts, units, payments, requests, and history."""
    flask_app = app or create_app(Config)

    with flask_app.app_context():
        with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
            if reset:
                cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
                for tbl in (
                    "rent_alert_dismissals",
                    "maintenance_history",
                    "request_assignments",
                    "maintenance_requests",
                    "rent_payments",
                    "units",
                    "users",
                ):
                    cursor.execute(f"TRUNCATE TABLE {tbl}")
                cursor.execute("SET FOREIGN_KEY_CHECKS = 1")

            cursor.execute(
                "SELECT id FROM users WHERE email = %s", (DEMO_MANAGER_EMAIL,)
            )
            if cursor.fetchone():
                return {"seeded": False, "reason": "Demo manager already exists"}

            mgr_hash = bcrypt.generate_password_hash(DEMO_MANAGER_PASSWORD).decode("utf-8")
            con_hash = bcrypt.generate_password_hash(DEMO_CONTRACTOR_PASSWORD).decode("utf-8")

            cursor.execute(
                """
                INSERT INTO users (name, email, password_hash, role)
                VALUES (%s, %s, %s, %s)
                """,
                ("Priya Nair", DEMO_MANAGER_EMAIL, mgr_hash, "manager"),
            )
            mgr_id = cursor.lastrowid
            cursor.execute(
                "UPDATE users SET owner_id = %s WHERE id = %s",
                (mgr_id, mgr_id),
            )

            contractors_spec = [
                ("Ramesh Kumar", "ramesh@rentflow.demo"),
                ("Suresh Verma", "suresh@rentflow.demo"),
                ("Anita Joshi", "anita@rentflow.demo"),
            ]
            user_ids = {DEMO_MANAGER_EMAIL: mgr_id}
            for name, email in contractors_spec:
                cursor.execute(
                    """
                    INSERT INTO users (name, email, password_hash, role, owner_id)
                    VALUES (%s, %s, %s, 'contractor', %s)
                    """,
                    (name, email, con_hash, mgr_id),
                )
                user_ids[email] = cursor.lastrowid

            ramesh_id = user_ids["ramesh@rentflow.demo"]
            suresh_id = user_ids["suresh@rentflow.demo"]
            anita_id = user_ids["anita@rentflow.demo"]

            units_spec = [
                ("Apt 101", "14MG Road, Indiranagar", Decimal("18000.00"), "Keshav Mehta", 0),
                ("Apt 102", "14MG Road, Indiranagar", Decimal("22000.00"), "Rohit Kapoor", 0),
                ("Apt 201", "88 Park Street, Koramangala", Decimal("25000.00"), "Meera Iyer", 0),
                ("Apt 202", "88 Park Street, Koramangala", Decimal("19500.00"), "Arjun Rao", 0),
                ("Apt 301", "5 Residency Rd, Janakpuri", Decimal("16000.00"), "Neha Sharma", 0),
                ("Apt 302", "5 Residency Rd, Janakpuri", Decimal("21000.00"), "Vikram Sethi", 1),
            ]
            unit_ids = {}
            for unit_no, addr, rent, tenant, archived in units_spec:
                cursor.execute(
                    """
                    INSERT INTO units (owner_id, unit_number, address, monthly_rent, tenant_name, is_archived, archived_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        mgr_id,
                        unit_no,
                        addr,
                        rent,
                        tenant,
                        archived,
                        datetime.now(timezone.utc) if archived else None,
                    ),
                )
                unit_ids[unit_no] = cursor.lastrowid

            today = date.today()
            curr_month = date(today.year, today.month, 1)
            prev_month = (curr_month - timedelta(days=1)).replace(day=1)

            # Previous month rent payments (fully populated)
            prev_payments = [
                ("Apt 101", Decimal("18000.00"), Decimal("18000.00"), "matched", "NEFT transfer"),
                ("Apt 102", Decimal("22000.00"), Decimal("22000.00"), "matched", "UPI"),
                ("Apt 201", Decimal("25000.00"), Decimal("20000.00"), "underpaid", "Partial payment"),
                ("Apt 202", Decimal("19500.00"), Decimal("21000.00"), "overpaid", "Includes water arrears"),
                ("Apt 301", Decimal("16000.00"), Decimal("16000.00"), "matched", "Bank transfer"),
                ("Apt 302", Decimal("21000.00"), Decimal("21000.00"), "matched", "Final month before archive"),
            ]
            for u_no, exp, paid, cls, note in prev_payments:
                cursor.execute(
                    """
                    INSERT INTO rent_payments (
                        unit_id, billing_month, expected_rent, amount_paid,
                        classification, payment_date, recorded_by, notes
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        unit_ids[u_no],
                        prev_month,
                        exp,
                        paid,
                        cls,
                        prev_month + timedelta(days=2),
                        mgr_id,
                        note,
                    ),
                )

            # Current month rent payments: matched, underpaid, overpaid, plus 2 unpaid/overdue
            curr_payments = [
                ("Apt 101", Decimal("18000.00"), Decimal("18000.00"), "matched", "UPI transfer"),
                ("Apt 102", Decimal("22000.00"), Decimal("15000.00"), "underpaid", "Part payment"),
                ("Apt 201", Decimal("25000.00"), Decimal("26500.00"), "overpaid", "Advance added"),
            ]
            for u_no, exp, paid, cls, note in curr_payments:
                cursor.execute(
                    """
                    INSERT INTO rent_payments (
                        unit_id, billing_month, expected_rent, amount_paid,
                        classification, payment_date, recorded_by, notes
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        unit_ids[u_no],
                        curr_month,
                        exp,
                        paid,
                        cls,
                        today,
                        mgr_id,
                        note,
                    ),
                )

            # Maintenance requests across all 4 lifecycle stages and priorities
            now = datetime.now(timezone.utc).replace(tzinfo=None)

            def add_req(unit_no, desc, prio, status, created_by, days_ago, resolved_days_ago=None):
                created_dt = now - timedelta(days=days_ago)
                resolved_dt = (
                    now - timedelta(days=resolved_days_ago)
                    if resolved_days_ago is not None
                    else None
                )
                cursor.execute(
                    """
                    INSERT INTO maintenance_requests (
                        unit_id, description, priority, status, created_by, resolved_at, created_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (unit_ids[unit_no], desc, prio, status, created_by, resolved_dt, created_dt),
                )
                return cursor.lastrowid

            req1 = add_req("Apt 101", "Kitchen sink drain leaking under cabinet", "high", "Scheduled", mgr_id, 5)
            req2 = add_req("Apt 102", "Main circuit breaker tripping on AC load", "urgent", "Triaged", ramesh_id, 3)
            req3 = add_req("Apt 201", "Balcony sliding door latch jammed", "low", "Reported", mgr_id, 1)
            req4 = add_req("Apt 202", "Bathroom geyser thermostat replacement", "medium", "Resolved", mgr_id, 10, resolved_days_ago=1)
            req5 = add_req("Apt 301", "Bedroom ceiling fan capacitor humming", "low", "Resolved", mgr_id, 18, resolved_days_ago=14)
            req6 = add_req("Apt 302", "Final move-out plumbing inspection", "medium", "Resolved", mgr_id, 32, resolved_days_ago=28)

            # Many-to-many contractor assignments
            assignments = [
                (req1, ramesh_id),
                (req1, suresh_id),
                (req2, suresh_id),
                (req4, ramesh_id),
                (req4, anita_id),
                (req5, suresh_id),
                (req6, anita_id),
            ]
            for rid, cid in assignments:
                cursor.execute(
                    """
                    INSERT INTO request_assignments (request_id, contractor_id, assigned_by)
                    VALUES (%s, %s, %s)
                    """,
                    (rid, cid, mgr_id),
                )

            # Append-only historical timeline entries
            history_rows = [
                (req1, "created", None, "Reported", mgr_id, None, "Reported by tenant Keshav"),
                (req1, "status_changed", "Reported", "Triaged", mgr_id, None, "Verified pipe drip"),
                (req1, "contractor_assigned", None, None, mgr_id, ramesh_id, "Assigned Ramesh Kumar"),
                (req1, "contractor_assigned", None, None, mgr_id, suresh_id, "Assigned Suresh Verma"),
                (req1, "status_changed", "Triaged", "Scheduled", mgr_id, None, "Visit scheduled for tomorrow"),
                (req2, "created", None, "Reported", ramesh_id, None, "Noticed breaker heat during visit"),
                (req2, "status_changed", "Reported", "Triaged", mgr_id, None, "Escalated to urgent"),
                (req2, "contractor_assigned", None, None, mgr_id, suresh_id, "Assigned Suresh Verma"),
                (req3, "created", None, "Reported", mgr_id, None, "Logged via phone call"),
                (req4, "created", None, "Reported", mgr_id, None, "Geyser tripping"),
                (req4, "contractor_assigned", None, None, mgr_id, ramesh_id, "Assigned Ramesh Kumar"),
                (req4, "contractor_assigned", None, None, mgr_id, anita_id, "Assigned Anita Joshi"),
                (req4, "status_changed", "Scheduled", "Resolved", ramesh_id, None, "Replaced thermostat and tested"),
                (req5, "created", None, "Reported", mgr_id, None, "Fan noise"),
                (req5, "status_changed", "Scheduled", "Resolved", suresh_id, None, "Replaced 2.5uF capacitor"),
                (req6, "created", None, "Reported", mgr_id, None, "Pre-archive inspection"),
                (req6, "status_changed", "Scheduled", "Resolved", anita_id, None, "All fixtures verified"),
            ]
            for rid, ev, prev_s, new_s, actor, target, note in history_rows:
                cursor.execute(
                    """
                    INSERT INTO maintenance_history (
                        request_id, event_type, previous_status, new_status,
                        actor_id, target_user_id, note
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (rid, ev, prev_s, new_s, actor, target, note),
                )

    return {"seeded": True, "users": 4, "units": 6, "requests": 6}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed realistic demo data for RentFlow.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Truncate existing tables before seeding demo data.",
    )
    args = parser.parse_args()
    result = seed_demo_data(reset=args.reset)
    print(result)
