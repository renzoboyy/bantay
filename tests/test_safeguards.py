"""One test per safeguard. Each fails if its safeguard is removed from app/ledger.py or db/schema.sql."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import ledger
from app.main import app
from tests.conftest import ANDREA_TOKEN, TEST_URL, balance, bearer, fund_to

client = TestClient(app)


def in_threads(n, fn):
    """Run fn(connection, i) on n threads, each with its own connection. Returns results or exceptions."""

    def run(i):
        with psycopg.connect(TEST_URL, autocommit=True) as c:
            try:
                return fn(c, i)
            except Exception as e:
                return e

    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(run, range(n)))


# --- Idempotency (R2) ---


def test_same_key_pays_once_and_returns_original(conn, accounts):
    maria, ben = accounts
    key = uuid4()
    first = ledger.transfer(conn, key, maria, ben, 500000)
    again = ledger.transfer(conn, key, maria, ben, 500000)
    assert again == first
    assert balance(conn, maria) == 500000
    assert conn.execute("SELECT count(*) FROM ledger_entries WHERE transfer_id = %s", (first["id"],)).fetchone()[0] == 2


def test_same_key_at_the_same_time_pays_once(conn, accounts):
    maria, ben = accounts
    key = uuid4()
    results = in_threads(8, lambda c, i: ledger.transfer(c, key, maria, ben, 100000))
    assert len({r["id"] for r in results}) == 1
    assert balance(conn, maria) == 900000


def test_same_key_with_different_details_is_refused(conn, accounts, analysts):
    maria, ben = accounts
    key = uuid4()
    ledger.transfer(conn, key, maria, ben, 500000)
    with pytest.raises(ledger.IdempotencyConflict):
        ledger.transfer(conn, key, maria, ben, 100)
    body = {"idempotency_key": str(key), "from_account_id": maria, "to_account_id": ben, "amount_centavos": 100}
    assert client.post("/transfers", json=body, headers=bearer(ANDREA_TOKEN)).status_code == 409


def test_refused_send_stays_refused_on_retry(conn, accounts, analysts):
    maria, ben = accounts
    key = uuid4()
    with pytest.raises(ledger.InsufficientFunds):
        ledger.transfer(conn, key, maria, ben, 2000000)
    # The user tops up. A delayed automatic retry of the failed send must not go through now.
    fund_to(conn, maria, 5000000)
    with pytest.raises(ledger.InsufficientFunds):
        ledger.transfer(conn, key, maria, ben, 2000000)
    body = {"idempotency_key": str(key), "from_account_id": maria, "to_account_id": ben, "amount_centavos": 2000000}
    assert client.post("/transfers", json=body, headers=bearer(ANDREA_TOKEN)).status_code == 422
    assert balance(conn, maria) == 5000000
    # A new send has a new key and goes through.
    assert ledger.transfer(conn, uuid4(), maria, ben, 2000000)["status"] == "completed"


# --- Row locking (R3) ---


def test_concurrent_transfers_cannot_overdraw(conn, accounts):
    maria, ben = accounts  # Maria has ₱10,000; 20 people try to take ₱1,000 each at once
    results = in_threads(20, lambda c, i: ledger.transfer(c, uuid4(), maria, ben, 100000))
    failures = [r for r in results if isinstance(r, Exception)]
    # Exactly ten fit. The rest must be refused by the balance check, not crash into the DB constraint.
    assert len(failures) == 10
    assert all(isinstance(f, ledger.InsufficientFunds) for f in failures)
    assert balance(conn, maria) == 0
    # Some of the ten were held by the velocity rule, so Ben's share may be in suspense. None of it is lost.
    assert conn.execute("SELECT sum(balance_centavos) FROM accounts WHERE kind <> 'funding'").fetchone()[0] == 2000000


def test_opposite_transfers_do_not_deadlock(conn, accounts):
    maria, ben = accounts

    def back_and_forth(c, i):
        a, b = (maria, ben) if i % 2 else (ben, maria)
        for _ in range(25):
            ledger.transfer(c, uuid4(), a, b, 100)

    assert in_threads(8, back_and_forth) == [None] * 8
    assert conn.execute("SELECT sum(balance_centavos) FROM accounts WHERE kind <> 'funding'").fetchone()[0] == 2000000
    assert conn.execute("SELECT sum(amount_centavos) FROM ledger_entries").fetchone()[0] == 0


# --- Zero-sum, enforced by the database (R1) ---


def test_database_refuses_entries_that_do_not_sum_to_zero(conn, accounts):
    maria, ben = accounts
    transfer_id = ledger.transfer(conn, uuid4(), maria, ben, 100)["id"]
    one = "INSERT INTO ledger_entries (transfer_id, account_id, amount_centavos) VALUES (%s, %s, %s)"
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(one, (transfer_id, ben, 500))
    # Judged at commit, so a pair written one row at a time is fine.
    with conn.transaction():
        conn.execute(one, (transfer_id, maria, -500))
        conn.execute(one, (transfer_id, ben, 500))
    assert conn.execute("SELECT count(*) FROM ledger_entries WHERE transfer_id = %s", (transfer_id,)).fetchone()[0] == 4


# --- Amount limit (R4) ---


@pytest.mark.parametrize("amount", [0, -100, 5000001])
def test_amount_outside_limit_is_rejected(conn, accounts, analysts, amount):
    maria, ben = accounts
    with pytest.raises(ledger.InvalidTransfer):
        ledger.transfer(conn, uuid4(), maria, ben, amount)
    body = {"idempotency_key": str(uuid4()), "from_account_id": maria, "to_account_id": ben, "amount_centavos": amount}
    assert client.post("/transfers", json=body, headers=bearer(ANDREA_TOKEN)).status_code == 422


def test_exactly_the_limit_is_accepted(conn, accounts):
    maria, ben = accounts
    fund_to(conn, maria, 5000000)
    # Accepted, not refused. It is held for review because it is near the limit, which is a fraud rule, not R4.
    assert ledger.transfer(conn, uuid4(), maria, ben, 5000000)["status"] == "held"


def test_sending_to_yourself_is_rejected(conn, accounts):
    maria, _ = accounts
    with pytest.raises(ledger.InvalidTransfer):
        ledger.transfer(conn, uuid4(), maria, maria, 100)


# --- Second person on escalated cases (R6) ---


def test_escalating_analyst_cannot_decide_their_own_escalation(conn, accounts, analysts, held_case):
    from app import cases

    _, sofia = analysts
    other = conn.execute("INSERT INTO analysts (name, role, token_hash) VALUES ('Luis', 'senior', 'luis-hash') RETURNING id").fetchone()[0]
    cases.act(conn, held_case, sofia, "escalate", "Needs a second pair of eyes.")
    for action in ("release", "reject"):
        with pytest.raises(cases.NotAllowed):
            cases.act(conn, held_case, sofia, action, "Deciding my own escalation.")
    assert cases.act(conn, held_case, other, "release", "Checked with the sender.")["status"] == "released"


# Read from the API itself, so an endpoint added later is covered without anyone remembering to list it.
# The wallet is for strangers. What limits it instead is tested in test_wallet.py.
PUBLIC = {
    "/health",
    "/wallet",
    "/wallet/{visit_id}",
    "/wallet/{visit_id}/transfers",
    "/wallet/{visit_id}/attacks/{kind}",
    "/wallet/{visit_id}/burst/{account_id}",
    "/wallet/{visit_id}/cases/{case_id}",
}
PROTECTED = [
    (method, path.replace("{case_id}", "1").replace("{transfer_id}", "1").replace("{account_id}", "1"))
    for path, methods in app.openapi()["paths"].items()
    for method in methods
    if path not in PUBLIC
]


@pytest.mark.parametrize("method,path", PROTECTED)
def test_missing_or_wrong_token_gets_401(conn, analysts, held_case, method, path):
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers=bearer("not-a-real-token-0000000")).status_code == 401
    assert client.request(method, path, headers={"Authorization": ANDREA_TOKEN}).status_code == 401  # not the Bearer scheme


def test_acting_on_a_case_needs_a_known_token(conn, analysts, held_case):
    url, body = f"/cases/{held_case}/actions", {"action": "hold", "note": "x"}
    assert client.post(url, json=body).status_code == 401
    assert client.post(url, json=body, headers=bearer("not-a-real-token-0000000")).status_code == 401


def test_an_analysts_token_cannot_act_as_the_senior(conn, accounts, analysts, held_case):
    url = f"/cases/{held_case}/actions"
    as_andrea = bearer(ANDREA_TOKEN)
    assert client.post(url, json={"action": "escalate", "note": "Needs a senior."}, headers=as_andrea).status_code == 200
    # An old X-Analyst-Id header must change nothing: the token decides who acts.
    forged = {**as_andrea, "X-Analyst-Id": str(analysts[1])}
    assert client.post(url, json={"action": "release", "note": "Pretending."}, headers=forged).status_code == 403
    assert client.get(f"/cases/{held_case}", headers=as_andrea).json()["status"] == "escalated"

# --- Rolling sum (R5) ---


def test_splitting_under_the_near_limit_threshold_is_held(conn, accounts):
    maria, ben = accounts
    fund_to(conn, maria, 5 * 4499900)
    statuses = [ledger.transfer(conn, uuid4(), maria, ben, 4499900)["status"] for _ in range(5)]
    # ₱44,999 each never trips near-limit; the third brings the 10-minute total past ₱100,000.
    assert statuses == ["completed", "completed", "held", "held", "held"]
