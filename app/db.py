import os

import psycopg
from psycopg.rows import dict_row

DEV_URL = "postgresql://bantay:bantay_dev@localhost:5432/bantay"


def connect():
    return psycopg.connect(os.environ.get("DATABASE_URL", DEV_URL), autocommit=True, row_factory=dict_row)


def get_conn():
    """One connection per request. Each ledger operation opens its own transaction."""
    # shortcut: no connection pool, add psycopg_pool when request volume makes connecting the bottleneck
    with connect() as conn:
        yield conn
