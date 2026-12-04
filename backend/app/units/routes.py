"""Property units management API routes (Property Manager only)."""

from decimal import Decimal, InvalidOperation
from flask import Blueprint, current_app, jsonify, request
from mysql.connector import IntegrityError

from ..auth import role_required
from ..db import db_cursor

units_bp = Blueprint("units", __name__, url_prefix="/api/units")


def _serialize_unit(row):
    return {
        "id": row["id"],
        "unit_number": row["unit_number"],
        "address": row["address"],
        "monthly_rent": float(row["monthly_rent"]),
        "tenant_name": row["tenant_name"],
        "is_archived": bool(row["is_archived"]),
        "archived_at": row["archived_at"].isoformat() if row["archived_at"] else None,
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


def _validate_unit_payload(data):
    unit_number = (data.get("unit_number") or "").strip()
    address = (data.get("address") or "").strip()
    tenant_name = (data.get("tenant_name") or "").strip()
    raw_rent = data.get("monthly_rent")

    if not unit_number or len(unit_number) > 50:
        return None, "Unit number is required (1-50 characters)"
    if not address or len(address) > 255:
        return None, "Address is required (1-255 characters)"
    if not tenant_name or len(tenant_name) > 120:
        return None, "Tenant name is required (1-120 characters)"

    try:
        rent = Decimal(str(raw_rent))
        if not rent.is_finite() or rent <= 0:
            return None, "Monthly rent must be greater than 0"
        rent = rent.quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        return None, "Monthly rent must be a valid positive number"

    return {
        "unit_number": unit_number,
        "address": address,
        "monthly_rent": rent,
        "tenant_name": tenant_name,
    }, None


@units_bp.get("")
@role_required("manager")
def list_units():
    """List portfolio units, defaulting to active (non-archived) units."""
    include_archived = (request.args.get("include_archived") or "false").lower()
    search = (request.args.get("search") or "").strip()

    conditions = []
    params = []

    if include_archived == "false":
        conditions.append("is_archived = 0")
    elif include_archived == "only":
        conditions.append("is_archived = 1")
    elif include_archived != "true":
        return jsonify({"error": "include_archived must be true, false, or only"}), 400

    if search:
        like = f"%{search}%"
        conditions.append(
            "(unit_number LIKE %s OR address LIKE %s OR tenant_name LIKE %s)"
        )
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with db_cursor(dictionary=True) as (_conn, cursor):
        cursor.execute(
            f"""
            SELECT id, unit_number, address, monthly_rent, tenant_name,
                   is_archived, archived_at, created_at, updated_at
            FROM units
            {where_sql}
            ORDER BY is_archived ASC, unit_number ASC
            """,
            tuple(params),
        )
        units = [_serialize_unit(row) for row in cursor.fetchall()]

    return (
        jsonify(
            {
                "units": units,
                "grace_period_days": current_app.config["RENT_GRACE_PERIOD_DAYS"],
            }
        ),
        200,
    )


@units_bp.get("/<int:unit_id>")
@role_required("manager")
def get_unit(unit_id):
    """Fetch a single unit along with its maintenance requests and rent payments."""
    with db_cursor(dictionary=True) as (_conn, cursor):
        cursor.execute(
            """
            SELECT id, unit_number, address, monthly_rent, tenant_name,
                   is_archived, archived_at, created_at, updated_at
            FROM units
            WHERE id = %s
            """,
            (unit_id,),
        )
        unit = cursor.fetchone()
        if not unit:
            return jsonify({"error": "Unit not found"}), 404

        cursor.execute(
            """
            SELECT mr.id, mr.unit_id, mr.description, mr.priority, mr.status,
                   mr.created_by, u.name AS created_by_name,
                   mr.resolved_at, mr.created_at, mr.updated_at
            FROM maintenance_requests mr
            JOIN users u ON u.id = mr.created_by
            WHERE mr.unit_id = %s
            ORDER BY mr.created_at DESC
            """,
            (unit_id,),
        )
        maintenance_requests = [
            {
                "id": r["id"],
                "unit_id": r["unit_id"],
                "description": r["description"],
                "priority": r["priority"],
                "status": r["status"],
                "created_by": r["created_by"],
                "created_by_name": r["created_by_name"],
                "resolved_at": r["resolved_at"].isoformat() if r["resolved_at"] else None,
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            }
            for r in cursor.fetchall()
        ]

        cursor.execute(
            """
            SELECT id, billing_month, expected_rent, amount_paid, classification,
                   payment_date, notes, created_at
            FROM rent_payments
            WHERE unit_id = %s
            ORDER BY billing_month DESC
            """,
            (unit_id,),
        )
        rent_payments = [
            {
                "id": p["id"],
                "billing_month": p["billing_month"].isoformat()[:7],
                "expected_rent": float(p["expected_rent"]),
                "amount_paid": float(p["amount_paid"]),
                "classification": p["classification"],
                "payment_date": p["payment_date"].isoformat() if p["payment_date"] else None,
                "notes": p["notes"],
                "created_at": p["created_at"].isoformat() if p["created_at"] else None,
            }
            for p in cursor.fetchall()
        ]

    return (
        jsonify(
            {
                "unit": _serialize_unit(unit),
                "maintenance_requests": maintenance_requests,
                "rent_payments": rent_payments,
                "grace_period_days": current_app.config["RENT_GRACE_PERIOD_DAYS"],
            }
        ),
        200,
    )


@units_bp.post("")
@role_required("manager")
def create_unit():
    """Create a new rental unit."""
    payload, error = _validate_unit_payload(request.get_json(silent=True) or {})
    if error:
        return jsonify({"error": error}), 400

    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        try:
            cursor.execute(
                """
                INSERT INTO units (unit_number, address, monthly_rent, tenant_name)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    payload["unit_number"],
                    payload["address"],
                    payload["monthly_rent"],
                    payload["tenant_name"],
                ),
            )
            unit_id = cursor.lastrowid
        except IntegrityError:
            return jsonify({"error": "A unit with this unit number already exists"}), 409

        cursor.execute(
            """
            SELECT id, unit_number, address, monthly_rent, tenant_name,
                   is_archived, archived_at, created_at, updated_at
            FROM units
            WHERE id = %s
            """,
            (unit_id,),
        )
        created = cursor.fetchone()

    return jsonify({"unit": _serialize_unit(created)}), 201


@units_bp.put("/<int:unit_id>")
@role_required("manager")
def update_unit(unit_id):
    """Update unit details (unit number, address, monthly rent, tenant name)."""
    payload, error = _validate_unit_payload(request.get_json(silent=True) or {})
    if error:
        return jsonify({"error": error}), 400

    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        cursor.execute("SELECT id FROM units WHERE id = %s", (unit_id,))
        if not cursor.fetchone():
            return jsonify({"error": "Unit not found"}), 404

        try:
            cursor.execute(
                """
                UPDATE units
                SET unit_number = %s,
                    address = %s,
                    monthly_rent = %s,
                    tenant_name = %s
                WHERE id = %s
                """,
                (
                    payload["unit_number"],
                    payload["address"],
                    payload["monthly_rent"],
                    payload["tenant_name"],
                    unit_id,
                ),
            )
        except IntegrityError:
            return jsonify({"error": "A unit with this unit number already exists"}), 409

        cursor.execute(
            """
            SELECT id, unit_number, address, monthly_rent, tenant_name,
                   is_archived, archived_at, created_at, updated_at
            FROM units
            WHERE id = %s
            """,
            (unit_id,),
        )
        updated = cursor.fetchone()

    return jsonify({"unit": _serialize_unit(updated)}), 200


@units_bp.post("/<int:unit_id>/archive")
@role_required("manager")
def archive_unit(unit_id):
    """Archive a unit without deleting its historical payments or maintenance requests."""
    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        cursor.execute(
            "SELECT id, is_archived FROM units WHERE id = %s", (unit_id,)
        )
        unit = cursor.fetchone()
        if not unit:
            return jsonify({"error": "Unit not found"}), 404
        if unit["is_archived"]:
            return jsonify({"error": "Unit is already archived"}), 400

        cursor.execute(
            """
            UPDATE units
            SET is_archived = 1, archived_at = NOW()
            WHERE id = %s
            """,
            (unit_id,),
        )
        cursor.execute(
            """
            SELECT id, unit_number, address, monthly_rent, tenant_name,
                   is_archived, archived_at, created_at, updated_at
            FROM units
            WHERE id = %s
            """,
            (unit_id,),
        )
        updated = cursor.fetchone()

    return jsonify({"unit": _serialize_unit(updated)}), 200


@units_bp.post("/<int:unit_id>/restore")
@role_required("manager")
def restore_unit(unit_id):
    """Restore an archived unit back into the active portfolio."""
    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        cursor.execute(
            "SELECT id, is_archived FROM units WHERE id = %s", (unit_id,)
        )
        unit = cursor.fetchone()
        if not unit:
            return jsonify({"error": "Unit not found"}), 404
        if not unit["is_archived"]:
            return jsonify({"error": "Unit is not archived"}), 400

        cursor.execute(
            """
            UPDATE units
            SET is_archived = 0, archived_at = NULL
            WHERE id = %s
            """,
            (unit_id,),
        )
        cursor.execute(
            """
            SELECT id, unit_number, address, monthly_rent, tenant_name,
                   is_archived, archived_at, created_at, updated_at
            FROM units
            WHERE id = %s
            """,
            (unit_id,),
        )
        updated = cursor.fetchone()

    return jsonify({"unit": _serialize_unit(updated)}), 200
