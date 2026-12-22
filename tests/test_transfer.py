from psycopg.rows import dict_row
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import ledger
from app.main import app
from tests.conftest import ANDREA_TOKEN, balance, bearer

client = TestClient(app)


def test_transfer_moves_money_with_two_balanced_entries(conn, accounts):
    maria, ben = accounts
    t = ledger.transfer(conn, uuid4(), maria, ben, 500000)

    assert t["status"] == "completed"
    assert balance(conn, maria) == 500000
    assert balance(conn, ben) == 1500000
    entries = conn.execute(
        "SELECT account_id, amount_centavos FROM ledger_entries WHERE transfer_id = %s ORDER BY amount_centavos", (t["id"],)
    ).fetchall()
    assert entries == [(maria, -500000), (ben, 500000)]


def test_stored_balance_equals_sum_of_entries(conn, accounts):
    maria, ben = accounts
    ledger.transfer(conn, uuid4(), maria, ben, 300000)
    ledger.transfer(conn, uuid4(), ben, maria, 120000)
    assert_ledger_balances(conn)
    assert balance(conn, maria) == 820000


def assert_ledger_balances(conn):
    """R1 for the whole system: all entries sum to zero and every stored balance is exactly the sum of its entries."""
    assert conn.execute("SELECT sum(amount_centavos) FROM ledger_entries").fetchone()[0] == 0
    mismatched = conn.execute(
        "SELECT a.id FROM accounts a LEFT JOIN ledger_entries e ON e.account_id = a.id"
        " GROUP BY a.id HAVING a.balance_centavos <> coalesce(sum(e.amount_centavos), 0)"
    ).fetchall()
    assert mismatched == []


def test_funding_comes_through_the_ledger_in_pieces(conn, accounts):
    maria, _ = accounts
    ids = ledger.fund(conn, maria, 12000000)  # ₱120,000: three pieces, none above the ₱50,000 cap
    pieces = conn.execute("SELECT amount_centavos FROM transfers WHERE id = ANY(%s) ORDER BY id", (ids,)).fetchall()
    assert [p[0] for p in pieces] == [5000000, 5000000, 2000000]
    assert balance(conn, maria) == 13000000
    assert_ledger_balances(conn)
    with pytest.raises(ledger.AccountNotFound):
        ledger.fund(conn, ledger.suspense_id(conn.cursor(row_factory=dict_row)), 100)


def test_insufficient_funds_is_saved_as_refused_and_moves_no_money(conn, accounts):
    maria, ben = accounts
    with pytest.raises(ledger.InsufficientFunds):
        ledger.transfer(conn, uuid4(), maria, ben, 1000001)
    assert balance(conn, maria) == 1000000
    refused = conn.execute("SELECT id, status FROM transfers WHERE from_account_id = %s", (maria,)).fetchall()
    assert [r[1] for r in refused] == ["refused"]
    assert conn.execute("SELECT count(*) FROM ledger_entries WHERE transfer_id = %s", (refused[0][0],)).fetchone()[0] == 0
    assert_ledger_balances(conn)


def test_api_transfer(conn, accounts, analysts):
    maria, ben = accounts
    body = {"idempotency_key": str(uuid4()), "from_account_id": maria, "to_account_id": ben, "amount_centavos": 500000}
    r = client.post("/transfers", json=body, headers=bearer(ANDREA_TOKEN))
    assert r.status_code == 201
    assert r.json()["amount_centavos"] == 500000
    assert client.get("/health").json() == {"status": "ok"}
    assert {a["holder_name"]: a["balance_centavos"] for a in client.get("/accounts", headers=bearer(ANDREA_TOKEN)).json()} == {"Maria": 500000, "Ben": 1500000}


def test_api_unknown_account_is_404(conn, accounts, analysts):
    maria, _ = accounts
    body = {"idempotency_key": str(uuid4()), "from_account_id": maria, "to_account_id": 999999, "amount_centavos": 100}
    assert client.post("/transfers", json=body, headers=bearer(ANDREA_TOKEN)).status_code == 404
