"""Automated Session 3 tests for rent payments, classification, bulk import, and CSV export."""

from contextlib import contextmanager
import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from mysql.connector import IntegrityError

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402
from app.rent.service import (  # noqa: E402
    classify_rent_payment,
    is_month_overdue,
    parse_billing_month,
)


class TestConfig(Config):
    TESTING = True
    JWT_SECRET_KEY = "test-jwt-secret-key-for-session-3-tests"
    RENT_GRACE_PERIOD_DAYS = 5


class FakeRentStore:
    def __init__(self):
        self.users = []
        self.units = []
        self.rent_payments = []
        self._user_seq = 1
        self._unit_seq = 1
        self._pay_seq = 1

    def snapshot(self):
        return (
            [dict(u) for u in self.users],
            [dict(u) for u in self.units],
            [dict(p) for p in self.rent_payments],
            self._user_seq,
            self._unit_seq,
            self._pay_seq,
        )

    def restore(self, snap):
        users, units, pays, us, uns, ps = snap
        self.users = users
        self.units = units
        self.rent_payments = pays
        self._user_seq = us
        self._unit_seq = uns
        self._pay_seq = ps


class FakeRentCursor:
    def __init__(self, store: FakeRentStore, fail_on_nth_insert=None):
        self.store = store
        self.fail_on_nth_insert = fail_on_nth_insert
        self._insert_count = 0
        self.lastrowid = None
        self._results = []

    def execute(self, sql, params=()):
        norm = " ".join(sql.split()).lower()
        self._results = []

        if norm.startswith("select count(*) as total from users"):
            self._results = [{"total": len(self.store.users)}]
            return

        if norm.startswith("insert into users"):
            name, email, pw_hash, role, owner_id = params
            row = {
                "id": self.store._user_seq,
                "name": name,
                "email": email,
                "password_hash": pw_hash,
                "role": role,
                "owner_id": owner_id,
                "is_active": 1,
                "created_at": datetime.now(timezone.utc),
            }
            self.store._user_seq += 1
            self.store.users.append(row)
            self.lastrowid = row["id"]
            return

        if norm.startswith("update users set owner_id = %s where id = %s"):
            owner_id, uid = int(params[0]), int(params[1])
            for u in self.store.users:
                if u["id"] == uid:
                    u["owner_id"] = owner_id
            return

        if "from users where id = %s" in norm:
            uid = int(params[0])
            self._results = [dict(u) for u in self.store.users if u["id"] == uid]
            return

        if "from users where email = %s" in norm:
            email = params[0]
            self._results = [dict(u) for u in self.store.users if u["email"] == email]
            return

        if norm.startswith("insert into units"):
            owner_id, unit_number, address, monthly_rent, tenant_name = params
            now = datetime.now(timezone.utc)
            row = {
                "id": self.store._unit_seq,
                "owner_id": owner_id,
                "unit_number": unit_number,
                "address": address,
                "monthly_rent": Decimal(str(monthly_rent)),
                "tenant_name": tenant_name,
                "is_archived": 0,
                "archived_at": None,
                "created_at": now,
                "updated_at": now,
            }
            self.store._unit_seq += 1
            self.store.units.append(row)
            self.lastrowid = row["id"]
            return

        if norm.startswith("update units set is_archived = 1"):
            uid = int(params[0])
            for u in self.store.units:
                if u["id"] == uid:
                    u["is_archived"] = 1
            return

        if "from units u left join rent_payments rp" in norm:
            month_date = params[0]
            owner_id = int(params[1]) if len(params) > 1 else None
            rows = []
            for u in sorted(
                [
                    x
                    for x in self.store.units
                    if x["is_archived"] == 0
                    and (owner_id is None or x["owner_id"] == owner_id)
                ],
                key=lambda x: x["unit_number"],
            ):
                pay = next(
                    (
                        p
                        for p in self.store.rent_payments
                        if p["unit_id"] == u["id"] and p["billing_month"] == month_date
                    ),
                    None,
                )
                rows.append(
                    {
                        "unit_id": u["id"],
                        "unit_number": u["unit_number"],
                        "address": u["address"],
                        "tenant_name": u["tenant_name"],
                        "monthly_rent": u["monthly_rent"],
                        "payment_id": pay["id"] if pay else None,
                        "expected_rent": pay["expected_rent"] if pay else None,
                        "amount_paid": pay["amount_paid"] if pay else None,
                        "classification": pay["classification"] if pay else None,
                        "payment_date": pay["payment_date"] if pay else None,
                        "notes": pay["notes"] if pay else None,
                    }
                )
            self._results = rows
            return

        if "from rent_payments rp join units u" in norm and "recorded_by" in norm:
            rows = []
            owner_id = int(params[0]) if "u.owner_id = %s" in norm else None
            for p in self.store.rent_payments:
                unit = next(u for u in self.store.units if u["id"] == p["unit_id"])
                if owner_id is not None and unit["owner_id"] != owner_id:
                    continue
                if "rp.billing_month = %s" in norm:
                    m_idx = 1 if owner_id is not None else 0
                    if p["billing_month"] != params[m_idx]:
                        continue
                user = next(u for u in self.store.users if u["id"] == p["recorded_by"])
                rows.append(
                    {
                        **p,
                        "unit_number": unit["unit_number"],
                        "address": unit["address"],
                        "tenant_name": unit["tenant_name"],
                        "recorded_by_name": user["name"],
                    }
                )
            rows.sort(key=lambda r: (r["billing_month"], r["unit_number"]), reverse=True)
            self._results = rows
            return

        if norm.startswith("select id, unit_number, monthly_rent, is_archived from units where id = %s"):
            uid = int(params[0])
            oid = int(params[1]) if len(params) > 1 else None
            self._results = [
                dict(u)
                for u in self.store.units
                if u["id"] == uid and (oid is None or u["owner_id"] == oid)
            ]
            return

        if norm.startswith("select id, unit_number, monthly_rent, is_archived from units"):
            oid = int(params[0]) if params else None
            self._results = [
                dict(u)
                for u in self.store.units
                if oid is None or u["owner_id"] == oid
            ]
            return

        if norm.startswith("select id, is_archived from units where id = %s"):
            uid = int(params[0])
            oid = int(params[1]) if len(params) > 1 else None
            self._results = [
                dict(u)
                for u in self.store.units
                if u["id"] == uid and (oid is None or u["owner_id"] == oid)
            ]
            return

        if norm.startswith("select id, unit_number, address, monthly_rent, tenant_name, is_archived, archived_at, created_at, updated_at from units"):
            uid = int(params[0])
            oid = int(params[1]) if len(params) > 1 else None
            self._results = [
                dict(u)
                for u in self.store.units
                if u["id"] == uid and (oid is None or u["owner_id"] == oid)
            ]
            return

        if "from rent_payments" in norm and "where rp.billing_month = %s" in norm:
            m = params[0]
            oid = int(params[1]) if len(params) > 1 else None
            self._results = [
                {"unit_id": p["unit_id"]}
                for p in self.store.rent_payments
                if p["billing_month"] == m
                and (
                    oid is None
                    or next(u for u in self.store.units if u["id"] == p["unit_id"])["owner_id"] == oid
                )
            ]
            return

        if norm.startswith("select unit_id from rent_payments where billing_month = %s"):
            m = params[0]
            self._results = [
                {"unit_id": p["unit_id"]}
                for p in self.store.rent_payments
                if p["billing_month"] == m
            ]
            return

        if norm.startswith("insert into rent_payments"):
            self._insert_count += 1
            if self.fail_on_nth_insert and self._insert_count == self.fail_on_nth_insert:
                raise RuntimeError("Simulated DB failure during transaction")
            unit_id, billing_month, expected_rent, amount_paid, classification, payment_date, recorded_by, notes = params
            if any(
                p["unit_id"] == unit_id and p["billing_month"] == billing_month
                for p in self.store.rent_payments
            ):
                raise IntegrityError(msg="Duplicate entry", errno=1062)
            row = {
                "id": self.store._pay_seq,
                "unit_id": unit_id,
                "billing_month": billing_month,
                "expected_rent": Decimal(str(expected_rent)),
                "amount_paid": Decimal(str(amount_paid)),
                "classification": classification,
                "payment_date": payment_date,
                "recorded_by": recorded_by,
                "notes": notes,
                "created_at": datetime.now(timezone.utc),
            }
            self.store._pay_seq += 1
            self.store.rent_payments.append(row)
            self.lastrowid = row["id"]
            return

        raise AssertionError(f"Unexpected SQL in FakeRentCursor: {sql}")

    def fetchone(self):
        return self._results[0] if self._results else None

    def fetchall(self):
        return list(self._results)

    def close(self):
        pass


