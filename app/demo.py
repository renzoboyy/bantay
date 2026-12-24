"""The wallet on the front page (R10): anyone can send money in it, and see what Bantay does with each transfer.

It runs on the real ledger, fraud rules and cases. Every visit has its own accounts and can reach no others.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from uuid import uuid4

from app import cases, db, ledger, lookup

OPENING_CENTAVOS = 5_000_000
OWNER = ("Nena B.", "Alon Wallet")
# Names the seed does not use, so a visitor's cases are easy to tell apart in the analyst's queue.
CONTACTS = [("Paulo M.", "Alon Wallet"), ("Kaye D.", "Sampaguita Bank"), ("Jomar S.", "Alon Wallet"), ("Lorna V.", "Narra Savings"), ("Migs T.", "Bituin Pay")]
SCAMMER = ("Rolly C.", "Bituin Pay")
PAYER = ("Dan F.", "Narra Savings")
# The accounts an attack is tried from. Each try gets a new one, so earlier tries never change the result.
ATTACKS = {"split": 12_000_000, "mule": 0, "burst": 1_000_000}
MULE_CENTAVOS = 2_000_000
BURST_SIZE, BURST_CENTAVOS = 20, 100_000
# Fixed text: the audit log cannot be edited, so strangers must not be able to write in it.
NOTES = {
    "reject": "A visitor to the wallet rejected this transfer.",
    "release": "A visitor to the wallet released this transfer.",
}
# shortcut: one cap for everyone, so one person can use it up; limit by address when that happens
MAX_PER_MINUTE = 30
MAX_PER_DAY = 1000
MAX_TRANSFERS = 100
MAX_ATTACKS = 20
one_burst = Lock()  # a burst opens 20 database connections, and Postgres allows 100 in all


class Busy(Exception):
    pass


class NotYours(Exception):
    pass


CLOSED = "This wallet has closed. Start over to get a new one."


def start(conn):
    recent, today = conn.execute(
        "SELECT count(*) FILTER (WHERE created_at > now() - interval '1 minute') AS recent, count(*) AS today"
        " FROM demo_visits WHERE created_at > now() - interval '1 day'"
    ).fetchone().values()
    if recent >= MAX_PER_MINUTE or today >= MAX_PER_DAY:
        raise Busy("The wallet is busy right now. Try again in a few minutes.")
    with conn.transaction():
        visit_id = conn.execute("INSERT INTO demo_visits DEFAULT VALUES RETURNING id").fetchone()["id"]
        me = _open(conn, visit_id, OWNER, "me")
        for contact in CONTACTS:
            _open(conn, visit_id, contact, "contact")
        _open(conn, visit_id, SCAMMER, "scammer")
        ledger.fund(conn, me, OPENING_CENTAVOS)
    return wallet(conn, visit_id, me)


def _open(conn, visit_id, who, role):
    name, institution = who
    # A year old, so the new-account rule stays quiet and each hold has the reason the visitor caused.
    account_id = conn.execute(
        "INSERT INTO accounts (institution_id, holder_name, created_at)"
        " VALUES ((SELECT id FROM institutions WHERE name = %s), %s, now() - interval '1 year') RETURNING id",
        (institution, name),
    ).fetchone()["id"]
    conn.execute("INSERT INTO demo_accounts (account_id, visit_id, role) VALUES (%s, %s, %s)", (account_id, visit_id, role))
    return account_id


def _accounts(conn, visit_id):
    found = conn.execute(
        "SELECT a.id, a.holder_name, a.balance_centavos, i.name AS institution, d.role"
        " FROM demo_accounts d JOIN accounts a ON a.id = d.account_id JOIN institutions i ON i.id = a.institution_id"
        " WHERE d.visit_id = %s ORDER BY a.id",
        (visit_id,),
    ).fetchall()
    if not found:  # the daily reset took it
        raise NotYours(CLOSED)
    return found


def wallet(conn, visit_id, account_id=None):
    """What the phone shows: one of the visitor's accounts, its history, and who they can send to."""
    accounts = _accounts(conn, visit_id)
    mine = [a for a in accounts if a["role"] in ("me", "attack") and account_id in (None, a["id"])]
    if not mine:
        raise NotYours(CLOSED)
    return {
        "visit_id": visit_id,
        "account": mine[0],
        "contacts": [a for a in accounts if a["role"] in ("contact", "scammer")],
        "transfers": lookup.transfers(conn, account_id=mine[0]["id"])["transfers"],
    }


