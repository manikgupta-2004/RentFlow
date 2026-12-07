"""Initialize RentFlow MySQL tables and immutability triggers in the target DB_NAME."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app  # noqa: E402
from app.config import Config  # noqa: E402
from app.db import db_cursor  # noqa: E402


def initialize_database(app=None):
    """Apply DDL statements from schema.sql into the configured DB_NAME."""
    flask_app = app or create_app(Config)
    schema_text = (Path(__file__).resolve().parent / "schema.sql").read_text()

    # Split main DDL before DELIMITER $$ triggers
    ddl_part, _, trigger_part = schema_text.partition("DROP TRIGGER IF EXISTS")
    statements = []
    for raw_stmt in ddl_part.split(";"):
        lines = [
            line
            for line in raw_stmt.splitlines()
            if line.strip() and not line.strip().startswith("--")
        ]
        stmt = "\n".join(lines).strip()
        if not stmt:
            continue
        upper = stmt.upper()
        if upper.startswith("CREATE DATABASE") or upper.startswith("USE "):
            continue
        statements.append(stmt)

    with flask_app.app_context():
        with db_cursor(commit=True) as (_conn, cursor):
            for stmt in statements:
                cursor.execute(stmt)

            triggers = [
                "DROP TRIGGER IF EXISTS trg_maintenance_history_no_update",
                "DROP TRIGGER IF EXISTS trg_maintenance_history_no_delete",
                """
                CREATE TRIGGER trg_maintenance_history_no_update
                BEFORE UPDATE ON maintenance_history
                FOR EACH ROW
                BEGIN
                  SIGNAL SQLSTATE '45000'
                    SET MESSAGE_TEXT = 'maintenance_history is append-only and cannot be modified';
                END
                """.strip(),
                """
                CREATE TRIGGER trg_maintenance_history_no_delete
                BEFORE DELETE ON maintenance_history
                FOR EACH ROW
                BEGIN
                  SIGNAL SQLSTATE '45000'
                    SET MESSAGE_TEXT = 'maintenance_history is append-only and cannot be deleted';
                END
                """.strip(),
            ]
            if trigger_part:
                for trig in triggers:
                    try:
                        cursor.execute(trig)
                    except Exception as exc:
                        print(f"Warning: trigger setup skipped ({exc})")

    print(f"Initialized schema cleanly in database '{flask_app.config['DB_NAME']}'")


if __name__ == "__main__":
    initialize_database()
