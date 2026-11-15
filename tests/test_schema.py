import psycopg
import pytest

INSERT_ACCOUNT = "INSERT INTO accounts (institution_id, holder_name, balance_centavos) VALUES (%s, 'Maria', %s)"


def count_accounts(conn):
    return conn.execute("SELECT count(*) FROM accounts WHERE kind = 'customer'").fetchone()[0]


def test_negative_balance_is_rejected(conn, institution_id):
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(INSERT_ACCOUNT, (institution_id, -10000))
    assert count_accounts(conn) == 0


def test_zero_balance_is_allowed(conn, institution_id):
    conn.execute(INSERT_ACCOUNT, (institution_id, 0))
    assert count_accounts(conn) == 1


def test_ledger_entries_are_append_only(conn, accounts):
    from uuid import uuid4

    from app import ledger

    maria, ben = accounts
    ledger.transfer(conn, uuid4(), maria, ben, 100)
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("UPDATE ledger_entries SET amount_centavos = 1")
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("DELETE FROM ledger_entries")
