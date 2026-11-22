"""Generate labeled synthetic training data for a fraud model, through the real ledger.

Run from the repo root:  python -m scripts.generate [--url postgresql://.../bantay_train]
Drops and recreates the target database, so it never touches the dev database.
Everything here is invented: institution and holder names do not refer to real banks or people.

Two phases (see docs/ARCHITECTURE.md, "Training data"):
1. History: ordinary traffic between established pairs, backdated. Not labeled.
2. Recent: labeled scenarios run in real time, each instance on its own fresh accounts, so the
   fraud rules' 10-minute windows of different instances never see each other.
"""

import argparse
import random
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from app import ledger
from scripts.seed import HOLDERS, INSTITUTIONS, SCHEMA

ADMIN_URL = "postgresql://bantay:bantay_dev@localhost:5432/bantay"
TRAIN_URL = "postgresql://bantay:bantay_dev@localhost:5432/bantay_train"
LABELS = (
    "CREATE TABLE scenario_labels (transfer_id BIGINT PRIMARY KEY REFERENCES transfers(id),"
    " scenario TEXT NOT NULL, is_fraud BOOLEAN NOT NULL, split TEXT NOT NULL CHECK (split IN ('train', 'test')))"
)
FIRST_NAMES = sorted({h.split()[0] for h in HOLDERS})
PESO = 100

# Instances per split at scale 1.0, tuned to about 1,500 labeled rows, 5-8% of them fraud.
# shortcut: fixed counts, not derived from a target fraud rate; re-tune if a scenario's size changes.
NORMAL_PER_SPLIT = 190
FRAUD_PER_SPLIT = {"takeover_drain": (3, 2), "structuring": (3, 2), "mule_chain": (3, 2), "fan_in": (1, 1), "new_account_cashout": (3, 2)}
HISTORY_ACCOUNTS = 300
HISTORY_TRANSFERS = 1500


