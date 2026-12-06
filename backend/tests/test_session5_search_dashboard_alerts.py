"""Live MySQL integration tests for Session 5 (Goals 6, 8, and 10).

Runs against an isolated temporary `rentflow_test` MySQL database created from
`backend/sql/schema.sql` and dropped on tearDown, so real SQL queries
(`FIELD()`, `LIKE`, `LIMIT/OFFSET`, `GROUP BY`, `rent_alert_dismissals`) are
verified directly on MySQL without touching the user's `rentflow` database.
"""

import os
from pathlib import Path
import subprocess
import sys
import unittest

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402
import app.db as db_mod  # noqa: E402


def _load_env_mysql_cmd():
    env_file = BACKEND_DIR / ".env"
    if not env_file.exists():
        return None, None
    cfg = dotenv_values(env_file)
    if not cfg.get("DB_PASSWORD"):
        return None, None
    env = os.environ.copy()
    env["MYSQL_PWD"] = cfg["DB_PASSWORD"]
    cmd = [
        "/usr/local/mysql/bin/mysql",
        f"-h{cfg.get('DB_HOST', '127.0.0.1')}",
        f"-P{cfg.get('DB_PORT', '3306')}",
        f"-u{cfg.get('DB_USER', 'root')}",
    ]
    return cmd, env


class LiveSession5Config(Config):
    TESTING = True
    DB_NAME = "rentflow_test"
    JWT_SECRET_KEY = "test-jwt-secret-key-for-session-5-live-mysql"
    RENT_GRACE_PERIOD_DAYS = 5


