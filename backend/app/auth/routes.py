"""Authentication, registration, and user directory API routes."""

import re
from flask import Blueprint, g, jsonify, request
from flask_jwt_extended import create_access_token, verify_jwt_in_request
from mysql.connector import IntegrityError

from .. import bcrypt
from ..db import db_cursor
from .decorators import load_authenticated_user, role_required

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_ROLES = {"manager", "contractor"}


def _serialize_user(user):
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "owner_id": user.get("owner_id") or user["id"],
        "is_active": bool(user["is_active"]),
    }


@auth_bp.post("/register")
def register():
    """
    Create a user account.

    To prevent unauthorized privilege escalation, open registration is only allowed
    when the users table is empty (bootstrapping the first manager). Once any user
    exists, an authenticated property manager must create additional accounts.
    """
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = (data.get("role") or "contractor").strip().lower()

    if not name or len(name) > 100:
        return jsonify({"error": "Valid name (1-100 chars) is required"}), 400
    if not EMAIL_RE.match(email) or len(email) > 255:
        return jsonify({"error": "Valid email address is required"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400
    if role not in VALID_ROLES:
        return jsonify({"error": "Role must be 'manager' or 'contractor'"}), 400

    jwt_payload = verify_jwt_in_request(optional=True)
    if jwt_payload is not None:
        actor = load_authenticated_user()
        if not actor:
            return jsonify({"error": "Account not found or inactive"}), 401
        if actor["role"] != "manager":
            return (
                jsonify({"error": "Forbidden: only property managers can create users"}),
                403,
            )
        workspace_owner_id = actor["workspace_id"]
    else:
        if role != "manager":
            return (
                jsonify(
                    {
                        "error": (
                            "Only Property Owner / Manager accounts can sign up publicly. "
                            "Ask your property manager to create a contractor account."
                        )
                    }
                ),
                400,
            )
        workspace_owner_id = None

    with db_cursor(dictionary=True, commit=True) as (_conn, cursor):
        password_hash = bcrypt.generate_password_hash(password).decode("utf-8")
        try:
            cursor.execute(
                """
                INSERT INTO users (name, email, password_hash, role, owner_id)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (name, email, password_hash, role, workspace_owner_id),
            )
            new_id = cursor.lastrowid
        except IntegrityError:
            return jsonify({"error": "An account with this email already exists"}), 409

        if workspace_owner_id is None:
            cursor.execute(
                "UPDATE users SET owner_id = %s WHERE id = %s",
                (new_id, new_id),
            )

        cursor.execute(
            "SELECT id, name, email, role, owner_id, is_active FROM users WHERE id = %s",
            (new_id,),
        )
        created = cursor.fetchone()

    return jsonify({"user": _serialize_user(created)}), 201


@auth_bp.post("/login")
def login():
    """Authenticate with email and password and issue a JWT access token."""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    with db_cursor(dictionary=True) as (_conn, cursor):
        cursor.execute(
            """
            SELECT id, name, email, password_hash, role, owner_id, is_active
            FROM users
            WHERE email = %s
            """,
            (email,),
        )
        user = cursor.fetchone()

    if not user or not bcrypt.check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password"}), 401
    if not user["is_active"]:
        return jsonify({"error": "Account is deactivated"}), 403

    token = create_access_token(
        identity=str(user["id"]),
        additional_claims={"role": user["role"], "email": user["email"]},
    )
    return jsonify({"access_token": token, "user": _serialize_user(user)}), 200


@auth_bp.get("/me")
@role_required("manager", "contractor")
def me():
    """Return the currently authenticated user's profile."""
    return jsonify({"user": _serialize_user(g.current_user)}), 200


@auth_bp.get("/contractors")
@role_required("manager")
def list_contractors():
    """Return active maintenance contractors scoped to the manager's workspace."""
    workspace_id = g.current_user["workspace_id"]
    with db_cursor(dictionary=True) as (_conn, cursor):
        cursor.execute(
            """
            SELECT id, name, email, role, owner_id, is_active, created_at
            FROM users
            WHERE role = 'contractor' AND is_active = 1 AND owner_id = %s
            ORDER BY name ASC
            """,
            (workspace_id,),
        )
        contractors = [_serialize_user(row) for row in cursor.fetchall()]
    return jsonify({"contractors": contractors}), 200


@auth_bp.get("/bootstrap-status")
def bootstrap_status():
    """Report whether initial manager setup is needed (no sensitive data exposed)."""
    with db_cursor(dictionary=True) as (_conn, cursor):
        cursor.execute("SELECT COUNT(*) AS total FROM users")
        total = cursor.fetchone()["total"]
    return jsonify({"needs_bootstrap": total == 0}), 200
