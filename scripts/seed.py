"""Reset the database and fill it with synthetic accounts and transfers.

Run from the repo root:  python -m scripts.seed
With --if-empty it does nothing when the database already has tables (used when the container starts).
The new data is built beside the old and swapped in at the end, so visitors never meet a half-filled database.
Everything here is invented. Institution and holder names do not refer to real banks or people.
"""

import hashlib
import os
import random
import secrets
import sys
from pathlib import Path
from uuid import uuid4

import psycopg

from app import ledger, score
from app.db import DATA_LOCK, DEV_URL

SCHEMA = (Path(__file__).parent.parent / "db" / "schema.sql").read_text(encoding="utf-8")
INSTITUTIONS = [("Sampaguita Bank", "bank"), ("Narra Savings", "bank"), ("Alon Wallet", "ewallet"), ("Bituin Pay", "ewallet")]
HOLDERS = [
    "Maria S.", "Ben A.", "Carlo D.", "Liza M.", "Jun T.", "Ana P.", "Rico V.", "Tess G.",
    "Noel B.", "Grace L.", "Dante C.", "Joy R.", "Mark E.", "Ella F.", "Vic N.", "Rosa Q.",
    "Leo H.", "Mia K.", "Art J.", "Bea O.", "Sam U.", "Kim W.", "Ray Y.", "Dina Z.",
]
# Public on purpose: these are synthetic demo credentials, also listed in .env.example and the README.
ANALYSTS = [
    ("Andrea (analyst)", "analyst", "demo-andrea-token-0001"),
    ("Miguel (analyst)", "analyst", "demo-miguel-token-0002"),
    ("Sofia (senior)", "senior", "demo-sofia-token-0003"),
]


def analyst_tokens():
    """The published tokens work only where only this computer can use them. A hosted database gets private ones."""
    if given := os.environ.get("BANTAY_ANALYST_TOKENS"):
        tokens = [t.strip() for t in given.split(",")]
        if len(tokens) != len(ANALYSTS) or not all(tokens):
            raise ValueError(f"BANTAY_ANALYST_TOKENS needs {len(ANALYSTS)} tokens, separated by commas.")
        return tokens
    if "DATABASE_URL" not in os.environ:
        return [token for _, _, token in ANALYSTS]
    print("BANTAY_ANALYST_TOKENS is not set, so nobody can sign in as an analyst.")
    return [secrets.token_urlsafe(32) for _ in ANALYSTS]


OPENING_CENTAVOS = 6_000_000  # every account starts with ₱60,000
OPENING_TOTAL = OPENING_CENTAVOS * (len(HOLDERS) + 1)  # +1 for the new account in the fraud scenarios


# Tables without a schema name land in "fresh" on this connection. A pooled address refuses these options, so use a direct one.
# The timeout: a swap that cannot get its locks gives up and keeps the old data, instead of making every visitor wait.
BUILD = "-c search_path=fresh -c lock_timeout=10s"
ONE_RESET = 7105  # any fixed number: two resets at once would build in the same place


def main(if_empty=False):
    rng = random.Random(7)  # fixed seed: the same data every run, so demos and screenshots match
    with psycopg.connect(os.environ.get("DATABASE_URL", DEV_URL), autocommit=True, options=BUILD) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (ONE_RESET,))
        if if_empty and conn.execute("SELECT to_regclass('public.accounts')").fetchone()[0]:
            print("Database already has data, leaving it as it is.")
            return
        tokens = analyst_tokens()
        conn.execute("DROP SCHEMA IF EXISTS fresh CASCADE; CREATE SCHEMA fresh;")  # one may be left from a reset that failed
        conn.execute(SCHEMA)
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO analysts (name, role, token_hash) VALUES (%s, %s, %s)",
                [(name, role, hashlib.sha256(token.encode()).hexdigest()) for (name, role, _), token in zip(ANALYSTS, tokens)],
            )
        institution_ids = [
            conn.execute("INSERT INTO institutions (name, kind) VALUES (%s, %s) RETURNING id", row).fetchone()[0]
            for row in INSTITUTIONS
        ]

        def open_account(name, age_days):
            account_id = conn.execute(
                "INSERT INTO accounts (institution_id, holder_name, created_at)"
                " VALUES (%s, %s, now() - make_interval(days => %s)) RETURNING id",
                (rng.choice(institution_ids), name, age_days),
            ).fetchone()[0]
            # Opening balance comes through the ledger, dated when the account opened.
            conn.execute(
                "UPDATE transfers SET created_at = (SELECT created_at FROM accounts WHERE id = %s) WHERE id = ANY(%s)",
                (account_id, ledger.fund(conn, account_id, OPENING_CENTAVOS)),
            )
            return account_id

        ids = {name: open_account(name, rng.randint(30, 900)) for name in HOLDERS}
        everyone = list(ids.values())

        # Ordinary traffic: small transfers spread over the last two weeks.
        for _ in range(80):
            sender, receiver = rng.sample(everyone, 2)
            t = ledger.transfer(conn, uuid4(), sender, receiver, rng.randint(1, 30) * 10_000)
            # Backdated straight away so ordinary traffic never looks like a burst to the fraud rules.
            conn.execute(
                "UPDATE transfers SET created_at = now() - make_interval(mins => %s) WHERE id = %s",
                (rng.randint(30, 20_000), t["id"]),
            )

        def send(sender, receiver, pesos):
            return ledger.transfer(conn, uuid4(), sender, receiver, pesos * 100)

        # Scenario 1, velocity: Carlo's account is taken over and drained in quick small transfers.
        for receiver in rng.sample(everyone[5:], 7):
            send(ids["Carlo D."], receiver, 900)
        # Scenario 2, near limit: Liza sends just under the ₱50,000 cap.
        send(ids["Liza M."], ids["Noel B."], 48_500)
        # Scenario 3, new account: opened minutes ago, already moving ₱15,000.
        send(open_account("Paolo R.", 0), ids["Grace L."], 15_000)
        # Scenario 4, rapid in-and-out: Jun receives ₱20,000 and passes ₱19,000 on at once (a mule account).
        send(ids["Ana P."], ids["Jun T."], 20_000)
        send(ids["Jun T."], ids["Rico V."], 19_000)
        # Scenario 5, rolling sum: Mark splits a large amount into pieces under the near-limit threshold.
        ledger.fund(conn, ids["Mark E."], 6_000_000)
        for receiver in ("Bea O.", "Sam U.", "Kim W."):
            send(ids["Mark E."], ids[receiver], 39_000)

        # Score every customer transfer, as the API would have, so the case pages and dashboard have scores.
        for (transfer_id,) in conn.execute(
            "SELECT t.id FROM transfers t JOIN accounts a ON a.id = t.from_account_id WHERE a.kind = 'customer' ORDER BY t.id"
        ).fetchall():
            score.record(conn, transfer_id)

        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (DATA_LOCK,))  # waits for the requests that are running
            conn.execute("DROP SCHEMA public CASCADE; ALTER SCHEMA fresh RENAME TO public;")

        total, held = conn.execute("SELECT count(*), count(*) FILTER (WHERE status = 'held') FROM public.transfers").fetchone()
        print(f"Seeded {len(ids) + 1} accounts and {total} transfers, {held} of them held for review.")


if __name__ == "__main__":
    main(if_empty="--if-empty" in sys.argv)
