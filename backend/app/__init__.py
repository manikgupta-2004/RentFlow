"""Flask application factory and extension setup for RentFlow."""

from flask import Flask, jsonify
from flask_bcrypt import Bcrypt
from flask_cors import CORS
from flask_jwt_extended import JWTManager

from .config import Config
from .db import get_db_connection

bcrypt = Bcrypt()
jwt = JWTManager()


def create_app(config_class=Config):
    """Create and configure the RentFlow Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    bcrypt.init_app(app)
    jwt.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    @jwt.unauthorized_loader
    def handle_missing_token(reason):
        return jsonify({"error": reason or "Missing authorization token"}), 401

    @jwt.invalid_token_loader
    def handle_invalid_token(reason):
        return jsonify({"error": reason or "Invalid authorization token"}), 401

    @jwt.expired_token_loader
    def handle_expired_token(_jwt_header, _jwt_payload):
        return jsonify({"error": "Session expired. Please sign in again."}), 401

    from .auth import auth_bp
    from .units import units_bp
    from .rent import rent_bp
    from .maintenance import maintenance_bp
    from .dashboard import dashboard_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(units_bp)
    app.register_blueprint(rent_bp)
    app.register_blueprint(maintenance_bp)
    app.register_blueprint(dashboard_bp)

    @app.get("/api/health")
    def health_check():
        """Verify API liveness and database connectivity."""
        db_status = "ok"
        try:
            conn = get_db_connection()
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            cur.close()
            conn.close()
        except Exception as exc:
            db_status = f"error: {type(exc).__name__}"

        status_code = 200 if db_status == "ok" else 503
        return (
            jsonify(
                {
                    "status": "ok" if db_status == "ok" else "degraded",
                    "database": db_status,
                    "grace_period_days": app.config["RENT_GRACE_PERIOD_DAYS"],
                }
            ),
            status_code,
        )

    @app.errorhandler(404)
    def not_found(_err):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(_err):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(500)
    def server_error(_err):
        return jsonify({"error": "Internal server error"}), 500

    return app
