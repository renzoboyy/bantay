"""The wallet on the front page (R10): strangers use it without signing in, so each must reach only their own copy."""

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
def institutions(conn):
    conn.execute(
        "INSERT INTO institutions (name, kind) VALUES ('Alon Wallet', 'ewallet'), ('Bituin Pay', 'ewallet'),"
        " ('Sampaguita Bank', 'bank'), ('Narra Savings', 'bank')"
    )


def start():
    res = client.post("/wallet")
    assert res.status_code == 201
    return res.json()


def contact(wallet, name="Paulo M."):
    return next(c["id"] for c in wallet["contacts"] if c["holder_name"] == name)


def post_send(wallet, amount, to=None, key=None):
    return client.post(
        f"/wallet/{wallet['visit_id']}/transfers",
        json={
            "idempotency_key": str(key or uuid4()),
            "from_account_id": wallet["account"]["id"],
            "to_account_id": to or contact(wallet),
            "amount_centavos": amount,
        },
    )


def send(wallet, amount, to=None, key=None):
    res = post_send(wallet, amount, to, key)
    assert res.status_code == 200, res.text
    return res.json()


def read(wallet):
    return client.get(f"/wallet/{wallet['visit_id']}", params={"account_id": wallet["account"]["id"]}).json()


def attack(wallet, kind):
    res = client.post(f"/wallet/{wallet['visit_id']}/attacks/{kind}")
    assert res.status_code == 201
    return res.json()


def decide(wallet, case_id, action, **more):
    return client.post(f"/wallet/{wallet['visit_id']}/cases/{case_id}", json={"action": action, **more})


def fired(run):
    return [f["rule"] for f in run["case"]["flags"]] if run["case"] else []


def steps(run):
    return [s["step"] for s in run["trace"]]


def test_an_ordinary_transfer_goes_through_and_shows_every_step():
    wallet = start()
    assert wallet["account"]["balance_centavos"] == 5_000_000
    assert len(wallet["contacts"]) == 6
    run = send(wallet, 50_000)
    assert (run["transfer"]["status"], run["case"], run["refused"]) == ("completed", None, None)
    assert steps(run) == ["limit", "lock", "key", "balance", "rules", "post"]
    assert run["trace"][3] == {"step": "balance", "balance": 5_000_000, "amount": 50_000}
    assert run["trace"][4]["fired"] == []
    assert run["ms"] > 0
    assert read(wallet)["account"]["balance_centavos"] == 4_950_000


def test_the_steps_stop_where_the_ledger_stopped():
    wallet = start()
    over = send(wallet, 5_000_001)
    assert (steps(over), over["transfer"]) == (["limit"], None)
    send(wallet, 4_000_000)
    broke = send(wallet, 2_000_000)
    assert steps(broke) == ["limit", "lock", "key", "balance"]
    assert broke["refused"]


def test_the_scam_is_held_and_rejecting_returns_the_money():
    wallet = start()
    run = send(wallet, 4_800_000, contact(wallet, "Rolly C."))
    assert fired(run) == run["trace"][4]["fired"] == ["near_limit"]
    assert run["case"]["score"] is not None
    assert read(wallet)["account"]["balance_centavos"] == 200_000
    done = decide(wallet, run["case"]["id"], "reject").json()
    assert (done["status"], done["events"][-1]["analyst"]) == ("rejected", "Wallet visitor")
    assert sum(e["amount_centavos"] for e in done["entries"]) == 0
    assert read(wallet)["account"]["balance_centavos"] == 5_000_000
    # Pressing again after a lost reply shows what was decided. It does not decide again.
    again = decide(wallet, run["case"]["id"], "release").json()
    assert (again["status"], len(again["events"])) == ("rejected", 2)


def test_releasing_really_delivers_the_money(conn):
    wallet = start()
    run = send(wallet, 4_800_000, contact(wallet, "Rolly C."))
    assert decide(wallet, run["case"]["id"], "release").json()["status"] == "released"
    assert conn.execute("SELECT balance_centavos FROM accounts WHERE holder_name = 'Rolly C.'").fetchone()[0] == 4_800_000


def test_a_retry_after_a_lost_reply_is_charged_once():
    wallet, key = start(), uuid4()
    first, second = send(wallet, 50_000, key=key), send(wallet, 50_000, key=key)
    assert first["transfer"]["id"] == second["transfer"]["id"]
    assert steps(second) == ["limit", "lock", "key"]
    assert second["trace"][2]["seen_before"] is True
    assert read(wallet)["account"]["balance_centavos"] == 4_950_000
    assert post_send(wallet, 60_000, key=key).status_code == 409


def test_splitting_is_caught_by_the_total():
    pieces = attack(start(), "split")
    assert [fired(send(pieces, 3_000_000)) for _ in range(4)] == [[], [], [], ["rolling_sum"]]


def test_passing_money_straight_on_is_held_every_time():
    wallet = start()
    # More tries than the velocity rule allows one sender, to show that earlier tries do not leak into this one.
    for _ in range(7):
        mule = attack(wallet, "mule")
        assert mule["account"]["balance_centavos"] == 2_000_000
        assert fired(send(mule, 2_000_000)) == ["rapid_in_out"]


def test_twenty_at_once_never_overspends():
    wallet = attack(start(), "burst")
    runs = client.post(f"/wallet/{wallet['visit_id']}/burst/{wallet['account']['id']}").json()
    assert sum(r["transfer"] is not None for r in runs) == 10
    assert sum(r["refused"] is not None for r in runs) == 10
    assert sum(r["case"] is not None for r in runs) == 5  # the velocity rule holds from the sixth on
    assert read(wallet)["account"]["balance_centavos"] == 0


