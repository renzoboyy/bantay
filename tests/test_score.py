from uuid import uuid4

from app import ledger, score
from tests.conftest import fund_to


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
