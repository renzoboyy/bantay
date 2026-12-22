from uuid import uuid4

from app import ledger, score
from tests.conftest import ANDREA_TOKEN, bearer, fund_to


def other_account(conn, institution_id, name):
    account_id = conn.execute(
        "INSERT INTO accounts (institution_id, holder_name, created_at) VALUES (%s, %s, now() - interval '30 days') RETURNING id",
        (institution_id, name),
    ).fetchone()[0]
    fund_to(conn, account_id, 1000000)
    return account_id


def named(x):
    return dict(zip(score.FEATURES, x))


def test_features_of_a_transfer(conn, accounts, institution_id):
    maria, ben = accounts
    carlo = other_account(conn, institution_id, "Carlo")
    ledger.transfer(conn, uuid4(), carlo, maria, 400000)  # ₱4,000 arrives at Maria
    first = ledger.transfer(conn, uuid4(), maria, ben, 300000)
    second = ledger.transfer(conn, uuid4(), maria, ben, 100000)

    f = named(score.features(conn, first["id"]))
    assert f == {"amount": 3.0, "sends_10m": 0.0, "out_in_ratio": 0.75, "new_payee": 1.0,
                 "receiver_senders_1h": 1.0, "cross_institution": 0.0}
    s = named(score.features(conn, second["id"]))
    assert s["new_payee"] == 0.0 and s["sends_10m"] == 1.0
    # Opening balances came from the funding account, and that is not a customer sender.
    assert named(score.features(conn, first["id"]))["receiver_senders_1h"] == 1.0


def test_sending_more_than_arrived_is_not_a_pass_through(conn, accounts, institution_id):
    maria, ben = accounts
    ledger.transfer(conn, uuid4(), other_account(conn, institution_id, "Carlo"), maria, 100000)  # ₱1,000 arrives
    t = ledger.transfer(conn, uuid4(), maria, ben, 500000)  # ₱5,000 leaves: mostly Maria's own money
    assert named(score.features(conn, t["id"]))["out_in_ratio"] == 0.0


def test_features_are_as_of_the_moment_of_the_transfer(conn, accounts, institution_id):
    """Training reads old transfers later; it must see exactly what serving saw at the time."""
    maria, ben = accounts
    t = ledger.transfer(conn, uuid4(), maria, ben, 100000)
    at_the_time = score.features(conn, t["id"])
    for name in ("Ana", "Rico", "Tess"):
        ledger.transfer(conn, uuid4(), other_account(conn, institution_id, name), ben, 1000)
        ledger.transfer(conn, uuid4(), maria, ben, 1000)
    assert score.features(conn, t["id"]) == at_the_time


TOY = {"mean": [0] * 6, "scale": [1] * 6, "coef": [0.1, 1.0, 0.0, 2.0, -1.0, 0.5], "intercept": -3.0}


def test_predict_explains_with_the_factors_that_raised_the_score():
    value, factors = score.predict(TOY, [8.0, 1.5, 0.0, 1.0, 3.0, 1.0])
    assert 0 < value < 1
    assert [f["feature"] for f in factors] == ["new_payee", "sends_10m", "amount"]
    assert factors[0]["text"] == "First payment from this sender to this receiver"
    # receiver_senders_1h pushed the score down here, so it is never offered as a reason.
    assert all(f["push"] > 0 for f in factors)


def test_committed_model_matches_the_feature_list():
    model = score.load_model()
    assert model["features"] == score.FEATURES
    assert len(model["coef"]) == len(model["mean"]) == len(model["scale"]) == len(score.FEATURES)
    assert model["version"].startswith("v")


def send_over_api(maria, ben, amount):
    from fastapi.testclient import TestClient

    from app.main import app

    body = {"idempotency_key": str(uuid4()), "from_account_id": maria, "to_account_id": ben, "amount_centavos": amount}
    return TestClient(app).post("/transfers", json=body, headers=bearer(ANDREA_TOKEN))


def test_a_transfer_is_scored_after_it_commits(conn, accounts, analysts):
    maria, ben = accounts
    r = send_over_api(maria, ben, 300000)
    assert r.status_code == 201
    row = conn.execute("SELECT score, factors, model_version FROM scores WHERE transfer_id = %s", (r.json()["id"],)).fetchone()
    assert 0 <= row[0] <= 1
    assert row[2] == score.load_model()["version"]
    assert "First payment from this sender to this receiver" in [f["text"] for f in row[1]]
    score.record(conn, r.json()["id"])  # scoring again saves nothing new
    assert conn.execute("SELECT count(*) FROM scores").fetchone()[0] == 1


def test_a_scoring_failure_never_fails_the_transfer(conn, accounts, analysts, monkeypatch):
    maria, ben = accounts

    def broken(*_):
        raise RuntimeError("model file is corrupt")

    monkeypatch.setattr(score, "record", broken)
    r = send_over_api(maria, ben, 300000)
    assert r.status_code == 201
    assert r.json()["status"] == "completed"
    assert conn.execute("SELECT count(*) FROM scores").fetchone()[0] == 0


def test_scores_are_append_only(conn, accounts):
    import psycopg
    import pytest

    maria, ben = accounts
    score.record(conn, ledger.transfer(conn, uuid4(), maria, ben, 1000)["id"])
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("UPDATE scores SET score = 0")