class FakeTxConn:
    def __init__(self, store: FakeRentStore):
        self.store = store
        self.snap = store.snapshot()

    def commit(self):
        pass

    def rollback(self):
        self.store.restore(self.snap)

    def close(self):
        pass


class RentServiceUnitTests(unittest.TestCase):
    def test_billing_month_parsing(self):
        self.assertEqual(parse_billing_month("2026-12"), date(2026, 12, 1))
        self.assertEqual(parse_billing_month("2026-01-15"), date(2026, 1, 1))
        with self.assertRaises(ValueError):
            parse_billing_month("2026-13")
        with self.assertRaises(ValueError):
            parse_billing_month("bad")

    def test_classification_precision(self):
        self.assertEqual(classify_rent_payment("1500.00", Decimal("1500.00")), "matched")
        self.assertEqual(classify_rent_payment("1499.99", Decimal("1500.00")), "underpaid")
        self.assertEqual(classify_rent_payment("1500.01", Decimal("1500.00")), "overpaid")

    def test_grace_period_boundary(self):
        due = date(2026, 12, 1)
        self.assertFalse(is_month_overdue(due, today=date(2026, 12, 5), grace_period_days=5))
        self.assertTrue(is_month_overdue(due, today=date(2026, 12, 6), grace_period_days=5))


