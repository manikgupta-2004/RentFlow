"""Automated Session 2 tests for authentication, JWT RBAC, and unit management.

Uses a lightweight in-memory cursor/connection stub for `app.db.db_cursor` so
route handlers, bcrypt hashing, JWT claims, input validation, and role
restrictions can be tested deterministically even before local `.env` MySQL
credentials are configured.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

from mysql.connector import IntegrityError

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402


class TestConfig(Config):
    TESTING = True
    JWT_SECRET_KEY = "test-jwt-secret-key-for-session-2-tests"
    RENT_GRACE_PERIOD_DAYS = 5


class FakeStore:
    """In-memory relational state backing FakeCursor."""

    def __init__(self):
        self.users = []
        self.units = []
        self.maintenance_requests = []
        self.rent_payments = []
        self._user_seq = 1
        self._unit_seq = 1


class FakeCursor:
    """Minimal parameterized SQL cursor matching Session 2 queries."""

    def __init__(self, store: FakeStore):
        self.store = store
        self.lastrowid = None
        self._results = []

    def execute(self, sql, params=()):
        normalized = " ".join(sql.split()).lower()
        self._results = []

        if normalized.startswith("select count(*) as total from users"):
            self._results = [{"total": len(self.store.users)}]
            return

        if normalized.startswith("insert into users"):
            name, email, password_hash, role, owner_id = params
            if any(u["email"] == email for u in self.store.users):
                raise IntegrityError(msg="Duplicate entry", errno=1062)
            row = {
                "id": self.store._user_seq,
                "name": name,
                "email": email,
                "password_hash": password_hash,
                "role": role,
                "owner_id": owner_id,
                "is_active": 1,
                "created_at": datetime.now(timezone.utc),
            }
            self.store._user_seq += 1
            self.store.users.append(row)
            self.lastrowid = row["id"]
            return

        if normalized.startswith("update users set owner_id = %s where id = %s"):
            owner_id, uid = int(params[0]), int(params[1])
            for u in self.store.users:
                if u["id"] == uid:
                    u["owner_id"] = owner_id
            return

        if "from users where id = %s" in normalized:
            uid = int(params[0])
            self._results = [dict(u) for u in self.store.users if u["id"] == uid]
            return

        if "from users where email = %s" in normalized:
            email = params[0]
            self._results = [dict(u) for u in self.store.users if u["email"] == email]
            return

        if "from users where role = 'contractor' and is_active = 1" in normalized:
            owner_id = int(params[0]) if params else None
            self._results = [
                dict(u)
                for u in sorted(self.store.users, key=lambda x: x["name"])
                if u["role"] == "contractor"
                and u["is_active"] == 1
                and (owner_id is None or u.get("owner_id") == owner_id)
            ]
            return

        if normalized.startswith("insert into units"):
            owner_id, unit_number, address, monthly_rent, tenant_name = params
            if any(
                u["owner_id"] == owner_id and u["unit_number"] == unit_number
                for u in self.store.units
            ):
                raise IntegrityError(msg="Duplicate entry", errno=1062)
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

        if "from units" in normalized and normalized.startswith("select"):
            rows = [dict(u) for u in self.store.units]
            if "where id = %s" in normalized:
                uid = int(params[0])
                rows = [u for u in rows if u["id"] == uid]
                if "owner_id = %s" in normalized and len(params) > 1:
                    oid = int(params[1])
                    rows = [u for u in rows if u["owner_id"] == oid]
            else:
                if "owner_id = %s" in normalized and params:
                    oid = int(params[0])
                    rows = [u for u in rows if u["owner_id"] == oid]
                if "is_archived = 0" in normalized:
                    rows = [u for u in rows if u["is_archived"] == 0]
                elif "is_archived = 1" in normalized:
                    rows = [u for u in rows if u["is_archived"] == 1]
                if "like %s" in normalized and params:
                    term = params[-1].strip("%").lower()
                    rows = [
                        u
                        for u in rows
                        if term in u["unit_number"].lower()
                        or term in u["address"].lower()
                        or term in u["tenant_name"].lower()
                    ]
                rows.sort(key=lambda u: (u["is_archived"], u["unit_number"]))
            self._results = rows
            return

        if "from maintenance_requests" in normalized:
            self._results = []
            return

        if "from rent_payments" in normalized:
            self._results = []
            return

        if normalized.startswith("update units set unit_number = %s"):
            unit_number, address, monthly_rent, tenant_name, uid, owner_id = params
            if any(
                u["owner_id"] == owner_id
                and u["unit_number"] == unit_number
                and u["id"] != uid
                for u in self.store.units
            ):
                raise IntegrityError(msg="Duplicate entry", errno=1062)
            for u in self.store.units:
                if u["id"] == uid and u["owner_id"] == owner_id:
                    u["unit_number"] = unit_number
                    u["address"] = address
                    u["monthly_rent"] = Decimal(str(monthly_rent))
                    u["tenant_name"] = tenant_name
                    u["updated_at"] = datetime.now(timezone.utc)
            return

        if normalized.startswith("update units set is_archived = 1"):
            uid = int(params[0])
            oid = int(params[1]) if len(params) > 1 else None
            for u in self.store.units:
                if u["id"] == uid and (oid is None or u["owner_id"] == oid):
                    u["is_archived"] = 1
                    u["archived_at"] = datetime.now(timezone.utc)
            return

        if normalized.startswith("update units set is_archived = 0"):
            uid = int(params[0])
            oid = int(params[1]) if len(params) > 1 else None
            for u in self.store.units:
                if u["id"] == uid and (oid is None or u["owner_id"] == oid):
                    u["is_archived"] = 0
                    u["archived_at"] = None
            return

        raise AssertionError(f"Unexpected SQL in FakeCursor: {sql}")

    def fetchone(self):
        return self._results[0] if self._results else None

    def fetchall(self):
        return list(self._results)

    def close(self):
        pass


class FakeConn:
    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class Session2AuthAndUnitsTests(unittest.TestCase):
    def setUp(self):
        self.store = FakeStore()
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()

        @contextmanager
        def fake_db_cursor(dictionary=True, commit=False):
            yield FakeConn(), FakeCursor(self.store)

        self.patcher_auth_dec = patch("app.auth.decorators.db_cursor", fake_db_cursor)
        self.patcher_auth_rt = patch("app.auth.routes.db_cursor", fake_db_cursor)
        self.patcher_units_rt = patch("app.units.routes.db_cursor", fake_db_cursor)
        self.patcher_auth_dec.start()
        self.patcher_auth_rt.start()
        self.patcher_units_rt.start()

    def tearDown(self):
        self.patcher_auth_dec.stop()
        self.patcher_auth_rt.stop()
        self.patcher_units_rt.stop()

    def _bootstrap_manager_and_contractor(self):
        res = self.client.post(
            "/api/auth/register",
            json={
                "name": "Alex Manager",
                "email": "manager@rentflow.local",
                "password": "Password123!",
                "role": "manager",
            },
        )
        self.assertEqual(res.status_code, 201)

        login_mgr = self.client.post(
            "/api/auth/login",
            json={"email": "manager@rentflow.local", "password": "Password123!"},
        )
        self.assertEqual(login_mgr.status_code, 200)
        mgr_token = login_mgr.get_json()["access_token"]

        res_c = self.client.post(
            "/api/auth/register",
            headers={"Authorization": f"Bearer {mgr_token}"},
            json={
                "name": "Sam Plumber",
                "email": "contractor@rentflow.local",
                "password": "Password123!",
                "role": "contractor",
            },
        )
        self.assertEqual(res_c.status_code, 201)

        login_c = self.client.post(
            "/api/auth/login",
            json={"email": "contractor@rentflow.local", "password": "Password123!"},
        )
        self.assertEqual(login_c.status_code, 200)
        con_token = login_c.get_json()["access_token"]
        return mgr_token, con_token

    def test_bootstrap_requires_first_user_to_be_manager(self):
        res = self.client.post(
            "/api/auth/register",
            json={
                "name": "Sam Contractor",
                "email": "c@rentflow.local",
                "password": "Password123!",
                "role": "contractor",
            },
        )
        self.assertEqual(res.status_code, 400)

    def test_login_rejects_wrong_password_and_hashes_password(self):
        self._bootstrap_manager_and_contractor()
        self.assertNotEqual(self.store.users[0]["password_hash"], "Password123!")
        self.assertTrue(self.store.users[0]["password_hash"].startswith("$2b$"))

        bad = self.client.post(
            "/api/auth/login",
            json={"email": "manager@rentflow.local", "password": "WrongPassword"},
        )
        self.assertEqual(bad.status_code, 401)

    def test_unauthenticated_requests_rejected_with_401(self):
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/api/units").status_code, 401)
        self.assertEqual(self.client.post("/api/units", json={}).status_code, 401)

    def test_contractor_blocked_from_units_and_user_creation(self):
        _mgr_token, con_token = self._bootstrap_manager_and_contractor()
        headers = {"Authorization": f"Bearer {con_token}"}

        create_unit = self.client.post(
            "/api/units",
            headers=headers,
            json={
                "unit_number": "101",
                "address": "123 Main St",
                "monthly_rent": 1400,
                "tenant_name": "Jane Doe",
            },
        )
        self.assertEqual(create_unit.status_code, 403)
        self.assertEqual(self.client.get("/api/units", headers=headers).status_code, 403)
        self.assertEqual(self.client.get("/api/auth/contractors", headers=headers).status_code, 403)

        reg_other = self.client.post(
            "/api/auth/register",
            headers=headers,
            json={
                "name": "Rogue",
                "email": "rogue@rentflow.local",
                "password": "Password123!",
                "role": "manager",
            },
        )
        self.assertEqual(reg_other.status_code, 403)

    def test_manager_unit_crud_archive_and_restore(self):
        mgr_token, con_token = self._bootstrap_manager_and_contractor()
        mgr_headers = {"Authorization": f"Bearer {mgr_token}"}
        con_headers = {"Authorization": f"Bearer {con_token}"}

        # Create
        created = self.client.post(
            "/api/units",
            headers=mgr_headers,
            json={
                "unit_number": "Apt 2B",
                "address": "45 Oak Avenue",
                "monthly_rent": "1850.50",
                "tenant_name": "Priya Nair",
            },
        )
        self.assertEqual(created.status_code, 201)
        unit_id = created.get_json()["unit"]["id"]

        # Duplicate unit_number -> 409
        dup = self.client.post(
            "/api/units",
            headers=mgr_headers,
            json={
                "unit_number": "Apt 2B",
                "address": "Other",
                "monthly_rent": 1000,
                "tenant_name": "Someone",
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Edit
        edited = self.client.put(
            f"/api/units/{unit_id}",
            headers=mgr_headers,
            json={
                "unit_number": "Apt 2B",
                "address": "45 Oak Avenue, Suite 2B",
                "monthly_rent": 1900,
                "tenant_name": "Priya Nair",
            },
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.get_json()["unit"]["monthly_rent"], 1900.0)

        # Contractor cannot archive/restore
        self.assertEqual(
            self.client.post(f"/api/units/{unit_id}/archive", headers=con_headers).status_code,
            403,
        )

        # Archive removes from default portfolio view, keeps under include_archived=true
        archived = self.client.post(f"/api/units/{unit_id}/archive", headers=mgr_headers)
        self.assertEqual(archived.status_code, 200)
        self.assertTrue(archived.get_json()["unit"]["is_archived"])

        active_list = self.client.get("/api/units", headers=mgr_headers).get_json()["units"]
        self.assertEqual(len(active_list), 0)

        all_list = self.client.get(
            "/api/units?include_archived=true", headers=mgr_headers
        ).get_json()["units"]
        self.assertEqual(len(all_list), 1)

        # Restore
        restored = self.client.post(f"/api/units/{unit_id}/restore", headers=mgr_headers)
        self.assertEqual(restored.status_code, 200)
        self.assertFalse(restored.get_json()["unit"]["is_archived"])

    def test_unit_validation_search_detail_and_bootstrap_status(self):
        before = self.client.get("/api/auth/bootstrap-status")
        self.assertEqual(before.status_code, 200)
        self.assertTrue(before.get_json()["needs_bootstrap"])

        mgr_token, _con_token = self._bootstrap_manager_and_contractor()
        mgr_headers = {"Authorization": f"Bearer {mgr_token}"}

        after = self.client.get("/api/auth/bootstrap-status")
        self.assertFalse(after.get_json()["needs_bootstrap"])

        bad_rent = self.client.post(
            "/api/units",
            headers=mgr_headers,
            json={
                "unit_number": "101",
                "address": "10 Pine St",
                "monthly_rent": -50,
                "tenant_name": "Alex",
            },
        )
        self.assertEqual(bad_rent.status_code, 400)

        u1 = self.client.post(
            "/api/units",
            headers=mgr_headers,
            json={
                "unit_number": "101",
                "address": "10 Pine St",
                "monthly_rent": 1200,
                "tenant_name": "Alex Rivera",
            },
        ).get_json()["unit"]

        detail = self.client.get(f"/api/units/{u1['id']}", headers=mgr_headers)
        self.assertEqual(detail.status_code, 200)
        body = detail.get_json()
        self.assertEqual(body["unit"]["unit_number"], "101")
        self.assertEqual(body["maintenance_requests"], [])
        self.assertEqual(body["rent_payments"], [])

        search = self.client.get("/api/units?search=Rivera", headers=mgr_headers)
        self.assertEqual(len(search.get_json()["units"]), 1)

        # Cannot restore an active unit
        bad_restore = self.client.post(
            f"/api/units/{u1['id']}/restore", headers=mgr_headers
        )
        self.assertEqual(bad_restore.status_code, 400)


if __name__ == "__main__":
    unittest.main()