def generate(conn, scale=1.0, seed=7):
    """Fill the database behind `conn` (autocommit, schema already loaded) with history and labeled scenarios."""
    rng = random.Random(seed)
    conn.execute("SET synchronous_commit = off")  # many tiny commits; durability is irrelevant for throwaway data
    conn.execute(LABELS)
    institutions = [
        conn.execute("INSERT INTO institutions (name, kind) VALUES (%s, %s) RETURNING id", row).fetchone()[0]
        for row in INSTITUTIONS
    ]

    def backdate(ids, mins):
        conn.execute("UPDATE transfers SET created_at = now() - make_interval(mins => %s) WHERE id = ANY(%s)", (mins, ids))

    def account(age_days, institution=None, funds=0):
        """A customer account opened `age_days` ago; its opening balance is dated to match, as in the seed."""
        name = f"{rng.choice(FIRST_NAMES)} {chr(rng.randint(65, 90))}."
        account_id = conn.execute(
            "INSERT INTO accounts (institution_id, holder_name, created_at)"
            " VALUES (%s, %s, now() - make_interval(days => %s)) RETURNING id",
            (institution or rng.choice(institutions), name, age_days),
        ).fetchone()[0]
        if funds:
            ids = ledger.fund(conn, account_id, funds * PESO)
            conn.execute("UPDATE transfers SET created_at = (SELECT created_at FROM accounts WHERE id = %s) WHERE id = ANY(%s)", (account_id, ids))
        return account_id

    def old_account(funds=0, institution=None):
        return account(rng.randint(30, 900), institution, funds)

    def send(sender, receiver, pesos):
        """One real transfer. None if refused; callers never label a refusal."""
        try:
            return ledger.transfer(conn, uuid4(), sender, receiver, pesos * PESO)
        except ledger.InsufficientFunds:
            return None

    # Phase 1: history. Each person has 2-5 regular payees, so "first time paying this receiver" means something.
    people = [old_account(100_000) for _ in range(max(10, round(HISTORY_ACCOUNTS * scale)))]
    payees = {p: rng.sample([q for q in people if q != p], rng.randint(2, 5)) for p in people}
    for _ in range(round(HISTORY_TRANSFERS * scale)):
        sender = rng.choice(people)
        t = send(sender, rng.choice(payees[sender]), rng.randint(1, 30) * 100)
        # Backdated straight away so history never looks like a burst to the fraud rules.
        backdate([t["id"]], rng.randint(120, 43_200))

    # Phase 2: recent, in real time. Every labeled transfer goes through label().
    def person(n_payees, extra_pesos, institution=None):
        """A fresh established sender with regular payees (a short backdated history with each) and enough money.

        Returns (sender, payees); the first payee is the long-known one.
        """
        history = [(i, rng.randint(1, 3)) for i in range(n_payees)]
        spend = sum(n * 3000 for _, n in history)  # worst case of the amounts drawn below
        sender = old_account(spend + extra_pesos + 1000, institution)
        mine = [old_account() for _ in range(n_payees)]
        for i, n in history:
            for _ in range(n):
                t = send(sender, mine[i], rng.randint(2, 30) * 100)
                backdate([t["id"]], rng.randint(20_000, 43_000) if i == 0 else rng.randint(120, 43_000))
        return sender, mine

    def run(scenario, split, build):
        def label(t, fraud):
            if t is not None:
                conn.execute("INSERT INTO scenario_labels VALUES (%s, %s, %s, %s)", (t["id"], scenario, fraud, split))
            return t

        build(label)

    def normal(split):
        def build(label):
            # Real customers often pay someone new (a shop, a friend's friend), so new payees are common here too.
            n_regular, n_new = rng.randint(1, 4), rng.randint(0, 3)
            rent = rng.random() < 0.12
            sender, mine = person(rng.randint(2, 5), (n_regular + n_new) * 5000 + (45_000 if rent else 0))
            for _ in range(n_regular):
                label(send(sender, rng.choice(mine), rng.randint(1, 50) * 100), False)
            for _ in range(n_new):
                label(send(sender, old_account(), rng.randint(1, 50) * 100), False)
            if rent:  # a realistic false positive: the near-limit rule holds it
                label(send(sender, mine[0], 45_000), False)

        run("normal", split, build)

    def takeover_drain(split):
        n, lo, hi = (rng.randint(6, 8), 2000, 8000) if split == "train" else (rng.randint(9, 12), 500, 2000)

        def build(label):
            sender, _ = person(rng.randint(2, 5), n * hi)
            for _ in range(n):
                label(send(sender, old_account(), rng.randint(lo, hi)), True)

        run("takeover_drain", split, build)

    def structuring(split):
        n, size = (3, 40_000) if split == "train" else (4, 30_000)

        def build(label):
            sender, mine = person(rng.randint(2, 5), n * size)
            # Train: one new receiver per piece. Test: all pieces to a payee the sender has paid before, so the
            # test asks whether the model catches splitting without leaning on "first payment to this receiver".
            for _ in range(n):
                label(send(sender, mine[0] if split == "test" else old_account(), size), True)

        run("structuring", split, build)

    def mule_chain(split):
        n = 3 if split == "train" else 5  # payments, the first from the victim

        def build(label):
            amounts = [rng.randint(8000, 20_000)]
            for _ in range(n - 1):
                amounts.append(int(amounts[-1] * rng.uniform(0.85, 0.95)))
            victim, _ = person(rng.randint(2, 5), amounts[0])
            # shortcut: each mule is pre-funded with what it will pass on, so a held hop (money parked in
            # suspense) cannot starve the rest of the chain; upgrade if the model needs mules with no float.
            mules = [account(rng.randint(2, 60), funds=(amounts[i + 1] if i + 1 < n else 0) + 1000) for i in range(n)]
            hops = [victim] + mules
            # Half the mule networks are established: each mule has paid the next one before, so their hops are
            # not first payments and the model has to rely on the pass-through and timing instead.
            if rng.random() < 0.5:
                for a, b in zip(mules, mules[1:]):
                    backdate([send(a, b, rng.randint(2, 9) * 100)["id"]], rng.randint(1_500, 40_000))
            for i in range(n):
                label(send(hops[i], hops[i + 1], amounts[i]), True)

        run("mule_chain", split, build)

    def fan_in(split):
        n, lo, hi = (6, 5000, 9000) if split == "train" else (12, 1000, 3000)

        def build(label):
            mule_inst = rng.choice(institutions)
            mule = account(rng.randint(2, 30), mule_inst)
            others = [i for i in institutions if i != mule_inst]
            for _ in range(n):
                victim, _ = person(rng.randint(2, 5), hi, rng.choice(others))  # cross-institution, a new payee for them
                label(send(victim, mule, rng.randint(lo, hi)), True)
            if rng.random() < 0.7:
                balance = conn.execute("SELECT balance_centavos FROM accounts WHERE id = %s", (mule,)).fetchone()[0]
                cash_out = min(balance // PESO * 9 // 10, 49_000)
                if cash_out > 0:
                    label(send(mule, old_account(), cash_out), True)

        run("fan_in", split, build)

    def new_account_cashout(split):
        lo, hi, floor = (11_000, 25_000, 10_000) if split == "train" else (26_000, 42_000, 25_000)

        def build(label):
            paid = rng.randint(lo, hi)
            payer, _ = person(rng.randint(2, 5), paid)
            fresh = account(0, funds=1000)  # opened minutes ago: created_at is now
            label(send(payer, fresh, paid), True)
            label(send(fresh, old_account(), rng.randint(floor, paid - 500)), True)

        run("new_account_cashout", split, build)

    jobs = [(normal, s) for s in ("train", "test") for _ in range(max(1, round(NORMAL_PER_SPLIT * scale)))]
    scenarios = {f.__name__: f for f in (takeover_drain, structuring, mule_chain, fan_in, new_account_cashout)}
    for name, counts in FRAUD_PER_SPLIT.items():
        for split, count in zip(("train", "test"), counts):
            jobs += [(scenarios[name], split)] * max(1, round(count * scale))
    rng.shuffle(jobs)
    for job, split in jobs:
        job(split)


def main():
    parser = argparse.ArgumentParser(description="Generate labeled training data into a fresh database.")
    parser.add_argument("--url", default=TRAIN_URL)
    args = parser.parse_args()
    name = conninfo_to_dict(args.url)["dbname"]
    if name == "bantay":
        raise SystemExit("Refusing to drop the dev database 'bantay'.")
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    with psycopg.connect(args.url, autocommit=True) as conn:
        conn.execute(SCHEMA)
        generate(conn)
        total, fraud = conn.execute("SELECT count(*), count(*) FILTER (WHERE is_fraud) FROM scenario_labels").fetchone()
        print(f"Generated {total} labeled transfers, {fraud} of them fraud, in {name}.")


if __name__ == "__main__":
    main()