def _check_room(conn, visit_id, wanted):
    # shortcut: checked without a lock, so sends at the same moment can pass it by a few; lock the visit if that matters
    sent = conn.execute(
        "SELECT count(*) AS n FROM transfers t JOIN demo_accounts d ON d.account_id = t.from_account_id WHERE d.visit_id = %s", (visit_id,)
    ).fetchone()["n"]
    if sent + wanted > MAX_TRANSFERS:
        raise Busy(f"This wallet has reached its {MAX_TRANSFERS} transfers. Start over to get a new one.")


def send(conn, visit_id, key, from_id, to_id, amount):
    """One transfer, with the steps the ledger took and how long they took."""
    accounts = {a["id"]: a["role"] for a in _accounts(conn, visit_id)}
    if accounts.get(from_id) not in ("me", "attack") or accounts.get(to_id) not in ("contact", "scammer"):
        raise NotYours("This wallet cannot send between those accounts.")
    _check_room(conn, visit_id, 1)
    return _run(conn, key, from_id, to_id, amount)


def _run(conn, key, from_id, to_id, amount):
    trace, sent, refused = [], None, None
    began = time.perf_counter()
    try:
        sent = ledger.transfer(conn, key, from_id, to_id, amount, trace)
    except (ledger.InvalidTransfer, ledger.InsufficientFunds) as e:
        refused = str(e)
    took = time.perf_counter() - began
    return {"trace": trace, "ms": round(took * 1000, 1), "refused": refused, "transfer": sent}


def case_of(conn, transfer_id):
    found = conn.execute("SELECT id FROM cases WHERE transfer_id = %s", (transfer_id,)).fetchone()
    return cases.detail(conn, found["id"]) if found else None


def open_attack(conn, visit_id, kind):
    """A new account to try an attack from, set up so the visitor only has to send."""
    accounts = _accounts(conn, visit_id)
    if sum(a["role"] == "attack" for a in accounts) >= MAX_ATTACKS:
        raise Busy("This wallet has tried every attack many times. Start over to get a new one.")
    _check_room(conn, visit_id, 1)
    with conn.transaction():
        account_id = _open(conn, visit_id, OWNER, "attack")
        if ATTACKS[kind]:
            ledger.fund(conn, account_id, ATTACKS[kind])
    if kind == "mule":
        # It has to come from a customer: the rule ignores money from Bantay's own accounts.
        # A new payer each time, or its own earlier transfers would get this one held.
        payer = _open(conn, visit_id, PAYER, "payer")
        ledger.fund(conn, payer, MULE_CENTAVOS)
        ledger.transfer(conn, uuid4(), payer, account_id, MULE_CENTAVOS)
    return wallet(conn, visit_id, account_id)


def burst(conn, visit_id, account_id):
    """20 transfers at the same moment, each on its own connection, from an account that can afford 10."""
    accounts = _accounts(conn, visit_id)
    if not any(a["id"] == account_id and a["role"] == "attack" for a in accounts):
        raise NotYours("This wallet cannot send from that account.")
    _check_room(conn, visit_id, BURST_SIZE)
    to_id = next(a["id"] for a in accounts if a["role"] == "contact")

    def one(_):
        with db.connect() as own:
            return _run(own, uuid4(), account_id, to_id, BURST_CENTAVOS)

    with one_burst, ThreadPoolExecutor(BURST_SIZE) as pool:
        return list(pool.map(one, range(BURST_SIZE)))


def decide(conn, visit_id, case_id, action):
    _accounts(conn, visit_id)  # says so if the wallet has closed
    mine = conn.execute(
        "SELECT c.transfer_id FROM cases c JOIN transfers t ON t.id = c.transfer_id"
        " JOIN demo_accounts d ON d.account_id = t.from_account_id WHERE c.id = %s AND d.visit_id = %s",
        (case_id, visit_id),
    ).fetchone()
    if mine is None:
        raise NotYours("This wallet has no such case.")
    analyst = conn.execute("SELECT id FROM analysts WHERE token_hash = 'none'").fetchone()
    try:
        return cases.act(conn, case_id, analyst["id"], action, NOTES[action])
    except cases.CaseClosed:  # pressed again after a lost reply: show what was already decided
        return cases.detail(conn, case_id)
