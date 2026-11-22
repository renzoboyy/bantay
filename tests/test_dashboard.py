from uuid import uuid4

from fastapi.testclient import TestClient

from app import ledger, score
from app.main import app
from tests.conftest import ANDREA_TOKEN, SOFIA_TOKEN, bearer, fund_to

client = TestClient(app)


def people(conn, institution_id, n):
    ids = [
        conn.execute(
            "INSERT INTO accounts (institution_id, holder_name, created_at) VALUES (%s, %s, now() - interval '30 days') RETURNING id",
            (institution_id, f"Person {i}"),
        ).fetchone()[0]
        for i in range(n)
    ]
    for i in ids:
        fund_to(conn, i, 1000000)
    return ids


def get(token=SOFIA_TOKEN):
    return client.get("/dashboard", headers=bearer(token))


def test_needs_a_senior(conn, analysts):
    assert client.get("/dashboard").status_code == 401
    assert get(ANDREA_TOKEN).status_code == 403
    assert get().status_code == 200


def test_fan_in(conn, analysts, institution_id):
    *senders, receiver = people(conn, institution_id, 6)
    for s in senders[:4]:
        ledger.transfer(conn, uuid4(), s, receiver, 100000)
    assert get().json()["fan_in"] == []
    ledger.transfer(conn, uuid4(), senders[4], receiver, 100000)
    [row] = get().json()["fan_in"]
    assert (row["receiver_id"], row["senders"], row["total_centavos"]) == (receiver, 5, 500000)


def chain(conn, institution_id, passed, received=1000000):
    a, b, c = people(conn, institution_id, 3)
    ledger.transfer(conn, uuid4(), a, b, received)
    ledger.transfer(conn, uuid4(), b, c, passed)


def test_mule_chain_at_90_percent(conn, analysts, institution_id):
    chain(conn, institution_id, 900000)
    [row] = get().json()["mule_chains"]
    assert (row["first"], row["middle"], row["last"], row["in_centavos"], row["out_centavos"]) == (
        "Person 0", "Person 1", "Person 2", 1000000, 900000)


def test_no_mule_chain_at_50_percent(conn, analysts, institution_id):
    chain(conn, institution_id, 500000)
    assert get().json()["mule_chains"] == []


def test_sending_more_than_arrived_or_tiny_amounts_is_not_a_chain(conn, analysts, institution_id):
    chain(conn, institution_id, 1500000, received=1000000)  # ₱15,000 out after ₱10,000 in: own money
    chain(conn, institution_id, 90000, received=100000)  # ₱1,000 in: below the floor
    assert get().json()["mule_chains"] == []


def test_held_by_institution_pair(conn, analysts, accounts):
    maria, ben = accounts
    fund_to(conn, maria, 5000000)
    ledger.transfer(conn, uuid4(), maria, ben, 4800000)  # near the limit: held
    [row] = get().json()["held_by_institution_pair"]
    assert (row["sender_institution"], row["receiver_institution"], row["transfers"], row["total_centavos"]) == (
        "Sample Bank", "Sample Bank", 1, 4800000)


def test_watchlist_has_scored_completed_transfers_only(conn, analysts, accounts):
    maria, ben = accounts
    done = ledger.transfer(conn, uuid4(), maria, ben, 100000)
    fund_to(conn, maria, 5000000)
    held = ledger.transfer(conn, uuid4(), maria, ben, 4800000)
    assert held["status"] == "held"
    score.record(conn, done["id"])
    score.record(conn, held["id"])
    assert [w["transfer_id"] for w in get().json()["watchlist"]] == [done["id"]]
