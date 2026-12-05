"""Maintenance requests, lifecycle transitions, contractor assignments, and immutable history routes."""

from flask import Blueprint, g, jsonify, request
from mysql.connector import IntegrityError

from ..auth import role_required
from ..db import db_cursor
from .service import (
    append_history,
    normalize_priority,
    validate_status_transition,
)

maintenance_bp = Blueprint("maintenance", __name__, url_prefix="/api/maintenance")


def _is_contractor_assigned(cursor, req_id, contractor_id):
    cursor.execute(
        """
        SELECT 1 AS ok
        FROM request_assignments
        WHERE request_id = %s AND contractor_id = %s
        """,
        (req_id, contractor_id),
    )
    return cursor.fetchone() is not None


def _fetch_assignments_map(cursor, request_ids):
    if not request_ids:
        return {}
    placeholders = ", ".join(["%s"] * len(request_ids))
    cursor.execute(
        f"""
        SELECT ra.request_id, u.id AS contractor_id, u.name, u.email, ra.assigned_at
        FROM request_assignments ra
        JOIN users u ON u.id = ra.contractor_id
        WHERE ra.request_id IN ({placeholders})
        ORDER BY u.name ASC
        """,
        tuple(request_ids),
    )
    mapping = {rid: [] for rid in request_ids}
    for row in cursor.fetchall():
        mapping[row["request_id"]].append(
            {
                "id": row["contractor_id"],
                "name": row["name"],
                "email": row["email"],
                "assigned_at": row["assigned_at"].isoformat()
                if row["assigned_at"]
                else None,
            }
        )
    return mapping


