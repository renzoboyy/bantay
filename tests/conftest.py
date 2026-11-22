import hashlib
import os
from pathlib import Path

import psycopg
import psycopg.sql
import pytest

# Same credentials as docker-compose.yml and CI; tests use their own database so dev data is never touched.
ADMIN_URL = "postgresql://bantay:bantay_dev@localhost:5432/bantay"
# Overridable so two test runs on one machine can each use their own database.
TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://bantay:bantay_dev@localhost:5432/bantay_test")
TEST_DB = psycopg.conninfo.conninfo_to_dict(TEST_URL)["dbname"]
os.environ["DATABASE_URL"] = TEST_URL  # the API under test must use the test database too
SCHEMA = (Path(__file__).parent.parent / "db" / "schema.sql").read_text(encoding="utf-8")


@pytest.fixture(scope="session", autouse=True)
def test_database():
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB,)).fetchone():
            admin.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(TEST_DB)))


@pytest.fixture
def conn():
    """A fresh, empty schema for every test."""
    with psycopg.connect(TEST_URL, autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        c.execute(SCHEMA)
        yield c


@pytest.fixture
def institution_id(conn):
    return conn.execute(
        "INSERT INTO institutions (name, kind) VALUES ('Sample Bank', 'bank') RETURNING id"
    ).fetchone()[0]


@pytest.fixture
def accounts(conn, institution_id):
    """Maria and Ben, each funded with ₱10,000, with month-old accounts."""
    rows = conn.execute(
        "INSERT INTO accounts (institution_id, holder_name, created_at)"
        " VALUES (%s, 'Maria', now() - interval '30 days'), (%s, 'Ben', now() - interval '30 days') RETURNING id",
        (institution_id, institution_id),
    ).fetchall()
    for (account_id,) in rows:
        fund_to(conn, account_id, 1000000)
    return rows[0][0], rows[1][0]


def balance(conn, account_id):
    return conn.execute("SELECT balance_centavos FROM accounts WHERE id = %s", (account_id,)).fetchone()[0]


ANDREA_TOKEN = "test-andrea-token-000000"
SOFIA_TOKEN = "test-sofia-token-0000000"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def fund_to(conn, account_id, target):
    """Top an account up to `target` centavos through the ledger, so balances always equal their entries."""
    from app import ledger

    ledger.fund(conn, account_id, target - balance(conn, account_id))


@pytest.fixture
def analysts(conn):
    """An analyst and a senior. Returns their ids; their tokens are ANDREA_TOKEN and SOFIA_TOKEN."""
    h = lambda t: hashlib.sha256(t.encode()).hexdigest()
    rows = conn.execute(
        "INSERT INTO analysts (name, role, token_hash) VALUES ('Andrea', 'analyst', %s), ('Sofia', 'senior', %s) RETURNING id",
        (h(ANDREA_TOKEN), h(SOFIA_TOKEN)),
    ).fetchall()
    return rows[0][0], rows[1][0]


@pytest.fixture
def held_case(conn, accounts):
    """Maria tries to send Ben ₱48,000; it is held. Returns the case id."""
    from uuid import uuid4

    from app import ledger

    maria, ben = accounts
    fund_to(conn, maria, 5000000)
    t = ledger.transfer(conn, uuid4(), maria, ben, 4800000)
    return conn.execute("SELECT id FROM cases WHERE transfer_id = %s", (t["id"],)).fetchone()[0]
