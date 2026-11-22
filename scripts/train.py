"""Train the fraud score on the labeled data from scripts/generate.py and write app/model.json.

Run from the repo root, after `python -m scripts.generate`:
    pip install -r requirements-dev.txt
    python -m scripts.train

Features come from app.score.features(), the same function the API uses, so training and serving agree.
Fits on the 'train' split and reports on the 'test' split, whose fraud shapes training never saw.
"""

import argparse
import json
from datetime import date

import psycopg
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from app import score

TRAIN_URL = "postgresql://bantay:bantay_dev@localhost:5432/bantay_train"
QUEUE = 20  # what an analyst can review in a day: the cut the precision figure is measured at
GENERATION = 2  # bump when the features or the training data change, so stored scores say which model made them


def load(conn, split):
    rows = conn.execute(
        "SELECT l.transfer_id, l.is_fraud, EXISTS (SELECT 1 FROM fraud_flags f WHERE f.transfer_id = l.transfer_id)"
        " FROM scenario_labels l WHERE l.split = %s ORDER BY l.transfer_id",
        (split,),
    ).fetchall()
    return [score.features(conn, r[0]) for r in rows], [int(r[1]) for r in rows], [r[2] for r in rows]


def evaluate(model, x, y, ruled):
    """Precision in the top QUEUE, recall at 0.5, and frauds the model ranks high that no rule fired on."""
    scored = sorted(((score.predict(model, v)[0], label, r) for v, label, r in zip(x, y, ruled)), key=lambda s: -s[0])
    frauds = sum(y)
    flagged = [s for s in scored if s[0] >= 0.5]
    rules_hit = [label for label, r in zip(y, ruled) if r]
    return {
        "test_rows": len(y),
        "test_frauds": frauds,
        "precision_top_queue": round(sum(s[1] for s in scored[:QUEUE]) / QUEUE, 3),
        "recall_at_0_5": round(sum(s[1] for s in flagged) / frauds, 3),
        "model_only_catches": sum(1 for s in flagged if s[1] and not s[2]),
        "rules_precision": round(sum(rules_hit) / len(rules_hit), 3) if rules_hit else None,
        "rules_recall": round(sum(rules_hit) / frauds, 3),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=TRAIN_URL)
    args = parser.parse_args()
    with psycopg.connect(args.url) as conn:
        x, y, _ = load(conn, "train")
        tx, ty, truled = load(conn, "test")

    scaler = StandardScaler().fit(x)
    # balanced: fraud is a few percent of rows, and without weighting "never fraud" is the cheapest answer.
    lr = LogisticRegression(class_weight="balanced", max_iter=1000).fit(scaler.transform(x), y)
    model = {
        "version": f"v{GENERATION}-{date.today().isoformat()}",
        "features": score.FEATURES,
        "mean": [round(v, 6) for v in scaler.mean_],
        "scale": [round(v, 6) for v in scaler.scale_],
        "coef": [round(v, 6) for v in lr.coef_[0]],
        "intercept": round(float(lr.intercept_[0]), 6),
        "trained_rows": len(y),
    }
    model["metrics"] = evaluate(model, tx, ty, truled)
    score.MODEL_PATH.write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(model, indent=2))


if __name__ == "__main__":
    main()
