"""Authentication and role-based access control decorators."""

from functools import wraps
from flask import g, jsonify
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from ..db import db_cursor


def load_authenticated_user():
    """Fetch the active user record for the current JWT subject, or None."""
    user_id = get_jwt_identity()
    if not user_id:
        return None
    with db_cursor(dictionary=True) as (_conn, cursor):
        cursor.execute(
            """
            SELECT id, name, email, role, owner_id, is_active, created_at
            FROM users
            WHERE id = %s
            """,
            (int(user_id),),
        )
        user = cursor.fetchone()
    if not user or not user["is_active"]:
        return None
    user["workspace_id"] = user["owner_id"] or user["id"]
    return user


def role_required(*allowed_roles):
    """Enforce JWT authentication and server-side role authorization."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            user = load_authenticated_user()
            if not user:
                return jsonify({"error": "Account not found or inactive"}), 401
            if allowed_roles and user["role"] not in allowed_roles:
                return (
                    jsonify(
                        {
                            "error": (
                                f"Forbidden: requires role {', '.join(allowed_roles)}"
                            )
                        }
                    ),
                    403,
                )
            g.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator
