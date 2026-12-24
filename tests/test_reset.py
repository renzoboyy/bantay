"""The daily reset of the public copy: it erases everything, so only the schedule may start it, and visitors must not notice."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import demo, ledger
from app.main import app
from scripts import seed
from tests.conftest import bearer

client = TestClient(app)
SECRET = "test-cron-secret-000000"


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", SECRET)
    monkeypatch.setenv("BANTAY_ANALYST_TOKENS", "a,b,c")


def reset():
    return client.get("/reset", headers=bearer(SECRET))


def count(conn, table):
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_a_reset_closes_old_wallets_and_new_ones_work(conn):
    seed.main()
    old = client.post("/wallet").json()
    assert reset().json() == {"status": "reset"}
    here = f"/wallet/{old['visit_id']}"
    body = {"idempotency_key": str(uuid4()), "from_account_id": old["account"]["id"], "to_account_id": old["contacts"][0]["id"], "amount_centavos": 100}
    for answer in [
        client.get(here),
        client.post(f"{here}/transfers", json=body),
        client.post(f"{here}/attacks/mule"),
        client.post(f"{here}/burst/1"),
        client.post(f"{here}/cases/1", json={"action": "release"}),
    ]:
        assert (answer.status_code, answer.json()["detail"]) == (404, demo.CLOSED)
    new = client.post("/wallet").json()
    sent = client.post(
        f"/wallet/{new['visit_id']}/transfers",
        json={
            "idempotency_key": str(uuid4()),
            "from_account_id": new["account"]["id"],
            "to_account_id": new["contacts"][0]["id"],
            "amount_centavos": 4_800_000,
        },
    ).json()
    assert sent["case"]["status"] == "open"
    assert count(conn, "demo_visits") == 1
    assert client.get("/me", headers=bearer("a")).json()["role"] == "analyst"
    # The safeguards came along with the swapped tables.
    with pytest.raises(Exception, match="append-only"):
        conn.execute("DELETE FROM ledger_entries")


@pytest.mark.parametrize("secret, sent", [(SECRET, "wrong"), (SECRET, None), ("", ""), (None, "None")])
def test_only_the_schedule_can_reset(conn, monkeypatch, secret, sent):
    monkeypatch.delenv("CRON_SECRET") if secret is None else monkeypatch.setenv("CRON_SECRET", secret)
    monkeypatch.setattr(seed, "main", lambda: pytest.fail("the data was reset"))
    assert client.get("/reset", headers={} if sent is None else bearer(sent)).status_code == 401


def test_a_reset_that_fails_keeps_the_data(conn, monkeypatch):
    seed.main()
    client.post("/wallet")
    before = count(conn, "transfers")

    def broken(*_):
        raise RuntimeError("stopped halfway")

    with monkeypatch.context() as m:
        m.setattr(ledger, "transfer", broken)
        with pytest.raises(RuntimeError):
            seed.main()
    assert (count(conn, "transfers"), count(conn, "demo_visits")) == (before, 1)
    seed.main()  # what the failed one left behind does not get in the way
    assert count(conn, "demo_visits") == 0


def test_visitors_during_a_reset_never_get_an_error(conn, monkeypatch):
    monkeypatch.setattr(demo, "MAX_PER_MINUTE", 100_000)  # so real writes meet the swap, not the cap
    monkeypatch.setattr(demo, "MAX_PER_DAY", 100_000)
    seed.main()
    with ThreadPoolExecutor(5) as pool:
        running = pool.submit(reset)

        def visit(_):
            answers = []
            while not running.done():
                answers.append(client.post("/wallet").status_code)
            return answers

        answers = [code for codes in pool.map(visit, range(4)) for code in codes]
    assert running.result().status_code == 200
    assert set(answers) == {201}
