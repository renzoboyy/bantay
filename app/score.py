"""The fraud score (R8): a logistic regression over six features, with the top factors behind each score.

Shadow mode: the score is shown and ranked, but it never holds a transfer. Only the rules in fraud.py do that.
Training (scripts/train.py) and serving both call features() below, so the two can never compute a feature
differently. The model itself is a small JSON file of coefficients, so serving needs no ML library.
"""

import json
import math
from functools import cache
from pathlib import Path

from psycopg.types.json import Jsonb

from psycopg.rows import dict_row

MODEL_PATH = Path(__file__).parent / "model.json"
FEATURES = ["amount", "sends_10m", "out_in_ratio", "new_payee", "receiver_senders_1h", "cross_institution"]

# Each feature as of the moment the transfer was made: only rows with a lower id count, so a feature computed
# today for last week's transfer gives the same answer it gave then.
# shortcut: "received" counts transfers that are completed now, and a held transfer becomes completed when it is
# released, so a late release can change an old transfer's out_in_ratio; store features at scoring time if that matters.
FEATURES_SQL = """
SELECT t.amount_centavos,
       (SELECT count(*) FROM transfers p
         WHERE p.from_account_id = t.from_account_id AND p.id < t.id
           AND p.created_at > t.created_at - interval '10 minutes') AS sends_10m,
       (SELECT coalesce(sum(p.amount_centavos), 0)::bigint FROM transfers p JOIN accounts pa ON pa.id = p.from_account_id
         WHERE p.to_account_id = t.from_account_id AND p.id < t.id AND p.status = 'completed' AND pa.kind = 'customer'
           AND p.created_at > t.created_at - interval '10 minutes') AS received_10m,
       NOT EXISTS (SELECT 1 FROM transfers p
                    WHERE p.from_account_id = t.from_account_id AND p.to_account_id = t.to_account_id
                      AND p.id < t.id AND p.status <> 'refused') AS new_payee,
       (SELECT count(DISTINCT p.from_account_id) FROM transfers p JOIN accounts pa ON pa.id = p.from_account_id
         WHERE p.to_account_id = t.to_account_id AND p.id <= t.id AND pa.kind = 'customer'
           AND p.created_at > t.created_at - interval '1 hour') AS receiver_senders_1h,
       s.institution_id <> r.institution_id AS cross_institution
  FROM transfers t
  JOIN accounts s ON s.id = t.from_account_id
  JOIN accounts r ON r.id = t.to_account_id
 WHERE t.id = %s
"""


def features(conn, transfer_id):
    """The six features of one transfer, as numbers, in FEATURES order."""
    f = conn.cursor(row_factory=dict_row).execute(FEATURES_SQL, (transfer_id,)).fetchone()
    received, amount = f["received_10m"], f["amount_centavos"]
    # Pass-through: the share of what just arrived that is going straight out. Sending more than arrived is the
    # sender's own money, not money passed along, so it scores 0 (the dashboard's mule-chain panel agrees).
    ratio = amount / received if 0 < amount <= received else 0.0
    return [
        f["amount_centavos"] / 100_000,  # in thousands of pesos, a scale a person can read off a coefficient
        float(f["sends_10m"]),
        ratio,
        float(f["new_payee"]),
        float(f["receiver_senders_1h"]),
        float(f["cross_institution"]),
    ]


def describe(name, value):
    """A factor in the words an analyst would use."""
    return {
        "amount": f"Amount of ₱{value * 1000:,.0f}",
        "sends_10m": f"{value:.0f} other sends by the sender in the last 10 minutes",
        "out_in_ratio": f"Passing on {value:.0%} of what arrived in the last 10 minutes",
        "new_payee": "First payment from this sender to this receiver",
        "receiver_senders_1h": f"Receiver has had {value:.0f} different senders in the last hour",
        "cross_institution": "Sender and receiver are at different institutions",
    }[name]


def load_model(path=MODEL_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


@cache
def _served_model():
    return load_model()


def record(conn, transfer_id):
    """Score a transfer with the served model and save it. Scoring the same transfer twice saves it once."""
    model = _served_model()
    value, factors = predict(model, features(conn, transfer_id))
    with conn.transaction():
        conn.execute(
            "INSERT INTO scores (transfer_id, model_version, score, factors) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT (transfer_id, model_version) DO NOTHING",
            (transfer_id, model["version"], value, Jsonb(factors)),
        )


def predict(model, x):
    """Return (score between 0 and 1, the top three factors that pushed it up)."""
    z = [(v - m) / s for v, m, s in zip(x, model["mean"], model["scale"])]
    pushes = [c * v for c, v in zip(model["coef"], z)]
    score = 1 / (1 + math.exp(-(model["intercept"] + sum(pushes))))
    # A factor's push is its coefficient times how unusual the value is. Only factors that raised the score explain it.
    top = sorted((i for i, p in enumerate(pushes) if p > 0), key=lambda i: -pushes[i])[:3]
    return score, [{"feature": FEATURES[i], "text": describe(FEATURES[i], x[i]), "push": round(pushes[i], 3)} for i in top]
