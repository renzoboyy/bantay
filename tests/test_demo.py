"""The public demo (R10): strangers use it without signing in, so each must reach only their own copy."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import demo
from app.main import app
from scripts import seed

client = TestClient(app)


@pytest.fixture(autouse=True)
def wallets(conn):
    conn.execute("INSERT INTO institutions (name, kind) VALUES ('Alon Wallet', 'ewallet'), ('Bituin Pay', 'ewallet')")


def start():
    res = client.post("/demo")
    assert res.status_code == 201
    return res.json()


def send(visit):
    return client.post(f"/demo/{visit['id']}/send").json()


def decide(visit, action):
    return client.post(f"/demo/{visit['id']}/decide", json={"action": action})


def test_the_scam_is_held_and_rejecting_returns_the_money():
    visit = start()
    assert (visit["balance_centavos"], visit["case"]) == (5_000_000, None)
    held = send(visit)
    assert held["balance_centavos"] == 200_000
    assert held["case"]["status"] == "open"
    assert [f["rule"] for f in held["case"]["flags"]] == ["near_limit"]
    assert held["case"]["score"] is not None
    done = decide(visit, "reject").json()
    assert done["balance_centavos"] == 5_000_000
    assert (done["case"]["status"], done["case"]["transfer_status"]) == ("rejected", "rejected")
    assert done["case"]["events"][-1]["analyst"] == "Demo visitor"
    assert sum(e["amount_centavos"] for e in done["case"]["entries"]) == 0
    # Pressing again after a lost reply shows what was decided. It does not decide again.
    again = decide(visit, "release").json()
    assert (again["case"]["status"], again["balance_centavos"]) == ("rejected", 5_000_000)
    assert len(again["case"]["events"]) == 2


def test_releasing_really_delivers_the_money(conn):
    visit = start()
    send(visit)
    assert decide(visit, "release").json()["balance_centavos"] == 200_000
    assert conn.execute("SELECT balance_centavos FROM accounts WHERE holder_name = 'Rolly C.'").fetchone()[0] == 4_800_000


def test_sending_twice_sends_once(conn):
    visit = start()
    with ThreadPoolExecutor(5) as pool:
        balances = {r["balance_centavos"] for r in pool.map(lambda _: send(visit), range(5))}
    assert balances == {200_000}
    assert conn.execute("SELECT count(*) FROM cases").fetchone()[0] == 1


def test_visitors_at_the_same_time_never_meet(conn):
    def visit(i):
        v = start()
        held = send(v)
        done = decide(v, "reject" if i % 2 else "release").json()
        return i, held["case"]["id"], done

    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(visit, range(12)))
    assert len({case_id for _, case_id, _ in results}) == 12
    for i, case_id, done in results:
        assert done["case"]["id"] == case_id
        assert done["balance_centavos"] == (5_000_000 if i % 2 else 200_000)
    assert conn.execute("SELECT balance_centavos FROM accounts WHERE kind = 'suspense'").fetchone()[0] == 0
    assert conn.execute("SELECT sum(amount_centavos) FROM ledger_entries").fetchone()[0] == 0


def test_an_unknown_visit_reaches_nothing():
    start()
    assert client.post(f"/demo/{uuid4()}/send").status_code == 404
    assert client.post("/demo/1/send").status_code == 422
    assert decide({"id": uuid4()}, "reject").status_code == 404


def test_a_visitor_can_only_release_or_reject_a_sent_transfer_and_never_write_text(conn):
    visit = start()
    assert decide(visit, "reject").status_code == 404
    send(visit)
    assert decide(visit, "escalate").status_code == 422
    client.post(f"/demo/{visit['id']}/decide", json={"action": "reject", "note": "rude words"})
    assert conn.execute("SELECT note FROM case_events ORDER BY id DESC LIMIT 1").fetchone()[0] == demo.NOTES["reject"]


@pytest.mark.parametrize("cap", ["MAX_PER_MINUTE", "MAX_PER_DAY"])
def test_new_visits_are_capped(conn, monkeypatch, cap):
    monkeypatch.setattr(demo, cap, 2)
    start()
    start()
    assert client.post("/demo").status_code == 429
    assert conn.execute("SELECT count(*) FROM demo_visits").fetchone()[0] == 2


def test_published_tokens_do_not_work_on_a_hosted_database(monkeypatch):
    published = [token for _, _, token in seed.ANALYSTS]
    monkeypatch.setenv("DATABASE_URL", "postgresql://hosted/bantay")
    monkeypatch.delenv("BANTAY_ANALYST_TOKENS", raising=False)
    assert not set(seed.analyst_tokens()) & set(published)
    monkeypatch.setenv("BANTAY_ANALYST_TOKENS", "a, b,c")
    assert seed.analyst_tokens() == ["a", "b", "c"]
    monkeypatch.setenv("BANTAY_ANALYST_TOKENS", "a,,c")
    with pytest.raises(SystemExit):
        seed.analyst_tokens()
    monkeypatch.delenv("BANTAY_ANALYST_TOKENS")
    monkeypatch.delenv("DATABASE_URL")
    assert seed.analyst_tokens() == published


def test_nobody_can_sign_in_as_the_demo_visitor(conn):
    stored = conn.execute("SELECT token_hash FROM analysts WHERE name = 'Demo visitor'").fetchone()[0]
    for guess in ("none", ""):
        assert hashlib.sha256(guess.encode()).hexdigest() != stored
        assert client.get("/me", headers={"Authorization": f"Bearer {guess}"}).status_code == 401
