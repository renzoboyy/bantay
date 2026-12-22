from uuid import uuid4

from fastapi.testclient import TestClient

from app import ledger
from app.main import app
from tests.conftest import ANDREA_TOKEN, balance, bearer, fund_to
from tests.test_transfer import assert_ledger_balances

client = TestClient(app)


def rules(transfer):
    return [f["rule"] for f in transfer["flags"]]


def suspense_balance(conn):
    return conn.execute("SELECT balance_centavos FROM accounts WHERE kind = 'suspense'").fetchone()[0]


def test_normal_transfer_is_not_flagged(conn, accounts):
    maria, ben = accounts
    t = ledger.transfer(conn, uuid4(), maria, ben, 500000)
    assert t["status"] == "completed"
    assert t["flags"] == []


def test_held_transfer_parks_money_in_suspense(conn, accounts):
    maria, ben = accounts
    fund_to(conn, maria, 5000000)
    t = ledger.transfer(conn, uuid4(), maria, ben, 4800000)

    assert t["status"] == "held"
    assert rules(t) == ["near_limit"]
    assert "₱48,000.00" in t["flags"][0]["reason"]
    assert balance(conn, maria) == 200000  # the sender cannot spend held money again
    assert balance(conn, ben) == 1000000  # the receiver does not have it yet
    assert suspense_balance(conn) == 4800000
    assert conn.execute("SELECT sum(amount_centavos) FROM ledger_entries").fetchone()[0] == 0


def test_velocity_holds_the_sixth_quick_transfer(conn, accounts):
    maria, ben = accounts
    first_five = [ledger.transfer(conn, uuid4(), maria, ben, 1000) for _ in range(5)]
    assert all(t["status"] == "completed" for t in first_five)
    assert rules(ledger.transfer(conn, uuid4(), maria, ben, 1000)) == ["velocity"]


def test_refused_attempts_count_toward_velocity(conn, accounts):
    maria, ben = accounts
    for _ in range(5):
        try:
            ledger.transfer(conn, uuid4(), maria, ben, 2000000)  # more than Maria has
        except ledger.InsufficientFunds:
            pass
    t = ledger.transfer(conn, uuid4(), maria, ben, 1000)
    assert rules(t) == ["velocity"]
    assert "5 of them refused for lack of funds" in t["flags"][0]["reason"]


def test_refused_sends_do_not_count_toward_the_rolling_sum(conn, accounts):
    maria, ben = accounts
    for _ in range(4):
        try:
            ledger.transfer(conn, uuid4(), maria, ben, 3000000)  # ₱30,000 each, more than Maria has
        except ledger.InsufficientFunds:
            pass
    assert ledger.transfer(conn, uuid4(), maria, ben, 500000)["flags"] == []


def test_old_transfers_do_not_count_toward_velocity(conn, accounts):
    maria, ben = accounts
    for _ in range(5):
        ledger.transfer(conn, uuid4(), maria, ben, 1000)
    conn.execute("UPDATE transfers SET created_at = now() - interval '11 minutes'")
    assert ledger.transfer(conn, uuid4(), maria, ben, 1000)["status"] == "completed"


def test_new_account_sending_a_large_amount_is_held(conn, accounts):
    maria, ben = accounts
    fund_to(conn, maria, 5000000)
    conn.execute("UPDATE accounts SET created_at = now() WHERE id = %s", (maria,))
    assert ledger.transfer(conn, uuid4(), maria, ben, 50000)["status"] == "completed"  # small is fine
    assert rules(ledger.transfer(conn, uuid4(), maria, ben, 1000000)) == ["new_account"]


def test_rapid_in_and_out_is_held(conn, accounts):
    maria, ben = accounts
    ledger.transfer(conn, uuid4(), ben, maria, 600000)  # Maria receives ₱6,000
    assert ledger.transfer(conn, uuid4(), maria, ben, 100000)["status"] == "completed"  # ₱1,000 out is fine
    assert rules(ledger.transfer(conn, uuid4(), maria, ben, 500000)) == ["rapid_in_out"]  # ₱5,000 is over 80%


def test_several_rules_can_fire_together(conn, accounts):
    maria, ben = accounts
    fund_to(conn, maria, 5000000)
    conn.execute("UPDATE accounts SET created_at = now() WHERE id = %s", (maria,))
    assert rules(ledger.transfer(conn, uuid4(), maria, ben, 4600000)) == ["near_limit", "new_account"]


def test_retrying_a_held_transfer_returns_it_without_holding_more(conn, accounts):
    maria, ben = accounts
    fund_to(conn, maria, 5000000)
    key = uuid4()
    first = ledger.transfer(conn, key, maria, ben, 4800000)
    assert ledger.transfer(conn, key, maria, ben, 4800000) == first
    assert suspense_balance(conn) == 4800000


def test_api_shows_status_and_reasons(conn, accounts, analysts):
    maria, ben = accounts
    fund_to(conn, maria, 5000000)
    body = {"idempotency_key": str(uuid4()), "from_account_id": maria, "to_account_id": ben, "amount_centavos": 4800000}
    created = client.post("/transfers", json=body, headers=bearer(ANDREA_TOKEN)).json()
    assert created["status"] == "held"
    fetched = client.get(f"/transfers/{created['id']}", headers=bearer(ANDREA_TOKEN)).json()
    assert fetched["flags"][0]["rule"] == "near_limit"
    assert client.get("/transfers/999999", headers=bearer(ANDREA_TOKEN)).status_code == 404


def test_seed_data_is_consistent(conn):
    from scripts import seed

    seed.main()
    held = conn.execute("SELECT count(*) FROM transfers WHERE status = 'held'").fetchone()[0]
    fired = {r[0] for r in conn.execute("SELECT DISTINCT rule FROM fraud_flags").fetchall()}
    assert held >= 4
    assert fired == {"velocity", "near_limit", "rolling_sum", "new_account", "rapid_in_out"}
    assert conn.execute("SELECT sum(amount_centavos) FROM ledger_entries").fetchone()[0] == 0
    # Every opening balance came through the ledger, so each balance is exactly the sum of its entries.
    assert_ledger_balances(conn)
    assert conn.execute("SELECT balance_centavos FROM accounts WHERE kind = 'funding'").fetchone()[0] <= -seed.OPENING_TOTAL


def test_opening_balance_is_not_money_passed_along(conn, accounts):
    maria, ben = accounts
    fund_to(conn, maria, 5000000)  # ₱40,000 arrives from the funding account just now
    # Without the system-sender exclusion this looks like a mule passing on what it just received.
    assert ledger.transfer(conn, uuid4(), maria, ben, 4000000)["flags"] == []
