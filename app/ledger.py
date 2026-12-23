"""The ledger core: the only code that moves money."""

from uuid import uuid4

from psycopg.rows import dict_row

from app import cases, fraud

LIMIT_CENTAVOS = 5_000_000  # ₱50,000 per transfer


REFUSED = "The sender does not have enough balance."


class TransferError(Exception):
    """A transfer that was refused. Nothing was saved."""


class AccountNotFound(TransferError):
    pass


class InsufficientFunds(TransferError):
    pass


class InvalidTransfer(TransferError):
    pass


class IdempotencyConflict(TransferError):
    pass


def _post(cur, transfer_id, from_id, to_id, amount):
    """Move `amount` between two accounts as one balanced pair of entries."""
    # Both entries are written together so a transfer's entries always sum to zero (R1).
    cur.execute(
        "INSERT INTO ledger_entries (transfer_id, account_id, amount_centavos) VALUES (%s, %s, %s), (%s, %s, %s)",
        (transfer_id, from_id, -amount, transfer_id, to_id, amount),
    )
    # The stored balance moves in the same transaction as the entries, so the two can never disagree.
    cur.execute("UPDATE accounts SET balance_centavos = balance_centavos - %s WHERE id = %s", (amount, from_id))
    cur.execute("UPDATE accounts SET balance_centavos = balance_centavos + %s WHERE id = %s", (amount, to_id))


def get_transfer(cur, transfer_id):
    """A transfer with the fraud reasons attached to it, if any."""
    return cur.execute(
        "SELECT t.*, coalesce((SELECT json_agg(json_build_object('rule', rule, 'reason', reason) ORDER BY id)"
        " FROM fraud_flags WHERE transfer_id = t.id), '[]'::json) AS flags FROM transfers t WHERE t.id = %s",
        (transfer_id,),
    ).fetchone()


def suspense_id(cur):
    return cur.execute("SELECT id FROM accounts WHERE kind = 'suspense'").fetchone()["id"]


def transfer(conn, idempotency_key, from_id, to_id, amount, trace=None):
    """Send `amount` centavos from one account to another. All of it happens or none of it does.

    Pass a list as `trace` to have each step noted in it as it happens. The wallet shows it; nothing reads it here.
    """
    trace = [] if trace is None else trace
    trace.append({"step": "limit", "amount": amount, "limit": LIMIT_CENTAVOS})
    if not 0 < amount <= LIMIT_CENTAVOS:
        raise InvalidTransfer("Amount must be above ₱0 and at most ₱50,000.")
    if from_id == to_id:
        raise InvalidTransfer("Sender and receiver must be different accounts.")

    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        # Locking (R3): lock both account rows before anything else, always in ascending id order.
        # Without the lock two transfers could both read the same balance and both spend it.
        # Without the fixed order, A->B and B->A at the same time would deadlock.
        # It has to come before the INSERT below: that INSERT's foreign keys take a weaker lock on the
        # same rows, and two transfers upgrading from it at once deadlock each other.
        balances = {
            row["id"]: row["balance_centavos"]
            for row in cur.execute(
                "SELECT id, balance_centavos FROM accounts WHERE id = ANY(%s) ORDER BY id FOR UPDATE", ([from_id, to_id],)
            )
        }
        if len(balances) < 2:
            raise AccountNotFound("Sender or receiver account does not exist.")
        trace.append({"step": "lock"})

        # Idempotency (R2): claim the key. If it was already used, nothing is inserted and the original
        # transfer is returned, so a retried request can never pay twice.
        claimed = cur.execute(
            "INSERT INTO transfers (idempotency_key, from_account_id, to_account_id, amount_centavos)"
            " VALUES (%s, %s, %s, %s) ON CONFLICT (idempotency_key) DO NOTHING RETURNING id",
            (idempotency_key, from_id, to_id, amount),
        ).fetchone()
        trace.append({"step": "key", "seen_before": claimed is None})
        if claimed is None:
            original = cur.execute("SELECT * FROM transfers WHERE idempotency_key = %s", (idempotency_key,)).fetchone()
            if (original["from_account_id"], original["to_account_id"], original["amount_centavos"]) != (from_id, to_id, amount):
                raise IdempotencyConflict("This idempotency key was already used for a different transfer.")
            if original["status"] == "refused":
                raise InsufficientFunds(REFUSED)
            return get_transfer(cur, original["id"])

        # A refusal is saved with its key, not rolled back: the key belongs to one send, and that send failed.
        # Otherwise a delayed automatic retry could succeed after a top-up and send money the user thought
        # was never sent. Only a new send (a new key) can try again. No entries: no money moves.
        trace.append({"step": "balance", "balance": balances[from_id], "amount": amount})
        if balances[from_id] < amount:
            cur.execute("UPDATE transfers SET status = 'refused' WHERE id = %s", (claimed["id"],))
        else:
            return _deliver_or_hold(cur, claimed["id"], from_id, to_id, amount, trace)
    # Raised only after the transaction has committed, so the refusal is kept.
    raise InsufficientFunds(REFUSED)


