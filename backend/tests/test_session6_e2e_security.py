"""Session 6 comprehensive end-to-end & RBAC security verification against live MySQL.

Covers all 13 mandatory test scenarios in Section 9 plus demo data seeding.
"""

import os
from pathlib import Path
import subprocess
import sys
import unittest

from dotenv import dotenv_values
import mysql.connector

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402
import app.db as db_mod  # noqa: E402
from sql.seed_demo import (  # noqa: E402
    DEMO_CONTRACTOR_PASSWORD,
    DEMO_MANAGER_EMAIL,
    DEMO_MANAGER_PASSWORD,
    seed_demo_data,
)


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


class LiveE2EConfig(Config):
    TESTING = True
    DB_NAME = "rentflow_test"
    JWT_SECRET_KEY = "test-jwt-secret-key-for-session-6-e2e-security"
    RENT_GRACE_PERIOD_DAYS = 5


class Session6E2ESecurityTests(unittest.TestCase):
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
        cls.app = create_app(LiveE2EConfig)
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
        res = seed_demo_data(app=self.app, reset=True)
        self.assertTrue(res["seeded"])

    def _login(self, email, password):
        resp = self.client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
        self.assertEqual(resp.status_code, 200)
        return {"Authorization": f"Bearer {resp.get_json()['access_token']}"}

    def test_demo_seed_idempotency_and_dashboard_data(self):
        # Running seed a second time without reset is a safe no-op
        second = seed_demo_data(app=self.app, reset=False)
        self.assertFalse(second["seeded"])

        mgr_h = self._login(DEMO_MANAGER_EMAIL, DEMO_MANAGER_PASSWORD)
        dash = self.client.get("/api/dashboard/summary?as_of=2026-12-10", headers=mgr_h)
        self.assertEqual(dash.status_code, 200)
        body = dash.get_json()
        self.assertGreaterEqual(body["kpis"]["open_requests"], 3)
        self.assertGreater(body["kpis"]["total_rent_collected_this_month"], 0)
        self.assertEqual(len(body["charts"]["by_contractor"]), 3)

    def test_all_13_mandatory_qa_and_security_scenarios(self):
        mgr_h = self._login(DEMO_MANAGER_EMAIL, DEMO_MANAGER_PASSWORD)
        ramesh_h = self._login("ramesh@rentflow.demo", DEMO_CONTRACTOR_PASSWORD)
        suresh_h = self._login("suresh@rentflow.demo", DEMO_CONTRACTOR_PASSWORD)

        units = self.client.get("/api/units?include_archived=true", headers=mgr_h).get_json()["units"]
        active_unit = next(u for u in units if u["unit_number"] == "Apt 301")
        archived_unit = next(u for u in units if u["unit_number"] == "Apt 302")
        contractors = self.client.get("/api/auth/contractors", headers=mgr_h).get_json()["contractors"]
        suresh = next(c for c in contractors if c["email"] == "suresh@rentflow.demo")

        # 1. Contractor attempting to access rent APIs -> 403
        for method, path, payload in (
            ("get", "/api/rent/roll", None),
            ("get", "/api/rent/payments", None),
            ("post", "/api/rent/payments", {"unit_id": active_unit["id"], "billing_month": "2026-12", "amount_paid": 16000}),
            ("post", "/api/rent/bulk", {"billing_month": "2026-12", "rows": []}),
            ("get", "/api/rent/export-csv", None),
            ("get", "/api/rent/alerts", None),
        ):
            resp = getattr(self.client, method)(path, headers=ramesh_h, json=payload)
            self.assertEqual(resp.status_code, 403, f"Expected 403 for {path}")

        # 2. Contractor attempting to create a unit -> 403
        self.assertEqual(
            self.client.post(
                "/api/units",
                headers=ramesh_h,
                json={"unit_number": "X1", "address": "Test", "monthly_rent": 10000, "tenant_name": "T"},
            ).status_code,
            403,
        )

        # 3. Contractor attempting to assign another contractor -> 403
        reqs = self.client.get("/api/maintenance", headers=mgr_h).get_json()["requests"]
        reported_req = next(r for r in reqs if r["status"] == "Reported")
        self.assertEqual(
            self.client.post(
                f"/api/maintenance/{reported_req['id']}/contractors",
                headers=ramesh_h,
                json={"contractor_id": suresh["id"]},
            ).status_code,
            403,
        )

        # 4. Manager attempting invalid status transitions -> 400
        self.assertEqual(
            self.client.patch(
                f"/api/maintenance/{reported_req['id']}/status",
                headers=mgr_h,
                json={"status": "Resolved"},
            ).status_code,
            400,
        )

        # 5. Scheduling without contractor assignment -> 400
        self.assertEqual(
            self.client.patch(
                f"/api/maintenance/{reported_req['id']}/status",
                headers=mgr_h,
                json={"status": "Triaged"},
            ).status_code,
            200,
        )
        no_con = self.client.patch(
            f"/api/maintenance/{reported_req['id']}/status",
            headers=mgr_h,
            json={"status": "Scheduled"},
        )
        self.assertEqual(no_con.status_code, 400)
        self.assertIn("assigned contractor", no_con.get_json()["error"])

        # 6. Reopening a resolved request -> returns to Triaged (Reported rejected)
        resolved_req = next(r for r in reqs if r["status"] == "Resolved")
        self.assertEqual(
            self.client.patch(
                f"/api/maintenance/{resolved_req['id']}/status",
                headers=mgr_h,
                json={"status": "Reported"},
            ).status_code,
            400,
        )
        reopen = self.client.patch(
            f"/api/maintenance/{resolved_req['id']}/status",
            headers=mgr_h,
            json={"status": "Triaged", "note": "Reopened during QA"},
        )
        self.assertEqual(reopen.status_code, 200)
        self.assertEqual(reopen.get_json()["request"]["status"], "Triaged")

        # 7. Searching & filtering across multiple pages
        p1 = self.client.get(
            "/api/maintenance?per_page=2&page=1&sort_by=priority&sort_dir=desc",
            headers=mgr_h,
        ).get_json()
        p2 = self.client.get(
            "/api/maintenance?per_page=2&page=2&sort_by=priority&sort_dir=desc",
            headers=mgr_h,
        ).get_json()
        self.assertEqual(p1["total"], 6)
        self.assertEqual(p1["total_pages"], 3)
        self.assertNotEqual(p1["requests"][0]["id"], p2["requests"][0]["id"])
        # Contractor Suresh only sees requests assigned to him
        suresh_reqs = self.client.get("/api/maintenance", headers=suresh_h).get_json()["requests"]
        self.assertTrue(
            all(any(c["id"] == suresh["id"] for c in r["assigned_contractors"]) for r in suresh_reqs)
        )

        # 8 & 9. Bulk rent with unknown unit identifiers + duplicate monthly submissions
        bulk = self.client.post(
            "/api/rent/bulk",
            headers=mgr_h,
            json={
                "billing_month": "2026-12",
                "rows": [
                    {"unit_identifier": "Apt 101", "amount": 18000},
                    {"unit_identifier": "Apt 301", "amount": 16000},
                    {"unit_identifier": "Ghost-Unit-999", "amount": 12000},
                ],
            },
        )
        self.assertEqual(bulk.status_code, 200)
        summary = bulk.get_json()["summary"]
        self.assertEqual(summary["duplicate"], 1)
        self.assertEqual(summary["matched"], 1)
        self.assertEqual(summary["unmatched"], 1)

        # Duplicate single submission -> 409
        dup_single = self.client.post(
            "/api/rent/payments",
            headers=mgr_h,
            json={"unit_id": active_unit["id"], "billing_month": "2026-12", "amount_paid": 16000},
        )
        self.assertEqual(dup_single.status_code, 409)

        # 10. History tampering attempts (API 403 + MySQL triggers)
        hist = self.client.get(
            f"/api/maintenance/{resolved_req['id']}/history", headers=mgr_h
        ).get_json()["history"]
        self.assertEqual(
            self.client.delete(
                f"/api/maintenance/{resolved_req['id']}/history/{hist[0]['id']}",
                headers=mgr_h,
            ).status_code,
            403,
        )
        with self.app.app_context():
            with db_mod.db_cursor(commit=True) as (_conn, cur):
                with self.assertRaises(mysql.connector.Error):
                    cur.execute("UPDATE maintenance_history SET note = 'hacked' WHERE id = 1")
                with self.assertRaises(mysql.connector.Error):
                    cur.execute("DELETE FROM maintenance_history WHERE id = 1")

        # 11 & 12. Rent alert dismissal & next-month reappearance
        dec_alerts = self.client.get("/api/rent/alerts?as_of=2026-12-10", headers=mgr_h).get_json()
        # Apt 102 (underpaid) and Apt 202 (unpaid) are overdue
        alert_units = [a["unit_number"] for a in dec_alerts["alerts"]]
        self.assertIn("Apt 202", alert_units)
        apt202_id = next(a["unit_id"] for a in dec_alerts["alerts"] if a["unit_number"] == "Apt 202")
        dismiss_res = self.client.post(
            "/api/rent/alerts/dismiss?as_of=2026-12-10",
            headers=mgr_h,
            json={"unit_id": apt202_id, "billing_month": "2026-12"},
        )
        self.assertEqual(dismiss_res.status_code, 200)
        self.assertNotIn("Apt 202", [a["unit_number"] for a in dismiss_res.get_json()["alerts"]])

        jan_alerts = self.client.get("/api/rent/alerts?as_of=2027-01-10", headers=mgr_h).get_json()
        self.assertIn("Apt 202", [a["unit_number"] for a in jan_alerts["alerts"]])

        # 13. Archived unit historical data retention
        arch_detail = self.client.get(f"/api/units/{archived_unit['id']}", headers=mgr_h).get_json()
        self.assertTrue(arch_detail["unit"]["is_archived"])
        self.assertGreaterEqual(len(arch_detail["rent_payments"]), 1)
        self.assertGreaterEqual(len(arch_detail["maintenance_requests"]), 1)

    def test_multi_owner_signup_and_workspace_isolation(self):
        # Unauthenticated contractor self-signup must still be rejected
        bad_signup = self.client.post(
            "/api/auth/register",
            json={
                "name": "Unauthorized Contractor",
                "email": "badcon@example.com",
                "password": "Password123",
                "role": "contractor",
            },
        )
        self.assertEqual(bad_signup.status_code, 400)

        # Public Owner B can sign up cleanly even after Owner A (demo manager) exists
        owner_b_signup = self.client.post(
            "/api/auth/register",
            json={
                "name": "Rohan Sharma",
                "email": "rohan@ownerb.test",
                "password": "Password123",
                "role": "manager",
            },
        )
        self.assertEqual(owner_b_signup.status_code, 201)
        owner_b_user = owner_b_signup.get_json()["user"]
        self.assertEqual(owner_b_user["role"], "manager")
        self.assertEqual(owner_b_user["owner_id"], owner_b_user["id"])

        owner_b_h = self._login("rohan@ownerb.test", "Password123")
        priya_h = self._login(DEMO_MANAGER_EMAIL, DEMO_MANAGER_PASSWORD)

        # Owner B starts with an isolated, completely empty workspace
        self.assertEqual(self.client.get("/api/units", headers=owner_b_h).get_json()["units"], [])
        self.assertEqual(
            self.client.get("/api/auth/contractors", headers=owner_b_h).get_json()["contractors"],
            [],
        )
        self.assertEqual(
            self.client.get("/api/maintenance", headers=owner_b_h).get_json()["requests"],
            [],
        )
        self.assertEqual(
            self.client.get("/api/rent/alerts?as_of=2026-12-10", headers=owner_b_h).get_json()["count"],
            0,
        )

        # Owner B can create unit "Apt 101" even though Demo Owner A already has "Apt 101"
        b_unit_res = self.client.post(
            "/api/units",
            headers=owner_b_h,
            json={
                "unit_number": "Apt 101",
                "address": "99 Lake View, Pune",
                "monthly_rent": 15000,
                "tenant_name": "Karan Mehta",
            },
        )
        self.assertEqual(b_unit_res.status_code, 201)
        b_unit = b_unit_res.get_json()["unit"]

        # Owner B creates their own contractor and cannot see Owner A's contractors or units
        b_con_res = self.client.post(
            "/api/auth/register",
            headers=owner_b_h,
            json={
                "name": "Vikram Repair",
                "email": "vikram@ownerb.test",
                "password": "Password123",
                "role": "contractor",
            },
        )
        self.assertEqual(b_con_res.status_code, 201)
        self.assertEqual(b_con_res.get_json()["user"]["owner_id"], owner_b_user["id"])
        self.assertEqual(
            len(self.client.get("/api/auth/contractors", headers=owner_b_h).get_json()["contractors"]),
            1,
        )

        # Cross-tenant access attempts must return 404 (not leaked)
        priya_unit_id = self.client.get("/api/units", headers=priya_h).get_json()["units"][0]["id"]
        priya_req_id = self.client.get("/api/maintenance", headers=priya_h).get_json()["requests"][0]["id"]

        self.assertEqual(self.client.get(f"/api/units/{priya_unit_id}", headers=owner_b_h).status_code, 404)
        self.assertEqual(
            self.client.post(
                "/api/rent/payments",
                headers=owner_b_h,
                json={"unit_id": priya_unit_id, "billing_month": "2026-12", "amount_paid": 1000},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"/api/maintenance/{priya_req_id}", headers=owner_b_h).status_code,
            404,
        )
        # Owner A cannot see Owner B's newly created unit
        self.assertEqual(self.client.get(f"/api/units/{b_unit['id']}", headers=priya_h).status_code, 404)


if __name__ == "__main__":
    unittest.main()
