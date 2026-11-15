from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import ledger
from app.main import app
from tests.conftest import balance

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
    # Opening balances were set without entries, so compare the movement, not the absolute balance.
    moved = dict(conn.execute("SELECT account_id, sum(amount_centavos) FROM ledger_entries GROUP BY account_id").fetchall())
    assert balance(conn, maria) == 1000000 + moved[maria]
    assert balance(conn, ben) == 1000000 + moved[ben]
    assert conn.execute("SELECT sum(amount_centavos) FROM ledger_entries").fetchone()[0] == 0


def test_insufficient_funds_saves_nothing(conn, accounts):
    maria, ben = accounts
    with pytest.raises(ledger.InsufficientFunds):
        ledger.transfer(conn, uuid4(), maria, ben, 1000001)
    assert balance(conn, maria) == 1000000
    assert conn.execute("SELECT count(*) FROM transfers").fetchone()[0] == 0


def test_api_transfer(conn, accounts):
    maria, ben = accounts
    body = {"idempotency_key": str(uuid4()), "from_account_id": maria, "to_account_id": ben, "amount_centavos": 500000}
    r = client.post("/transfers", json=body)
    assert r.status_code == 201
    assert r.json()["amount_centavos"] == 500000
    assert client.get("/health").json() == {"status": "ok"}
    assert {a["holder_name"]: a["balance_centavos"] for a in client.get("/accounts").json()} == {"Maria": 500000, "Ben": 1500000}


def test_api_unknown_account_is_404(conn, accounts):
    maria, _ = accounts
    body = {"idempotency_key": str(uuid4()), "from_account_id": maria, "to_account_id": 999999, "amount_centavos": 100}
    assert client.post("/transfers", json=body).status_code == 404
