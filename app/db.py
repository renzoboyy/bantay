import os

import psycopg
from psycopg.rows import dict_row

DEV_URL = "postgresql://bantay:bantay_dev@localhost:5432/bantay"
# Any fixed number. Requests share this lock and the daily reset takes it alone, so no request sees half old and half new data.
DATA_LOCK = 7106


def connect():
    return psycopg.connect(os.environ.get("DATABASE_URL", DEV_URL), autocommit=True, row_factory=dict_row)


def get_conn():
    """One connection per request. Each ledger operation opens its own transaction."""
    # shortcut: no connection pool, add psycopg_pool when request volume makes connecting the bottleneck
    with connect() as conn:
        conn.execute("SELECT pg_advisory_lock_shared(%s)", (DATA_LOCK,))  # let go when the connection closes
        yield conn