def test_visitors_at_the_same_time_never_meet(conn):
    def visit(i):
        wallet = start()
        case = send(wallet, 4_800_000, contact(wallet, "Rolly C."))["case"]
        decide(wallet, case["id"], "reject" if i % 2 else "release")
        return i, case["id"], read(wallet)["account"]["balance_centavos"]

    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(visit, range(12)))
    assert len({case_id for _, case_id, _ in results}) == 12
    assert all(left == (5_000_000 if i % 2 else 200_000) for i, _, left in results)
    assert conn.execute("SELECT balance_centavos FROM accounts WHERE kind = 'suspense'").fetchone()[0] == 0
    assert conn.execute("SELECT sum(amount_centavos) FROM ledger_entries").fetchone()[0] == 0


def test_a_visitor_cannot_reach_anyone_elses_money_or_cases(conn, held_case):
    mine, other = start(), start()
    theirs = send(other, 4_800_000)["case"]["id"]
    # from someone else's wallet, out of a contact, to someone else's contact, and to Bantay's own accounts
    suspense = conn.execute("SELECT id FROM accounts WHERE kind = 'suspense'").fetchone()[0]
    for sender, to in [(other, contact(other)), (mine, contact(other)), (mine, suspense), (mine, mine["account"]["id"])]:
        assert post_send({**mine, "account": sender["account"]}, 100, to).status_code == 404
    assert post_send({**mine, "account": {"id": contact(mine)}}, 100, contact(mine, "Kaye D.")).status_code == 404
    assert decide(mine, theirs, "release").status_code == 404
    assert decide(mine, held_case, "release").status_code == 404
    assert client.get(f"/wallet/{mine['visit_id']}", params={"account_id": other["account"]["id"]}).status_code == 404
    assert client.post(f"/wallet/{mine['visit_id']}/burst/{other['account']['id']}").status_code == 404


def test_an_unknown_visit_reaches_nothing():
    wallet = {**start(), "visit_id": str(uuid4())}
    assert client.get(f"/wallet/{wallet['visit_id']}").status_code == 404
    assert post_send(wallet, 100).status_code == 404
    assert client.post(f"/wallet/{wallet['visit_id']}/attacks/mule").status_code == 404
    assert client.get("/wallet/1").status_code == 422


def test_a_visitor_can_only_release_or_reject_and_never_write_text(conn):
    wallet = start()
    case_id = send(wallet, 4_800_000)["case"]["id"]
    assert decide(wallet, case_id, "escalate").status_code == 422
    decide(wallet, case_id, "reject", note="rude words")
    assert conn.execute("SELECT note FROM case_events ORDER BY id DESC LIMIT 1").fetchone()[0] == demo.NOTES["reject"]


@pytest.mark.parametrize("cap", ["MAX_PER_MINUTE", "MAX_PER_DAY"])
def test_new_visits_are_capped(conn, monkeypatch, cap):
    monkeypatch.setattr(demo, cap, 2)
    start()
    start()
    assert client.post("/wallet").status_code == 429
    assert conn.execute("SELECT count(*) FROM demo_visits").fetchone()[0] == 2


def test_transfers_and_attacks_are_capped_per_visit(monkeypatch):
    monkeypatch.setattr(demo, "MAX_TRANSFERS", 2)
    monkeypatch.setattr(demo, "MAX_ATTACKS", 1)
    wallet = start()
    burst = attack(wallet, "burst")
    assert client.post(f"/wallet/{wallet['visit_id']}/attacks/split").status_code == 429
    assert client.post(f"/wallet/{wallet['visit_id']}/burst/{burst['account']['id']}").status_code == 429
    send(wallet, 100)
    send(wallet, 100)
    assert post_send(wallet, 100).status_code == 429


def test_wallet_accounts_stay_out_of_the_analysts_account_list(conn, analysts, accounts):
    from tests.conftest import ANDREA_TOKEN, bearer

    start()
    listed = client.get("/accounts", headers=bearer(ANDREA_TOKEN)).json()
    assert [a["holder_name"] for a in listed] == ["Maria", "Ben"]


def test_published_tokens_do_not_work_on_a_hosted_database(monkeypatch):
    published = [token for _, _, token in seed.ANALYSTS]
    monkeypatch.setenv("DATABASE_URL", "postgresql://hosted/bantay")
    monkeypatch.delenv("BANTAY_ANALYST_TOKENS", raising=False)
    assert not set(seed.analyst_tokens()) & set(published)
    monkeypatch.setenv("BANTAY_ANALYST_TOKENS", "a, b,c")
    assert seed.analyst_tokens() == ["a", "b", "c"]
    monkeypatch.setenv("BANTAY_ANALYST_TOKENS", "a,,c")
    with pytest.raises(ValueError):
        seed.analyst_tokens()
    monkeypatch.delenv("BANTAY_ANALYST_TOKENS")
    monkeypatch.delenv("DATABASE_URL")
    assert seed.analyst_tokens() == published


def test_nobody_can_sign_in_as_the_wallet_visitor(conn):
    stored = conn.execute("SELECT token_hash FROM analysts WHERE name = 'Wallet visitor'").fetchone()[0]
    for guess in ("none", ""):
        assert hashlib.sha256(guess.encode()).hexdigest() != stored
        assert client.get("/me", headers={"Authorization": f"Bearer {guess}"}).status_code == 401