class Session3RentApiTests(unittest.TestCase):
    def setUp(self):
        self.store = FakeRentStore()
        self.fail_on_nth_insert = None
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()

        @contextmanager
        def fake_db_cursor(dictionary=True, commit=False):
            conn = FakeTxConn(self.store)
            cursor = FakeRentCursor(self.store, fail_on_nth_insert=self.fail_on_nth_insert)
            try:
                yield conn, cursor
                if commit:
                    conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                cursor.close()
                conn.close()

        self.p1 = patch("app.auth.decorators.db_cursor", fake_db_cursor)
        self.p2 = patch("app.auth.routes.db_cursor", fake_db_cursor)
        self.p3 = patch("app.units.routes.db_cursor", fake_db_cursor)
        self.p4 = patch("app.rent.routes.db_cursor", fake_db_cursor)
        for p in (self.p1, self.p2, self.p3, self.p4):
            p.start()

    def tearDown(self):
        for p in (self.p1, self.p2, self.p3, self.p4):
            p.stop()

    def _setup_users_and_units(self):
        self.client.post(
            "/api/auth/register",
            json={
                "name": "Manager",
                "email": "mgr@rentflow.local",
                "password": "Password123!",
                "role": "manager",
            },
        )
        mgr_token = self.client.post(
            "/api/auth/login",
            json={"email": "mgr@rentflow.local", "password": "Password123!"},
        ).get_json()["access_token"]
        mgr_headers = {"Authorization": f"Bearer {mgr_token}"}

        self.client.post(
            "/api/auth/register",
            headers=mgr_headers,
            json={
                "name": "Contractor",
                "email": "con@rentflow.local",
                "password": "Password123!",
                "role": "contractor",
            },
        )
        con_token = self.client.post(
            "/api/auth/login",
            json={"email": "con@rentflow.local", "password": "Password123!"},
        ).get_json()["access_token"]
        con_headers = {"Authorization": f"Bearer {con_token}"}

        u1 = self.client.post(
            "/api/units",
            headers=mgr_headers,
            json={
                "unit_number": "Apt 101",
                "address": "10 Main St",
                "monthly_rent": 1500,
                "tenant_name": "=Alice",
            },
        ).get_json()["unit"]
        u2 = self.client.post(
            "/api/units",
            headers=mgr_headers,
            json={
                "unit_number": "Apt 102",
                "address": "10 Main St",
                "monthly_rent": 1800,
                "tenant_name": "Bob Smith",
            },
        ).get_json()["unit"]
        u3 = self.client.post(
            "/api/units",
            headers=mgr_headers,
            json={
                "unit_number": "Apt 103",
                "address": "10 Main St",
                "monthly_rent": 2000,
                "tenant_name": "Clara Lee",
            },
        ).get_json()["unit"]

        return mgr_headers, con_headers, (u1, u2, u3)

    def test_contractor_blocked_from_all_rent_endpoints(self):
        _mgr_h, con_h, (u1, _u2, _u3) = self._setup_users_and_units()
        self.assertEqual(self.client.get("/api/rent/roll", headers=con_h).status_code, 403)
        self.assertEqual(self.client.get("/api/rent/payments", headers=con_h).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/rent/payments",
                headers=con_h,
                json={"unit_id": u1["id"], "billing_month": "2026-12", "amount_paid": 1500},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/rent/bulk",
                headers=con_h,
                json={"billing_month": "2026-12", "rows": []},
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/rent/export-csv", headers=con_h).status_code, 403)

    def test_single_payment_duplicate_and_archived_unit_rejected(self):
        mgr_h, _con_h, (u1, u2, _u3) = self._setup_users_and_units()

        ok = self.client.post(
            "/api/rent/payments",
            headers=mgr_h,
            json={
                "unit_id": u1["id"],
                "billing_month": "2026-12",
                "amount_paid": 1500,
                "notes": "Wire",
            },
        )
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(ok.get_json()["payment"]["classification"], "matched")

        # Duplicate monthly submission -> 409
        dup = self.client.post(
            "/api/rent/payments",
            headers=mgr_h,
            json={
                "unit_id": u1["id"],
                "billing_month": "2026-12",
                "amount_paid": 1500,
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Archived unit cannot receive new rent payments
        self.client.post(f"/api/units/{u2['id']}/archive", headers=mgr_h)
        arch = self.client.post(
            "/api/rent/payments",
            headers=mgr_h,
            json={
                "unit_id": u2["id"],
                "billing_month": "2026-12",
                "amount_paid": 1800,
            },
        )
        self.assertEqual(arch.status_code, 400)

    def test_bulk_rent_classifications_duplicates_invalid_and_csv_export(self):
        mgr_h, _con_h, _units = self._setup_users_and_units()

        res = self.client.post(
            "/api/rent/bulk",
            headers=mgr_h,
            json={
                "billing_month": "2026-11",
                "payment_date": "2026-11-03",
                "rows": [
                    {"unit_identifier": "apt 101", "amount": 1500},
                    {"unit_identifier": "Apt 102", "amount": 1200},
                    {"unit_identifier": "Apt 103", "amount": 2250},
                    {"unit_identifier": "Unknown-999", "amount": 900},
                    {"unit_identifier": "Apt 101", "amount": 1500},
                    {"unit_identifier": "Apt 102", "amount": -10},
                ],
            },
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["summary"]["recorded_count"], 3)
        self.assertEqual(body["summary"]["matched"], 1)
        self.assertEqual(body["summary"]["underpaid"], 1)
        self.assertEqual(body["summary"]["overpaid"], 1)
        self.assertEqual(body["summary"]["unmatched"], 1)
        self.assertEqual(body["summary"]["duplicate"], 1)
        self.assertEqual(body["summary"]["invalid"], 1)

        # CSV export for 2026-11
        csv_resp = self.client.get("/api/rent/export-csv?month=2026-11", headers=mgr_h)
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp.content_type)
        rows = list(csv.reader(io.StringIO(csv_resp.get_data(as_text=True))))
        self.assertEqual(rows[0][0], "Unit Number")
        # Tenant name "=Alice" neutralized with leading apostrophe
        self.assertEqual(rows[1][2], "'=Alice")
        self.assertEqual(rows[1][6], "matched")
        self.assertEqual(rows[2][6], "underpaid")
        self.assertEqual(rows[3][6], "overpaid")

    def test_bulk_rent_rolls_back_transaction_on_db_error(self):
        mgr_h, _con_h, _units = self._setup_users_and_units()
        self.fail_on_nth_insert = 2

        with self.assertRaises(RuntimeError):
            self.client.post(
                "/api/rent/bulk",
                headers=mgr_h,
                json={
                    "billing_month": "2026-10",
                    "rows": [
                        {"unit_identifier": "Apt 101", "amount": 1500},
                        {"unit_identifier": "Apt 102", "amount": 1800},
                    ],
                },
            )
        # First row must have been rolled back!
        self.assertEqual(len(self.store.rent_payments), 0)


if __name__ == "__main__":
    unittest.main()