class Session5LiveMySQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mysql_cmd, cls.mysql_env = _load_env_mysql_cmd()
        if not cls.mysql_cmd:
            raise unittest.SkipTest("backend/.env MySQL credentials not configured")
        schema_sql = (BACKEND_DIR / "sql" / "schema.sql").read_text().replace(
            "rentflow", "rentflow_test"
        )
        subprocess.run(cls.mysql_cmd, input=schema_sql.encode(), env=cls.mysql_env, check=True)
        db_mod._pool = None
        cls.app = create_app(LiveSession5Config)
        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "mysql_cmd", None):
            subprocess.run(
                cls.mysql_cmd + ["-e", "DROP DATABASE IF EXISTS rentflow_test;"],
                env=cls.mysql_env,
                check=True,
            )
            db_mod._pool = None

    def setUp(self):
        # Reset tables between tests without dropping schema
        with self.app.app_context():
            with db_mod.db_cursor(commit=True) as (_conn, cur):
                cur.execute("SET FOREIGN_KEY_CHECKS = 0")
                for tbl in (
                    "rent_alert_dismissals",
                    "maintenance_history",
                    "request_assignments",
                    "maintenance_requests",
                    "rent_payments",
                    "units",
                    "users",
                ):
                    cur.execute(f"TRUNCATE TABLE {tbl}")
                cur.execute("SET FOREIGN_KEY_CHECKS = 1")

    def _seed_portfolio(self):
        self.client.post(
            "/api/auth/register",
            json={
                "name": "Manager",
                "email": "mgr@rentflow.local",
                "password": "Password123!",
                "role": "manager",
            },
        )
        mgr_tok = self.client.post(
            "/api/auth/login",
            json={"email": "mgr@rentflow.local", "password": "Password123!"},
        ).get_json()["access_token"]
        mgr_h = {"Authorization": f"Bearer {mgr_tok}"}

        c1 = self.client.post(
            "/api/auth/register",
            headers=mgr_h,
            json={
                "name": "Ramesh",
                "email": "ramesh@rentflow.local",
                "password": "Password123!",
                "role": "contractor",
            },
        ).get_json()["user"]
        c2 = self.client.post(
            "/api/auth/register",
            headers=mgr_h,
            json={
                "name": "Suresh",
                "email": "suresh@rentflow.local",
                "password": "Password123!",
                "role": "contractor",
            },
        ).get_json()["user"]

        c1_tok = self.client.post(
            "/api/auth/login",
            json={"email": "ramesh@rentflow.local", "password": "Password123!"},
        ).get_json()["access_token"]
        con_h = {"Authorization": f"Bearer {c1_tok}"}

        u1 = self.client.post(
            "/api/units",
            headers=mgr_h,
            json={
                "unit_number": "Apt 101",
                "address": "10 Main St",
                "monthly_rent": 15000,
                "tenant_name": "Keshav",
            },
        ).get_json()["unit"]
        u2 = self.client.post(
            "/api/units",
            headers=mgr_h,
            json={
                "unit_number": "Apt 102",
                "address": "10 Main St",
                "monthly_rent": 18000,
                "tenant_name": "Rohit",
            },
        ).get_json()["unit"]
        u3 = self.client.post(
            "/api/units",
            headers=mgr_h,
            json={
                "unit_number": "Apt 103",
                "address": "10 Main St",
                "monthly_rent": 20000,
                "tenant_name": "Priya",
            },
        ).get_json()["unit"]

        return mgr_h, con_h, (c1, c2), (u1, u2, u3)

    def test_server_side_search_filters_sorting_and_pagination(self):
        mgr_h, con_h, (c1, c2), (u1, u2, _u3) = self._seed_portfolio()

        # Create 5 maintenance requests
        r1 = self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u1["id"],
                "description": "Kitchen sink leak",
                "priority": "high",
                "contractor_ids": [c1["id"]],
            },
        ).get_json()["request"]
        r2 = self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u1["id"],
                "description": "Bathroom faucet leak",
                "priority": "low",
                "contractor_ids": [c1["id"]],
            },
        ).get_json()["request"]
        r3 = self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u2["id"],
                "description": "Main breaker tripping",
                "priority": "urgent",
                "contractor_ids": [c2["id"]],
            },
        ).get_json()["request"]
        r4 = self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u2["id"],
                "description": "Balcony door lock loose",
                "priority": "medium",
                "contractor_ids": [c1["id"]],
            },
        ).get_json()["request"]
        self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u2["id"],
                "description": "Roof pipe leak",
                "priority": "urgent",
                "contractor_ids": [c2["id"]],
            },
        )

        # Advance r1 to Triaged, r3 to Resolved
        self.client.patch(
            f"/api/maintenance/{r1['id']}/status", headers=mgr_h, json={"status": "Triaged"}
        )
        self.client.patch(
            f"/api/maintenance/{r3['id']}/status", headers=mgr_h, json={"status": "Triaged"}
        )
        self.client.patch(
            f"/api/maintenance/{r3['id']}/status", headers=mgr_h, json={"status": "Scheduled"}
        )
        self.client.patch(
            f"/api/maintenance/{r3['id']}/status", headers=mgr_h, json={"status": "Resolved"}
        )

        # Text search + priority sort + pagination across 2 pages (3 "leak" requests total)
        p1 = self.client.get(
            "/api/maintenance?search=leak&sort_by=priority&sort_dir=desc&per_page=2&page=1",
            headers=mgr_h,
        ).get_json()
        p2 = self.client.get(
            "/api/maintenance?search=leak&sort_by=priority&sort_dir=desc&per_page=2&page=2",
            headers=mgr_h,
        ).get_json()
        self.assertEqual(p1["total"], 3)
        self.assertEqual(p1["total_pages"], 2)
        self.assertEqual(len(p1["requests"]), 2)
        self.assertEqual(len(p2["requests"]), 1)
        self.assertEqual(p1["requests"][0]["priority"], "urgent")
        self.assertEqual(p2["requests"][0]["id"], r2["id"])

        # Combined unit + status + contractor filter
        filtered = self.client.get(
            f"/api/maintenance?unit_id={u1['id']}&status=Triaged&contractor_id={c1['id']}",
            headers=mgr_h,
        ).get_json()
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["requests"][0]["id"], r1["id"])

        # Contractor scoping + pagination (c1 has r1, r2, r4 = 3 requests)
        con_p1 = self.client.get(
            "/api/maintenance?per_page=2&page=1", headers=con_h
        ).get_json()
        self.assertEqual(con_p1["total"], 3)
        self.assertEqual(len(con_p1["requests"]), 2)
        # Contractor filtering by another contractor returns 0
        con_other = self.client.get(
            f"/api/maintenance?contractor_id={c2['id']}", headers=con_h
        ).get_json()
        self.assertEqual(con_other["total"], 0)

    def test_dashboard_kpis_charts_and_contractor_isolation(self):
        mgr_h, con_h, (c1, _c2), (u1, u2, u3) = self._seed_portfolio()

        # Record full payment on u1 (15000), underpayment on u2 (10000), nothing on u3
        self.client.post(
            "/api/rent/payments",
            headers=mgr_h,
            json={"unit_id": u1["id"], "billing_month": "2026-12", "amount_paid": 15000},
        )
        self.client.post(
            "/api/rent/payments",
            headers=mgr_h,
            json={"unit_id": u2["id"], "billing_month": "2026-12", "amount_paid": 10000},
        )

        # Create 2 requests: 1 resolved, 1 open
        r1 = self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u1["id"],
                "description": "Tap leak",
                "priority": "medium",
                "contractor_ids": [c1["id"]],
            },
        ).get_json()["request"]
        self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u3["id"],
                "description": "Door hinge",
                "priority": "low",
            },
        )
        for st in ("Triaged", "Scheduled", "Resolved"):
            self.client.patch(
                f"/api/maintenance/{r1['id']}/status", headers=mgr_h, json={"status": st}
            )

        # Manager summary as of Dec 6 (past 5-day grace period)
        mgr_sum = self.client.get(
            "/api/dashboard/summary?as_of=2026-12-06", headers=mgr_h
        ).get_json()
        self.assertEqual(mgr_sum["kpis"]["open_requests"], 1)
        self.assertEqual(mgr_sum["kpis"]["overdue_units_this_month"], 2)  # u2 underpaid + u3 unpaid
        self.assertEqual(mgr_sum["kpis"]["requests_resolved_this_week"], 1)
        self.assertEqual(mgr_sum["kpis"]["total_rent_collected_this_month"], 25000.0)
        self.assertEqual(len(mgr_sum["charts"]["resolved_last_8_weeks"]), 8)
        self.assertEqual(mgr_sum["charts"]["by_contractor"][0]["count"], 1)

        # Contractor summary never exposes rent fields
        con_sum = self.client.get("/api/dashboard/summary", headers=con_h).get_json()
        self.assertEqual(con_sum["role"], "contractor")
        self.assertNotIn("total_rent_collected_this_month", con_sum["kpis"])
        self.assertNotIn("overdue_units_this_month", con_sum["kpis"])
        self.assertEqual(con_sum["kpis"]["total_assigned"], 1)
        self.assertEqual(con_sum["kpis"]["requests_resolved_this_week"], 1)

    def test_rent_alerts_grace_period_dismissal_and_next_month_reappearance(self):
        mgr_h, con_h, _cons, (u1, u2, u3) = self._seed_portfolio()

        # Matched payment for u1 in Dec 2026; u2 underpaid; u3 unpaid
        self.client.post(
            "/api/rent/payments",
            headers=mgr_h,
            json={"unit_id": u1["id"], "billing_month": "2026-12", "amount_paid": 15000},
        )
        self.client.post(
            "/api/rent/payments",
            headers=mgr_h,
            json={"unit_id": u2["id"], "billing_month": "2026-12", "amount_paid": 12000},
        )

        # Contractor blocked from alerts
        self.assertEqual(self.client.get("/api/rent/alerts", headers=con_h).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/rent/alerts/dismiss", headers=con_h, json={"unit_id": u3["id"]}
            ).status_code,
            403,
        )

        # Inside grace period (Dec 3): 0 alerts
        dec3 = self.client.get("/api/rent/alerts?as_of=2026-12-03", headers=mgr_h).get_json()
        self.assertFalse(dec3["past_grace_period"])
        self.assertEqual(dec3["count"], 0)

        # Past grace period (Dec 6): u2 (underpaid) and u3 (unpaid) alert
        dec6 = self.client.get("/api/rent/alerts?as_of=2026-12-06", headers=mgr_h).get_json()
        self.assertTrue(dec6["past_grace_period"])
        self.assertEqual([a["unit_id"] for a in dec6["alerts"]], [u2["id"], u3["id"]])

        # Dismiss u3 for December 2026 -> count drops to 1
        dismissed = self.client.post(
            "/api/rent/alerts/dismiss?as_of=2026-12-06",
            headers=mgr_h,
            json={"unit_id": u3["id"], "billing_month": "2026-12"},
        )
        self.assertEqual(dismissed.status_code, 200)
        self.assertEqual(dismissed.get_json()["count"], 1)
        self.assertEqual(dismissed.get_json()["alerts"][0]["unit_id"], u2["id"])

        # Next month inside grace (Jan 3): 0 alerts
        jan3 = self.client.get("/api/rent/alerts?as_of=2027-01-03", headers=mgr_h).get_json()
        self.assertEqual(jan3["count"], 0)

        # Next month past grace (Jan 6): u3 REAPPEARS along with u1 & u2 because Jan is unpaid!
        jan6 = self.client.get("/api/rent/alerts?as_of=2027-01-06", headers=mgr_h).get_json()
        self.assertEqual(jan6["count"], 3)
        self.assertIn(u3["id"], [a["unit_id"] for a in jan6["alerts"]])


if __name__ == "__main__":
    unittest.main()
