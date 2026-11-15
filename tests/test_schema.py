import psycopg
import pytest

INSERT_ACCOUNT = "INSERT INTO accounts (institution_id, holder_name, balance_centavos) VALUES (%s, 'Maria', %s)"


def count_accounts(conn):
    return conn.execute("SELECT count(*) FROM accounts").fetchone()[0]


def test_negative_balance_is_rejected(conn, institution_id):
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(INSERT_ACCOUNT, (institution_id, -10000))
    assert count_accounts(conn) == 0


def test_zero_balance_is_allowed(conn, institution_id):
    conn.execute(INSERT_ACCOUNT, (institution_id, 0))
    assert count_accounts(conn) == 1
