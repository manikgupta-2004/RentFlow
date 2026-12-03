"""MySQL connection pool and transaction helpers using mysql-connector-python."""

from contextlib import contextmanager
from flask import current_app
from mysql.connector import pooling


_pool = None


def init_db_pool(app):
    """Initialize a reusable MySQL connection pool for the Flask app."""
    global _pool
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
