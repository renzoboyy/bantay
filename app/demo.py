"""The public demo (R10): each visitor is sent a scam text, sends the money, then decides the case.

It runs on the real ledger, fraud rules and cases. Every visit has its own two accounts, so visitors never
meet, and a visit can make one transfer and one decision, so there is nothing to repeat or type.
"""

from app import cases, ledger

AMOUNT_CENTAVOS = 4_800_000  # ₱48,000: the near-limit rule holds it
OPENING_CENTAVOS = 5_000_000
# Names the seed does not use, so demo cases are easy to tell apart in the queue.
SENDER = ("Nena B.", "Alon Wallet")
RECEIVER = ("Rolly C.", "Bituin Pay")
# Fixed text: the audit log cannot be edited, so strangers must not be able to write in it.
NOTES = {
    "reject": "Called the sender. A text message told them to move the money.",
    "release": "Released without calling the sender.",
}
# shortcut: one cap for everyone, so one person can use it up; limit by address when that happens
MAX_PER_MINUTE = 30
MAX_PER_DAY = 1000


class Busy(Exception):
    pass


def start(conn):
    recent, today = conn.execute(
        "SELECT count(*) FILTER (WHERE created_at > now() - interval '1 minute') AS recent, count(*) AS today"
        " FROM demo_visits WHERE created_at > now() - interval '1 day'"
    ).fetchone().values()
    if recent >= MAX_PER_MINUTE or today >= MAX_PER_DAY:
        raise Busy("The demo is busy right now. Try again in a few minutes.")
    with conn.transaction():
        # A year old, so the new-account rule stays out of it and the case has one clear reason.
        sender, receiver = [
            conn.execute(
                "INSERT INTO accounts (institution_id, holder_name, created_at)"
                " VALUES ((SELECT id FROM institutions WHERE name = %s), %s, now() - interval '1 year') RETURNING id",
                (institution, name),
            ).fetchone()["id"]
            for name, institution in (SENDER, RECEIVER)
        ]
        ledger.fund(conn, sender, OPENING_CENTAVOS)
        visit = conn.execute("INSERT INTO demo_visits (sender_id, receiver_id) VALUES (%s, %s) RETURNING *", (sender, receiver)).fetchone()
    return state(conn, visit)


def find(conn, visit_id):
    return conn.execute("SELECT * FROM demo_visits WHERE id = %s", (visit_id,)).fetchone()


def state(conn, visit):
    """What this visitor may see: their balance, the transfer they are asked to make, and its case once there is one."""
    found = cases.find(conn, account_id=visit["sender_id"])
    balance = conn.execute("SELECT balance_centavos FROM accounts WHERE id = %s", (visit["sender_id"],)).fetchone()
    return {
        "id": visit["id"],
        **balance,
        "amount_centavos": AMOUNT_CENTAVOS,
        "case": cases.detail(conn, found[0]["id"]) if found else None,
    }


def send(conn, visit):
    # The visit is the idempotency key: pressing Send twice, or retrying after a lost reply, sends once.
    return ledger.transfer(conn, visit["id"], visit["sender_id"], visit["receiver_id"], AMOUNT_CENTAVOS)


def decide(conn, visit, action):
    found = cases.find(conn, account_id=visit["sender_id"])
    if not found:
        raise cases.CaseNotFound("Send the money first.")
    analyst = conn.execute("SELECT id FROM analysts WHERE token_hash = 'none'").fetchone()
    cases.act(conn, found[0]["id"], analyst["id"], action, NOTES[action])
    return state(conn, visit)
