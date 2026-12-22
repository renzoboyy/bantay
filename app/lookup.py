"""Read-only lookups for an investigation: any transfer, and one account with its history (R9)."""

from psycopg.rows import dict_row

from app import cases

PAGE_SIZE = 50

FIND = f"""
SELECT t.id, t.amount_centavos, t.status, t.created_at,
       s.id AS sender_id, s.holder_name AS sender, si.name AS sender_institution, s.kind AS sender_kind,
       r.id AS receiver_id, r.holder_name AS receiver, ri.name AS receiver_institution,
       c.id AS case_id, sc.score
  FROM transfers t
  JOIN accounts s ON s.id = t.from_account_id JOIN institutions si ON si.id = s.institution_id
  JOIN accounts r ON r.id = t.to_account_id JOIN institutions ri ON ri.id = r.institution_id
  LEFT JOIN cases c ON c.transfer_id = t.id
  LEFT JOIN LATERAL (SELECT score FROM scores WHERE transfer_id = t.id ORDER BY id DESC LIMIT 1) sc ON true
 WHERE (%(account_id)s::bigint IS NULL OR %(account_id)s IN (s.id, r.id))
   -- Opening balances belong to an account's history, but in a search they are only noise.
   AND (%(account_id)s::bigint IS NOT NULL OR s.kind = 'customer')
   -- strpos, not LIKE: a %% or _ typed in the search box is an ordinary character.
   AND (%(name)s::text IS NULL OR strpos(lower(s.holder_name), lower(%(name)s)) > 0 OR strpos(lower(r.holder_name), lower(%(name)s)) > 0)
   AND (%(status)s::text IS NULL OR t.status = %(status)s)
   AND (%(min_centavos)s::bigint IS NULL OR t.amount_centavos >= %(min_centavos)s)
   AND (%(max_centavos)s::bigint IS NULL OR t.amount_centavos <= %(max_centavos)s)
   -- Dates are days in Manila, both ends included, wherever the server runs.
   AND (%(since)s::date IS NULL OR t.created_at >= %(since)s::date::timestamp AT TIME ZONE 'Asia/Manila')
   AND (%(until)s::date IS NULL OR t.created_at < (%(until)s::date + 1)::timestamp AT TIME ZONE 'Asia/Manila')
 ORDER BY t.created_at DESC, t.id DESC
 LIMIT {PAGE_SIZE + 1} OFFSET %(offset)s
"""


def transfers(conn, *, account_id=None, name=None, status=None, min_centavos=None, max_centavos=None, since=None, until=None, page=1):
    """One page of transfers, newest first, and whether there is another page."""
    # shortcut: OFFSET paging reads every skipped row, switch to a (created_at, id) cursor when the table gets large
    rows = conn.cursor(row_factory=dict_row).execute(
        FIND,
        {
            "account_id": account_id, "name": name or None, "status": status, "min_centavos": min_centavos,
            "max_centavos": max_centavos, "since": since, "until": until, "offset": (page - 1) * PAGE_SIZE,
        },
    ).fetchall()
    return {"transfers": rows[:PAGE_SIZE], "has_more": len(rows) > PAGE_SIZE}


def account(conn, account_id):
    """A customer account, its cases and the first page of its transfers. None if there is no such customer."""
    found = conn.cursor(row_factory=dict_row).execute(
        "SELECT a.id, a.holder_name, a.balance_centavos, a.created_at, i.name AS institution, i.kind AS institution_kind"
        " FROM accounts a JOIN institutions i ON i.id = a.institution_id WHERE a.id = %s AND a.kind = 'customer'",
        (account_id,),
    ).fetchone()
    if found is None:
        return None
    return {**found, "cases": cases.find(conn, account_id=account_id), **transfers(conn, account_id=account_id)}
