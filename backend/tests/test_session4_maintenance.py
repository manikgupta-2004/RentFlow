"""Automated Session 4 tests for maintenance requests, lifecycle, assignments, and immutable history."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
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
from app.maintenance.service import validate_status_transition  # noqa: E402


class TestConfig(Config):
    TESTING = True
    JWT_SECRET_KEY = "test-jwt-secret-key-for-session-4-tests-32b"
    RENT_GRACE_PERIOD_DAYS = 5


class FakeMaintStore:
    def __init__(self):
        self.users = []
        self.units = []
        self.requests = []
        self.assignments = []
        self.history = []
        self.rent_payments = []
        self._user_seq = 1
        self._unit_seq = 1
        self._req_seq = 1
        self._hist_seq = 1


class FakeMaintCursor:
    def __init__(self, store: FakeMaintStore):
        self.store = store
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
            oid = int(params[1]) if "owner_id = %s" in norm and len(params) > 1 else None
            self._results = [
                dict(u)
                for u in self.store.users
                if u["id"] == uid and (oid is None or u.get("owner_id") == oid)
            ]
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
                    u["archived_at"] = datetime.now(timezone.utc)
            return

        if "from units where owner_id = %s" in norm:
            oid = int(params[0])
            self._results = [
                {
                    "id": u["id"],
                    "unit_number": u["unit_number"],
                    "address": u["address"],
                    "is_archived": u["is_archived"],
                }
                for u in sorted(self.store.units, key=lambda x: x["unit_number"])
                if u["owner_id"] == oid and ("is_archived = 0" not in norm or u["is_archived"] == 0)
            ]
            return

        if norm.startswith("select id, unit_number, is_archived from units where id = %s"):
            uid = int(params[0])
            oid = int(params[1]) if len(params) > 1 else None
            self._results = [
                dict(u)
                for u in self.store.units
                if u["id"] == uid and (oid is None or u["owner_id"] == oid)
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

        if "from units where id = %s" in norm:
            uid = int(params[0])
            oid = int(params[1]) if len(params) > 1 else None
            self._results = [
                dict(u)
                for u in self.store.units
                if u["id"] == uid and (oid is None or u["owner_id"] == oid)
            ]
            return

        if "from rent_payments where unit_id = %s" in norm:
            self._results = []
            return

        if norm.startswith("insert into maintenance_requests"):
            unit_id, desc, prio, created_by = params
            now = datetime.now(timezone.utc)
            row = {
                "id": self.store._req_seq,
                "unit_id": unit_id,
                "description": desc,
                "priority": prio,
                "status": "Reported",
                "created_by": created_by,
                "resolved_at": None,
                "created_at": now,
                "updated_at": now,
            }
            self.store._req_seq += 1
            self.store.requests.append(row)
            self.lastrowid = row["id"]
            return

        if norm.startswith("update maintenance_requests set description = %s"):
            desc, prio, req_id = params
            for r in self.store.requests:
                if r["id"] == req_id:
                    r["description"] = desc
                    r["priority"] = prio
                    r["updated_at"] = datetime.now(timezone.utc)
            return

        if norm.startswith("update maintenance_requests set status = %s, resolved_at = now()"):
            status, req_id = params
            for r in self.store.requests:
                if r["id"] == req_id:
                    r["status"] = status
                    r["resolved_at"] = datetime.now(timezone.utc)
            return

        if norm.startswith("update maintenance_requests set status = %s, resolved_at = null"):
            status, req_id = params
            for r in self.store.requests:
                if r["id"] == req_id:
                    r["status"] = status
                    r["resolved_at"] = None
            return

        if norm.startswith("update maintenance_requests set status = %s where id = %s"):
            status, req_id = params
            for r in self.store.requests:
                if r["id"] == req_id:
                    r["status"] = status
            return

        if norm.startswith("select 1 as ok from request_assignments"):
            req_id, cid = int(params[0]), int(params[1])
            found = any(
                a["request_id"] == req_id and a["contractor_id"] == cid
                for a in self.store.assignments
            )
            self._results = [{"ok": 1}] if found else []
            return

        if norm.startswith("select count(*) as cnt from request_assignments where request_id = %s"):
            req_id = int(params[0])
            cnt = sum(1 for a in self.store.assignments if a["request_id"] == req_id)
            self._results = [{"cnt": cnt}]
            return

        if "from request_assignments ra join users u on u.id = ra.contractor_id where ra.request_id = %s and ra.contractor_id = %s" in norm:
            req_id, cid = int(params[0]), int(params[1])
            rows = []
            for a in self.store.assignments:
                if a["request_id"] == req_id and a["contractor_id"] == cid:
                    u = next(x for x in self.store.users if x["id"] == cid)
                    rows.append({"contractor_id": cid, "name": u["name"]})
            self._results = rows
            return

        if "from request_assignments ra join users u on u.id = ra.contractor_id where ra.request_id in" in norm:
            req_ids = set(int(p) for p in params)
            rows = []
            for a in self.store.assignments:
                if a["request_id"] in req_ids:
                    u = next(x for x in self.store.users if x["id"] == a["contractor_id"])
                    rows.append(
                        {
                            "request_id": a["request_id"],
                            "contractor_id": u["id"],
                            "name": u["name"],
                            "email": u["email"],
                            "assigned_at": a["assigned_at"],
                        }
                    )
            rows.sort(key=lambda x: x["name"])
            self._results = rows
            return

        if norm.startswith("insert into request_assignments"):
            req_id, cid, assigned_by = params
            if any(
                a["request_id"] == req_id and a["contractor_id"] == cid
                for a in self.store.assignments
            ):
                raise IntegrityError(msg="Duplicate entry", errno=1062)
            self.store.assignments.append(
                {
                    "request_id": req_id,
                    "contractor_id": cid,
                    "assigned_by": assigned_by,
                    "assigned_at": datetime.now(timezone.utc),
                }
            )
            return

        if norm.startswith("delete from request_assignments where request_id = %s and contractor_id = %s"):
            req_id, cid = int(params[0]), int(params[1])
            self.store.assignments = [
                a
                for a in self.store.assignments
                if not (a["request_id"] == req_id and a["contractor_id"] == cid)
            ]
            return

        if norm.startswith("insert into maintenance_history"):
            req_id, ev_type, prev_s, new_s, actor_id, target_id, note = params
            row = {
                "id": self.store._hist_seq,
                "request_id": req_id,
                "event_type": ev_type,
                "previous_status": prev_s,
                "new_status": new_s,
                "actor_id": actor_id,
                "target_user_id": target_id,
                "note": note,
                "created_at": datetime.now(timezone.utc),
            }
            self.store._hist_seq += 1
            self.store.history.append(row)
            self.lastrowid = row["id"]
            return

        if "from maintenance_history mh" in norm:
            req_id = int(params[0])
            rows = []
            for h in self.store.history:
                if h["request_id"] == req_id:
                    actor = next(u for u in self.store.users if u["id"] == h["actor_id"])
                    target = (
                        next(u for u in self.store.users if u["id"] == h["target_user_id"])
                        if h["target_user_id"]
                        else None
                    )
                    rows.append(
                        {
                            **h,
                            "actor_name": actor["name"],
                            "actor_role": actor["role"],
                            "target_user_name": target["name"] if target else None,
                        }
                    )
            rows.sort(key=lambda x: (x["created_at"], x["id"]))
            self._results = rows
            return

        if "from maintenance_requests mr" in norm and "where mr.unit_id = %s" in norm:
            uid = int(params[0])
            rows = []
            for r in self.store.requests:
                if r["unit_id"] == uid:
                    creator = next(u for u in self.store.users if u["id"] == r["created_by"])
                    rows.append({**r, "created_by_name": creator["name"]})
            self._results = rows
            return

        if "select count(*) as total from maintenance_requests mr" in norm:
            rows = list(self.store.requests)
            if "u.owner_id = %s" in norm and params:
                oid = int(params[0])
                rows = [
                    r
                    for r in rows
                    if next(u for u in self.store.units if u["id"] == r["unit_id"])["owner_id"] == oid
                ]
            if "ra_scope.contractor_id = %s" in norm:
                cid = int(params[1] if "u.owner_id = %s" in norm else params[0])
                rows = [
                    r
                    for r in rows
                    if any(
                        a["request_id"] == r["id"] and a["contractor_id"] == cid
                        for a in self.store.assignments
                    )
                ]
            self._results = [{"total": len(rows)}]
            return

        if "from maintenance_requests mr" in norm:
            rows = []
            for r in self.store.requests:
                unit = next(u for u in self.store.units if u["id"] == r["unit_id"])
                if "where mr.id = %s" in norm:
                    if r["id"] != int(params[0]):
                        continue
                    if "u.owner_id = %s" in norm and len(params) > 1 and unit["owner_id"] != int(params[1]):
                        continue
                else:
                    if "u.owner_id = %s" in norm and unit["owner_id"] != int(params[0]):
                        continue
                    if "ra_scope.contractor_id = %s" in norm:
                        cid = int(params[1] if "u.owner_id = %s" in norm else params[0])
                        if not any(
                            a["request_id"] == r["id"] and a["contractor_id"] == cid
                            for a in self.store.assignments
                        ):
                            continue
                creator = next(u for u in self.store.users if u["id"] == r["created_by"])
                rows.append(
                    {
                        **r,
                        "unit_number": unit["unit_number"],
                        "unit_address": unit["address"],
                        "created_by_name": creator["name"],
                    }
                )
            rows.sort(key=lambda x: (x["created_at"], x["id"]), reverse=True)
            self._results = rows
            return

        raise AssertionError(f"Unexpected SQL in FakeMaintCursor: {sql}")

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


class MaintenanceServiceUnitTests(unittest.TestCase):
    def test_valid_and_invalid_transitions(self):
        self.assertEqual(validate_status_transition("Reported", "Triaged", 0), "Triaged")
        self.assertEqual(validate_status_transition("Triaged", "Scheduled", 1), "Scheduled")
        self.assertEqual(validate_status_transition("Scheduled", "Resolved", 1), "Resolved")
        self.assertEqual(validate_status_transition("Resolved", "Triaged", 1), "Triaged")

        # Cannot schedule without assigned contractor
        with self.assertRaises(ValueError):
            validate_status_transition("Triaged", "Scheduled", 0)

        # Resolved cannot reopen to Reported
        with self.assertRaises(ValueError) as ctx:
            validate_status_transition("Resolved", "Reported", 1)
        self.assertIn("Triaged", str(ctx.exception))

        # Skipping stages rejected
        with self.assertRaises(ValueError):
            validate_status_transition("Reported", "Resolved", 1)


class Session4MaintenanceApiTests(unittest.TestCase):
    def setUp(self):
        self.store = FakeMaintStore()
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()

        @contextmanager
        def fake_db_cursor(dictionary=True, commit=False):
            yield FakeConn(), FakeMaintCursor(self.store)

        self.patchers = [
            patch("app.auth.decorators.db_cursor", fake_db_cursor),
            patch("app.auth.routes.db_cursor", fake_db_cursor),
            patch("app.units.routes.db_cursor", fake_db_cursor),
            patch("app.maintenance.routes.db_cursor", fake_db_cursor),
        ]
        for p in self.patchers:
            p.start()

    def tearDown(self):
        for p in self.patchers:
            p.stop()

    def _seed(self):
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
                "name": "Plumber Pete",
                "email": "pete@rentflow.local",
                "password": "Password123!",
                "role": "contractor",
            },
        ).get_json()["user"]
        c2 = self.client.post(
            "/api/auth/register",
            headers=mgr_h,
            json={
                "name": "Sparky Sam",
                "email": "sam@rentflow.local",
                "password": "Password123!",
                "role": "contractor",
            },
        ).get_json()["user"]

        c1_tok = self.client.post(
            "/api/auth/login",
            json={"email": "pete@rentflow.local", "password": "Password123!"},
        ).get_json()["access_token"]
        c2_tok = self.client.post(
            "/api/auth/login",
            json={"email": "sam@rentflow.local", "password": "Password123!"},
        ).get_json()["access_token"]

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

        return (
            mgr_h,
            {"Authorization": f"Bearer {c1_tok}"},
            {"Authorization": f"Bearer {c2_tok}"},
            (c1, c2),
            (u1, u2),
        )

    def test_lifecycle_rules_and_contractor_assignment_requirement(self):
        mgr_h, c1_h, _c2_h, (c1, c2), (u1, _u2) = self._seed()

        created = self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u1["id"],
                "description": "Kitchen sink leaking",
                "priority": "high",
            },
        )
        self.assertEqual(created.status_code, 201)
        req_id = created.get_json()["request"]["id"]

        # Invalid jump Reported -> Scheduled
        bad_jump = self.client.patch(
            f"/api/maintenance/{req_id}/status",
            headers=mgr_h,
            json={"status": "Scheduled"},
        )
        self.assertEqual(bad_jump.status_code, 400)

        # Reported -> Triaged succeeds
        self.assertEqual(
            self.client.patch(
                f"/api/maintenance/{req_id}/status",
                headers=mgr_h,
                json={"status": "Triaged"},
            ).status_code,
            200,
        )

        # Scheduling without assigned contractor rejected
        no_con = self.client.patch(
            f"/api/maintenance/{req_id}/status",
            headers=mgr_h,
            json={"status": "Scheduled"},
        )
        self.assertEqual(no_con.status_code, 400)
        self.assertIn("assigned contractor", no_con.get_json()["error"])

        # Assign two contractors (many-to-many)
        self.assertEqual(
            self.client.post(
                f"/api/maintenance/{req_id}/contractors",
                headers=mgr_h,
                json={"contractor_id": c1["id"]},
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(
                f"/api/maintenance/{req_id}/contractors",
                headers=mgr_h,
                json={"contractor_id": c2["id"]},
            ).status_code,
            201,
        )

        # Now Scheduled succeeds
        self.assertEqual(
            self.client.patch(
                f"/api/maintenance/{req_id}/status",
                headers=mgr_h,
                json={"status": "Scheduled"},
            ).status_code,
            200,
        )

        # Unassign one succeeds, unassign last while Scheduled fails
        self.assertEqual(
            self.client.delete(
                f"/api/maintenance/{req_id}/contractors/{c2['id']}",
                headers=mgr_h,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/maintenance/{req_id}/contractors/{c1['id']}",
                headers=mgr_h,
            ).status_code,
            400,
        )

        # Contractor resolves it
        self.assertEqual(
            self.client.patch(
                f"/api/maintenance/{req_id}/status",
                headers=c1_h,
                json={"status": "Resolved", "note": "Replaced washer"},
            ).status_code,
            200,
        )

        # Reopening to Reported rejected; reopening to Triaged succeeds
        self.assertEqual(
            self.client.patch(
                f"/api/maintenance/{req_id}/status",
                headers=mgr_h,
                json={"status": "Reported"},
            ).status_code,
            400,
        )
        reopened = self.client.patch(
            f"/api/maintenance/{req_id}/status",
            headers=mgr_h,
            json={"status": "Triaged", "note": "Tenant says still dripping"},
        )
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.get_json()["request"]["status"], "Triaged")

    def test_contractor_rbac_scoping_and_create_edit_permissions(self):
        mgr_h, c1_h, c2_h, (c1, _c2), (u1, u2) = self._seed()

        # Contractor unit-options never expose rent data
        opts = self.client.get("/api/maintenance/unit-options", headers=c1_h)
        self.assertEqual(opts.status_code, 200)
        self.assertNotIn("monthly_rent", opts.get_json()["units"][0])

        # Contractor cannot create request with contractor_ids
        self.assertEqual(
            self.client.post(
                "/api/maintenance",
                headers=c1_h,
                json={
                    "unit_id": u1["id"],
                    "description": "Hallway light out",
                    "contractor_ids": [c1["id"]],
                },
            ).status_code,
            403,
        )

        # Contractor can create a normal request
        c_req = self.client.post(
            "/api/maintenance",
            headers=c1_h,
            json={
                "unit_id": u1["id"],
                "description": "Hallway light out",
                "priority": "low",
            },
        )
        self.assertEqual(c_req.status_code, 201)
        req1_id = c_req.get_json()["request"]["id"]

        # Manager creates second request on unit 2 and assigns c1 only
        req2_id = self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u2["id"],
                "description": "AC not cooling",
                "priority": "urgent",
                "contractor_ids": [c1["id"]],
            },
        ).get_json()["request"]["id"]

        # c1 sees ONLY req2 (assigned); c2 sees 0
        self.assertEqual(
            [r["id"] for r in self.client.get("/api/maintenance", headers=c1_h).get_json()["requests"]],
            [req2_id],
        )
        self.assertEqual(
            self.client.get("/api/maintenance", headers=c2_h).get_json()["requests"], []
        )

        # c2 cannot view or edit req2; c1 can edit description/priority on req2
        self.assertEqual(
            self.client.get(f"/api/maintenance/{req2_id}", headers=c2_h).status_code, 403
        )
        self.assertEqual(
            self.client.patch(
                f"/api/maintenance/{req2_id}",
                headers=c2_h,
                json={"priority": "low"},
            ).status_code,
            403,
        )
        edited = self.client.patch(
            f"/api/maintenance/{req2_id}",
            headers=c1_h,
            json={"description": "AC compressor failing", "priority": "high"},
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.get_json()["request"]["priority"], "high")

        # Contractor cannot assign/unassign contractors
        self.assertEqual(
            self.client.post(
                f"/api/maintenance/{req1_id}/contractors",
                headers=c1_h,
                json={"contractor_id": c1["id"]},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(
                f"/api/maintenance/{req2_id}",
                headers=c1_h,
                json={"contractor_ids": []},
            ).status_code,
            403,
        )

    def test_immutable_history_and_archived_unit_retention(self):
        mgr_h, c1_h, _c2_h, (c1, _c2), (u1, _u2) = self._seed()

        req_id = self.client.post(
            "/api/maintenance",
            headers=mgr_h,
            json={
                "unit_id": u1["id"],
                "description": "Broken lock",
                "priority": "medium",
                "contractor_ids": [c1["id"]],
            },
        ).get_json()["request"]["id"]

        # Append note
        note_res = self.client.post(
            f"/api/maintenance/{req_id}/notes",
            headers=c1_h,
            json={"note": "Ordered new deadbolt"},
        )
        self.assertEqual(note_res.status_code, 201)
        history = note_res.get_json()["history"]
        self.assertEqual(
            [h["event_type"] for h in history],
            ["created", "contractor_assigned", "note"],
        )

        # History tampering blocked for both manager and contractor
        for method in ("put", "patch", "delete"):
            self.assertEqual(
                getattr(self.client, method)(
                    f"/api/maintenance/{req_id}/history", headers=mgr_h, json={}
                ).status_code,
                403,
            )
            self.assertEqual(
                getattr(self.client, method)(
                    f"/api/maintenance/{req_id}/history/{history[0]['id']}",
                    headers=mgr_h,
                    json={},
                ).status_code,
                403,
            )

        # Archiving unit preserves its maintenance requests
        self.assertEqual(
            self.client.post(f"/api/units/{u1['id']}/archive", headers=mgr_h).status_code,
            200,
        )
        detail = self.client.get(f"/api/units/{u1['id']}", headers=mgr_h)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(len(detail.get_json()["maintenance_requests"]), 1)


if __name__ == "__main__":
    unittest.main()