def _serialize_request(row, contractors):
    return {
        "id": row["id"],
        "unit_id": row["unit_id"],
        "unit_number": row["unit_number"],
        "unit_address": row["unit_address"],
        "description": row["description"],
        "priority": row["priority"],
        "status": row["status"],
        "created_by": row["created_by"],
        "created_by_name": row["created_by_name"],
        "assigned_contractors": contractors,
        "resolved_at": row["resolved_at"].isoformat() if row["resolved_at"] else None,
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


def _fetch_history(cursor, req_id):
    cursor.execute(
        """
        SELECT mh.id, mh.request_id, mh.event_type, mh.previous_status, mh.new_status,
               mh.actor_id, actor.name AS actor_name, actor.role AS actor_role,
               mh.target_user_id, target.name AS target_user_name,
               mh.note, mh.created_at
        FROM maintenance_history mh
        JOIN users actor ON actor.id = mh.actor_id
        LEFT JOIN users target ON target.id = mh.target_user_id
        WHERE mh.request_id = %s
        ORDER BY mh.created_at ASC, mh.id ASC
        """,
        (req_id,),
    )
    return [
        {
            "id": h["id"],
            "request_id": h["request_id"],
            "event_type": h["event_type"],
            "previous_status": h["previous_status"],
            "new_status": h["new_status"],
            "actor_id": h["actor_id"],
            "actor_name": h["actor_name"],
            "actor_role": h["actor_role"],
            "target_user_id": h["target_user_id"],
            "target_user_name": h["target_user_name"],
            "note": h["note"],
            "created_at": h["created_at"].isoformat() if h["created_at"] else None,
        }
        for h in cursor.fetchall()
    ]


def _load_request_or_404(cursor, req_id):
    cursor.execute(
        """
        SELECT mr.id, mr.unit_id, u.unit_number, u.address AS unit_address,
               mr.description, mr.priority, mr.status,
               mr.created_by, creator.name AS created_by_name,
               mr.resolved_at, mr.created_at, mr.updated_at
        FROM maintenance_requests mr
        JOIN units u ON u.id = mr.unit_id
        JOIN users creator ON creator.id = mr.created_by
        WHERE mr.id = %s
        """,
        (req_id,),
    )
    return cursor.fetchone()


def _authorize_request_access(cursor, req_id, user):
    if user["role"] == "manager":
        return True
    return _is_contractor_assigned(cursor, req_id, user["id"])


@maintenance_bp.get("/unit-options")
@role_required("manager", "contractor")
def unit_options():
    """Return active unit IDs, numbers, and addresses without exposing any rent data."""
    with db_cursor(dictionary=True) as (_conn, cursor):
        cursor.execute(
            """
            SELECT id, unit_number, address
            FROM units
            WHERE is_archived = 0
            ORDER BY unit_number ASC
            """
        )
        units = [
            {
                "id": u["id"],
                "unit_number": u["unit_number"],
                "address": u["address"],
            }
            for u in cursor.fetchall()
        ]
    return jsonify({"units": units}), 200


@maintenance_bp.get("")
@role_required("manager", "contractor")
def list_requests():
    """List maintenance requests scoped to viewer's permissions."""
    user = g.current_user
    params = []
    where_clause = ""
    if user["role"] == "contractor":
        where_clause = """
            WHERE EXISTS (
                SELECT 1 FROM request_assignments ra_scope
                WHERE ra_scope.request_id = mr.id AND ra_scope.contractor_id = %s
            )
        """
        params.append(user["id"])

    with db_cursor(dictionary=True) as (_conn, cursor):
        cursor.execute(
            f"""
            SELECT mr.id, mr.unit_id, u.unit_number, u.address AS unit_address,
                   mr.description, mr.priority, mr.status,
                   mr.created_by, creator.name AS created_by_name,
                   mr.resolved_at, mr.created_at, mr.updated_at
            FROM maintenance_requests mr
            JOIN units u ON u.id = mr.unit_id
            JOIN users creator ON creator.id = mr.created_by
            {where_clause}
            ORDER BY mr.created_at DESC, mr.id DESC
            """,
            tuple(params),
        )
        rows = cursor.fetchall()
        assignments_map = _fetch_assignments_map(cursor, [r["id"] for r in rows])

    requests_list = [
        _serialize_request(r, assignments_map.get(r["id"], [])) for r in rows
    ]
    return jsonify({"requests": requests_list, "total": len(requests_list)}), 200


@maintenance_bp.get("/<int:req_id>")
@role_required("manager", "contractor")
def get_request(req_id):
    """Fetch full details, assigned contractors, and immutable history for one request."""
    user = g.current_user
    with db_cursor(dictionary=True) as (_conn, cursor):
        row = _load_request_or_404(cursor, req_id)
        if not row:
            return jsonify({"error": "Maintenance request not found"}), 404
        if not _authorize_request_access(cursor, req_id, user):
            return (
                jsonify({"error": "Forbidden: you are not assigned to this request"}),
                403,
            )
        assignments = _fetch_assignments_map(cursor, [req_id]).get(req_id, [])
        history = _fetch_history(cursor, req_id)

    return (
        jsonify(
            {
                "request": _serialize_request(row, assignments),
                "history": history,
            }
        ),
        200,
    )


@maintenance_bp.post("")
@role_required("manager", "contractor")
def create_request():
    """Create a maintenance request (managers or contractors)."""
    user = g.current_user
    data = request.get_json(silent=True) or {}

    if "contractor_ids" in data and data["contractor_ids"] is not None:
        if user["role"] != "manager":
            return (
                jsonify({"error": "Forbidden: only property managers can assign contractors"}),
                403,
            )

    try:
        unit_id = int(data.get("unit_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid unit_id is required"}), 400

    description = (data.get("description") or "").strip()
    if not description:
        return jsonify({"error": "Description is required"}), 400

    try:
        priority = normalize_priority(data.get("priority"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    initial_note = (data.get("note") or "").strip() or None
    contractor_ids = data.get("contractor_ids") or []
    if not isinstance(contractor_ids, list):
        return jsonify({"error": "contractor_ids must be a list"}), 400

    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        cursor.execute(
            "SELECT id, unit_number, is_archived FROM units WHERE id = %s",
            (unit_id,),
        )
        unit = cursor.fetchone()
        if not unit:
            return jsonify({"error": "Unit not found"}), 404
        if unit["is_archived"]:
            return (
                jsonify({"error": "Cannot create maintenance request for an archived unit"}),
                400,
            )

        cursor.execute(
            """
            INSERT INTO maintenance_requests (unit_id, description, priority, status, created_by)
            VALUES (%s, %s, %s, 'Reported', %s)
            """,
            (unit_id, description, priority, user["id"]),
        )
        req_id = cursor.lastrowid

        append_history(
            cursor,
            request_id=req_id,
            event_type="created",
            actor_id=user["id"],
            new_status="Reported",
            note=initial_note or f"Request created with priority '{priority}'",
        )

        # Optional initial contractor assignment for managers only
        for raw_cid in dict.fromkeys(contractor_ids):
            try:
                cid = int(raw_cid)
            except (TypeError, ValueError):
                return jsonify({"error": "contractor_ids must contain integers"}), 400
            cursor.execute(
                "SELECT id, name, role, is_active FROM users WHERE id = %s",
                (cid,),
            )
            contractor = cursor.fetchone()
            if not contractor or contractor["role"] != "contractor" or not contractor["is_active"]:
                return jsonify({"error": f"Active contractor {cid} not found"}), 404
            cursor.execute(
                """
                INSERT INTO request_assignments (request_id, contractor_id, assigned_by)
                VALUES (%s, %s, %s)
                """,
                (req_id, cid, user["id"]),
            )
            append_history(
                cursor,
                request_id=req_id,
                event_type="contractor_assigned",
                actor_id=user["id"],
                target_user_id=cid,
                note=f"Assigned contractor {contractor['name']}",
            )

        row = _load_request_or_404(cursor, req_id)
        assignments = _fetch_assignments_map(cursor, [req_id]).get(req_id, [])
        history = _fetch_history(cursor, req_id)

    return (
        jsonify(
            {
                "request": _serialize_request(row, assignments),
                "history": history,
            }
        ),
        201,
    )


@maintenance_bp.route("/<int:req_id>", methods=["PATCH", "PUT"])
@role_required("manager", "contractor")
def edit_request(req_id):
    """Edit description and/or priority (cannot alter contractor assignments or status here)."""
    user = g.current_user
    data = request.get_json(silent=True) or {}

    if "assigned_contractors" in data or "contractor_ids" in data:
        return (
            jsonify(
                {
                    "error": (
                        "Forbidden: contractor assignments can only be changed via "
                        "manager assignment endpoints"
                    )
                }
            ),
            403,
        )
    if "status" in data:
        return (
            jsonify(
                {
                    "error": "Use PATCH /api/maintenance/<id>/status to change request status"
                }
            ),
            400,
        )

    has_desc = "description" in data
    has_prio = "priority" in data
    if not has_desc and not has_prio:
        return jsonify({"error": "Provide description and/or priority to update"}), 400

    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        row = _load_request_or_404(cursor, req_id)
        if not row:
            return jsonify({"error": "Maintenance request not found"}), 404
        if not _authorize_request_access(cursor, req_id, user):
            return (
                jsonify({"error": "Forbidden: you are not assigned to this request"}),
                403,
            )

        new_desc = row["description"]
        new_prio = row["priority"]
        changes = []

        if has_desc:
            candidate = (data.get("description") or "").strip()
            if not candidate:
                return jsonify({"error": "Description cannot be empty"}), 400
            if candidate != row["description"]:
                new_desc = candidate
                changes.append("description updated")

        if has_prio:
            try:
                candidate_prio = normalize_priority(data.get("priority"))
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400
            if candidate_prio != row["priority"]:
                changes.append(f"priority changed {row['priority']} -> {candidate_prio}")
                new_prio = candidate_prio

        if changes:
            cursor.execute(
                """
                UPDATE maintenance_requests
                SET description = %s, priority = %s
                WHERE id = %s
                """,
                (new_desc, new_prio, req_id),
            )
            append_history(
                cursor,
                request_id=req_id,
                event_type="edited",
                actor_id=user["id"],
                note="; ".join(changes),
            )

        updated = _load_request_or_404(cursor, req_id)
        assignments = _fetch_assignments_map(cursor, [req_id]).get(req_id, [])
        history = _fetch_history(cursor, req_id)

    return (
        jsonify({"request": _serialize_request(updated, assignments), "history": history}),
        200,
    )


@maintenance_bp.patch("/<int:req_id>/status")
@role_required("manager", "contractor")
def transition_status(req_id):
    """Transition request status following Goal 4 lifecycle rules."""
    user = g.current_user
    data = request.get_json(silent=True) or {}
    target_status_raw = data.get("status")
    note = (data.get("note") or "").strip() or None

    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        row = _load_request_or_404(cursor, req_id)
        if not row:
            return jsonify({"error": "Maintenance request not found"}), 404
        if not _authorize_request_access(cursor, req_id, user):
            return (
                jsonify({"error": "Forbidden: you are not assigned to this request"}),
                403,
            )

        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM request_assignments WHERE request_id = %s",
            (req_id,),
        )
        assigned_count = cursor.fetchone()["cnt"]

        try:
            target_status = validate_status_transition(
                row["status"], target_status_raw, assigned_count
            )
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        if target_status == "Resolved":
            cursor.execute(
                """
                UPDATE maintenance_requests
                SET status = %s, resolved_at = NOW()
                WHERE id = %s
                """,
                (target_status, req_id),
            )
        elif row["status"] == "Resolved" and target_status == "Triaged":
            cursor.execute(
                """
                UPDATE maintenance_requests
                SET status = %s, resolved_at = NULL
                WHERE id = %s
                """,
                (target_status, req_id),
            )
        else:
            cursor.execute(
                "UPDATE maintenance_requests SET status = %s WHERE id = %s",
                (target_status, req_id),
            )

        append_history(
            cursor,
            request_id=req_id,
            event_type="status_changed",
            previous_status=row["status"],
            new_status=target_status,
            actor_id=user["id"],
            note=note,
        )

        updated = _load_request_or_404(cursor, req_id)
        assignments = _fetch_assignments_map(cursor, [req_id]).get(req_id, [])
        history = _fetch_history(cursor, req_id)

    return (
        jsonify({"request": _serialize_request(updated, assignments), "history": history}),
        200,
    )


@maintenance_bp.post("/<int:req_id>/contractors")
@role_required("manager")
def assign_contractor(req_id):
    """Assign a contractor to a maintenance request (Manager only)."""
    data = request.get_json(silent=True) or {}
    try:
        contractor_id = int(data.get("contractor_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid contractor_id is required"}), 400

    note = (data.get("note") or "").strip() or None

    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        row = _load_request_or_404(cursor, req_id)
        if not row:
            return jsonify({"error": "Maintenance request not found"}), 404

        cursor.execute(
            "SELECT id, name, role, is_active FROM users WHERE id = %s",
            (contractor_id,),
        )
        contractor = cursor.fetchone()
        if not contractor or contractor["role"] != "contractor" or not contractor["is_active"]:
            return jsonify({"error": "Active contractor not found"}), 404

        try:
            cursor.execute(
                """
                INSERT INTO request_assignments (request_id, contractor_id, assigned_by)
                VALUES (%s, %s, %s)
                """,
                (req_id, contractor_id, g.current_user["id"]),
            )
        except IntegrityError:
            return jsonify({"error": "Contractor is already assigned to this request"}), 409

        append_history(
            cursor,
            request_id=req_id,
            event_type="contractor_assigned",
            actor_id=g.current_user["id"],
            target_user_id=contractor_id,
            note=note or f"Assigned contractor {contractor['name']}",
        )

        assignments = _fetch_assignments_map(cursor, [req_id]).get(req_id, [])
        history = _fetch_history(cursor, req_id)

    return (
        jsonify({"assigned_contractors": assignments, "history": history}),
        201,
    )


@maintenance_bp.delete("/<int:req_id>/contractors/<int:contractor_id>")
@role_required("manager")
def unassign_contractor(req_id, contractor_id):
    """Remove a contractor assignment from a maintenance request (Manager only)."""
    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        row = _load_request_or_404(cursor, req_id)
        if not row:
            return jsonify({"error": "Maintenance request not found"}), 404

        cursor.execute(
            """
            SELECT ra.contractor_id, u.name
            FROM request_assignments ra
            JOIN users u ON u.id = ra.contractor_id
            WHERE ra.request_id = %s AND ra.contractor_id = %s
            """,
            (req_id, contractor_id),
        )
        existing = cursor.fetchone()
        if not existing:
            return jsonify({"error": "Contractor is not assigned to this request"}), 404

        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM request_assignments WHERE request_id = %s",
            (req_id,),
        )
        assigned_count = cursor.fetchone()["cnt"]
        if row["status"] == "Scheduled" and assigned_count <= 1:
            return (
                jsonify(
                    {
                        "error": (
                            "Cannot remove the last assigned contractor while request is Scheduled"
                        )
                    }
                ),
                400,
            )

        cursor.execute(
            """
            DELETE FROM request_assignments
            WHERE request_id = %s AND contractor_id = %s
            """,
            (req_id, contractor_id),
        )

        append_history(
            cursor,
            request_id=req_id,
            event_type="contractor_unassigned",
            actor_id=g.current_user["id"],
            target_user_id=contractor_id,
            note=f"Unassigned contractor {existing['name']}",
        )

        assignments = _fetch_assignments_map(cursor, [req_id]).get(req_id, [])
        history = _fetch_history(cursor, req_id)

    return jsonify({"assigned_contractors": assignments, "history": history}), 200


@maintenance_bp.get("/<int:req_id>/history")
@role_required("manager", "contractor")
def get_history(req_id):
    """Return immutable chronological activity timeline for a request."""
    user = g.current_user
    with db_cursor(dictionary=True) as (_conn, cursor):
        row = _load_request_or_404(cursor, req_id)
        if not row:
            return jsonify({"error": "Maintenance request not found"}), 404
        if not _authorize_request_access(cursor, req_id, user):
            return (
                jsonify({"error": "Forbidden: you are not assigned to this request"}),
                403,
            )
        history = _fetch_history(cursor, req_id)

    return jsonify({"history": history}), 200


@maintenance_bp.post("/<int:req_id>/notes")
@role_required("manager", "contractor")
def add_note(req_id):
    """Append an immutable note to the maintenance request timeline."""
    user = g.current_user
    data = request.get_json(silent=True) or {}
    note = (data.get("note") or "").strip()
    if not note:
        return jsonify({"error": "Note text is required"}), 400

    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        row = _load_request_or_404(cursor, req_id)
        if not row:
            return jsonify({"error": "Maintenance request not found"}), 404
        if not _authorize_request_access(cursor, req_id, user):
            return (
                jsonify({"error": "Forbidden: you are not assigned to this request"}),
                403,
            )

        append_history(
            cursor,
            request_id=req_id,
            event_type="note",
            actor_id=user["id"],
            note=note,
        )
        history = _fetch_history(cursor, req_id)

    return jsonify({"history": history}), 201


@maintenance_bp.route("/<int:req_id>/history", methods=["PUT", "PATCH", "DELETE"])
@maintenance_bp.route(
    "/<int:req_id>/history/<int:entry_id>", methods=["PUT", "PATCH", "DELETE"]
)
@role_required("manager", "contractor")
def block_history_tampering(req_id, entry_id=None):
    """Explicitly reject any attempt to edit or delete maintenance history."""
    return (
        jsonify(
            {"error": "Maintenance history is immutable and cannot be edited or deleted"}
        ),
        403,
    )