def _deliver_or_hold(cur, transfer_id, from_id, to_id, amount, trace):
    """The money-moving half of transfer(). Runs inside its transaction, under its locks, after the balance check."""
    # Fraud (R5): judged here, inside the transaction and under the sender's lock.
    facts = fraud.facts(cur, transfer_id, from_id)
    flags = fraud.check(facts, amount)
    trace.append({"step": "rules", **facts, "fired": [rule for rule, _ in flags]})
    if flags:
        # A held transfer still takes the money from the sender, but parks it in the suspense account
        # instead of delivering it. The sender cannot spend it again while an analyst decides.
        # The suspense row is only ever locked after the customer rows, so lock order stays consistent.
        cur.execute("UPDATE transfers SET status = 'held' WHERE id = %s", (transfer_id,))
        cur.executemany(
            "INSERT INTO fraud_flags (transfer_id, rule, reason) VALUES (%s, %s, %s)",
            [(transfer_id, rule, reason) for rule, reason in flags],
        )
        cases.open_case(cur, transfer_id)
        to_id = suspense_id(cur)
    _post(cur, transfer_id, from_id, to_id, amount)
    trace.append({"step": "post"})
    return get_transfer(cur, transfer_id)


def fund(conn, account_id, amount):
    """Put `amount` centavos into a customer account from the funding account. Returns the new transfer ids.

    This is how money enters Bantay (the seed and tests use it), so every balance is exactly the sum of its
    entries and all entries in the system sum to zero. No fraud checks: the operator is creating money here,
    not a customer sending it.
    """
    if amount <= 0:
        raise InvalidTransfer("Funding must be above ₱0.")
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        # Customer row first, system row after: the same lock order as transfer() and settle().
        if cur.execute("SELECT 1 FROM accounts WHERE id = %s AND kind = 'customer' FOR UPDATE", (account_id,)).fetchone() is None:
            raise AccountNotFound("Only a customer account can be funded.")
        funding_id = cur.execute("SELECT id FROM accounts WHERE kind = 'funding'").fetchone()["id"]
        ids = []
        while amount > 0:
            # The schema caps every transfer at ₱50,000, funding included, so large amounts go in pieces.
            piece = min(amount, LIMIT_CENTAVOS)
            ids.append(cur.execute(
                "INSERT INTO transfers (idempotency_key, from_account_id, to_account_id, amount_centavos)"
                " VALUES (%s, %s, %s, %s) RETURNING id",
                (uuid4(), funding_id, account_id, piece),
            ).fetchone()["id"])
            _post(cur, ids[-1], funding_id, account_id, piece)
            amount -= piece
        return ids


def settle(cur, transfer_id, deliver):
    """Finish a held transfer: deliver the money to the receiver, or return it to the sender.

    Runs inside the caller's transaction (the case action), so the decision and the money move together.
    """
    held = cur.execute("SELECT * FROM transfers WHERE id = %s AND status = 'held'", (transfer_id,)).fetchone()
    if held is None:
        raise TransferError("This transfer is not on hold.")
    to_id = held["to_account_id"] if deliver else held["from_account_id"]
    # Same lock order as transfer(): the customer row first, the suspense row after.
    cur.execute("SELECT 1 FROM accounts WHERE id = %s FOR UPDATE", (to_id,))
    # A second balanced pair under the same transfer: suspense -> destination. All four entries still sum to zero.
    _post(cur, transfer_id, suspense_id(cur), to_id, held["amount_centavos"])
    cur.execute("UPDATE transfers SET status = %s WHERE id = %s", ("completed" if deliver else "rejected", transfer_id))
