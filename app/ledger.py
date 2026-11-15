"""The ledger core: the only code that moves money."""

from psycopg.rows import dict_row


class TransferError(Exception):
    """A transfer that was refused. Nothing was saved."""


class AccountNotFound(TransferError):
    pass


class InsufficientFunds(TransferError):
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
    return cur.execute("SELECT * FROM transfers WHERE id = %s", (transfer_id,)).fetchone()


def transfer(conn, idempotency_key, from_id, to_id, amount):
    """Send `amount` centavos from one account to another. All of it happens or none of it does."""
    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        balances = {
            row["id"]: row["balance_centavos"]
            for row in cur.execute("SELECT id, balance_centavos FROM accounts WHERE id = ANY(%s)", ([from_id, to_id],))
        }
        if len(balances) < 2:
            raise AccountNotFound("Sender or receiver account does not exist.")
        if balances[from_id] < amount:
            raise InsufficientFunds("The sender does not have enough balance.")
        transfer_id = cur.execute(
            "INSERT INTO transfers (idempotency_key, from_account_id, to_account_id, amount_centavos)"
            " VALUES (%s, %s, %s, %s) RETURNING id",
            (idempotency_key, from_id, to_id, amount),
        ).fetchone()["id"]
        _post(cur, transfer_id, from_id, to_id, amount)
        return get_transfer(cur, transfer_id)
