"""MySQL connection pool and transaction helpers using mysql-connector-python."""

from contextlib import contextmanager
from pathlib import Path
import tempfile
from flask import current_app
from mysql.connector import pooling


_pool = None
_temp_ca_file = None


def _build_ssl_kwargs(app):
    global _temp_ca_file
    if app.config.get("DB_SSL_DISABLED"):
        return {"ssl_disabled": True}
    ssl_ca = app.config.get("DB_SSL_CA")
    if ssl_ca:
        return {"ssl_ca": ssl_ca, "ssl_verify_cert": True}
    ssl_ca_pem = app.config.get("DB_SSL_CA_PEM")
    if ssl_ca_pem:
        if _temp_ca_file is None or not Path(_temp_ca_file).exists():
            tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".pem", delete=False)
            tmp.write(ssl_ca_pem.replace("\\n", "\n"))
            tmp.flush()
            tmp.close()
            _temp_ca_file = tmp.name
        return {"ssl_ca": _temp_ca_file, "ssl_verify_cert": True}
    return {}


def init_db_pool(app):
    """Initialize a reusable MySQL connection pool for the Flask app."""
    global _pool
    ssl_kwargs = _build_ssl_kwargs(app)
    _pool = pooling.MySQLConnectionPool(
        pool_name="rentflow_pool",
        pool_size=int(app.config.get("DB_POOL_SIZE", 5)),
        pool_reset_session=True,
        host=app.config["DB_HOST"],
        port=app.config["DB_PORT"],
        user=app.config["DB_USER"],
        password=app.config["DB_PASSWORD"],
        database=app.config["DB_NAME"],
        charset="utf8mb4",
        use_unicode=True,
        **ssl_kwargs,
    )


def get_db_connection():
    """Return a pooled MySQL connection, initializing the pool on demand."""
    global _pool
    if _pool is None:
        init_db_pool(current_app)
    return _pool.get_connection()


@contextmanager
def db_cursor(dictionary=True, commit=False):
    """Context manager yielding a MySQL cursor and handling commit/rollback."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=dictionary)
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
