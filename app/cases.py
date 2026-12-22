"""Case management: what analysts may do with a held transfer, and the audit log of what they did (R6)."""

from psycopg.rows import dict_row

from app import ledger

ACTIONS = ("hold", "escalate", "release", "reject")
# Where each action leaves the case. 'hold' keeps it where it is: the analyst looked and wants it to stay held.
NEXT_STATUS = {"escalate": "escalated", "release": "released", "reject": "rejected"}


class CaseError(Exception):
    """A case action that was refused. Nothing was saved."""


class CaseNotFound(CaseError):
    pass


class NotAllowed(CaseError):
    pass


class CaseClosed(CaseError):
    pass


def open_case(cur, transfer_id):
    """Called by the ledger when a transfer is held. The first audit entry belongs to the system, not a person."""
    case_id = cur.execute("INSERT INTO cases (transfer_id) VALUES (%s) RETURNING id", (transfer_id,)).fetchone()["id"]
    cur.execute("INSERT INTO case_events (case_id, action, note) VALUES (%s, 'open', 'Held automatically by fraud rules.')", (case_id,))


def find(conn, status=None, case_id=None, account_id=None):
    """Cases with who sent what to whom and why it was held: unresolved ones oldest first, then resolved ones newest first."""
    return conn.cursor(row_factory=dict_row).execute(
        """
        SELECT c.id, c.status, c.created_at, c.updated_at,
               t.id AS transfer_id, t.amount_centavos, t.status AS transfer_status,
               s.id AS sender_id, s.holder_name AS sender, si.name AS sender_institution,
               r.id AS receiver_id, r.holder_name AS receiver, ri.name AS receiver_institution,
               (SELECT json_agg(json_build_object('rule', rule, 'reason', reason) ORDER BY id)
                  FROM fraud_flags WHERE transfer_id = t.id) AS flags,
               sc.score, sc.factors, sc.model_version
          FROM cases c
          JOIN transfers t ON t.id = c.transfer_id
          JOIN accounts s ON s.id = t.from_account_id JOIN institutions si ON si.id = s.institution_id
          JOIN accounts r ON r.id = t.to_account_id JOIN institutions ri ON ri.id = r.institution_id
          LEFT JOIN LATERAL (SELECT score, factors, model_version FROM scores
                              WHERE transfer_id = t.id ORDER BY id DESC LIMIT 1) sc ON true
         WHERE (%(status)s::text IS NULL OR c.status = %(status)s)
           AND (%(case_id)s::bigint IS NULL OR c.id = %(case_id)s)
           AND (%(account_id)s::bigint IS NULL OR %(account_id)s IN (s.id, r.id))
         ORDER BY (c.status IN ('released', 'rejected')),
                  CASE WHEN c.status IN ('released', 'rejected') THEN NULL ELSE c.created_at END ASC,
                  c.created_at DESC, c.id DESC
         -- shortcut: first 200 only, add paging when the queue outgrows one screen
         LIMIT 200
        """,
        {"status": status, "case_id": case_id, "account_id": account_id},
    ).fetchall()


def detail(conn, case_id):
    """One case with its full audit log and ledger entries, oldest first."""
    found = find(conn, case_id=case_id)
    if not found:
        raise CaseNotFound("Case not found.")
    events = conn.cursor(row_factory=dict_row).execute(
        "SELECT e.action, e.note, e.created_at, a.name AS analyst, a.role AS analyst_role"
        " FROM case_events e LEFT JOIN analysts a ON a.id = e.analyst_id WHERE e.case_id = %s ORDER BY e.id",
        (case_id,),
    ).fetchall()
    # Where the money has been: every posting behind this transfer, so the page can show the ledger and not only a status.
    entries = conn.cursor(row_factory=dict_row).execute(
        "SELECT e.id, e.amount_centavos, e.created_at, a.id AS account_id, a.holder_name, a.kind"
        " FROM ledger_entries e JOIN accounts a ON a.id = e.account_id WHERE e.transfer_id = %s ORDER BY e.id",
        (found[0]["transfer_id"],),
    ).fetchall()
    return {**found[0], "events": events, "entries": entries}


def act(conn, case_id, analyst_id, action, note):
    """Apply one analyst action to a case. The status change, any money movement and the audit entry commit together."""
    if action not in ACTIONS:
        raise CaseError(f"Action must be one of: {', '.join(ACTIONS)}.")
    # Every action needs a reason, so the audit log can answer "why" and not only "who" and "when".
    if not note or not note.strip():
        raise CaseError("A note explaining the action is required.")

    with conn.transaction(), conn.cursor(row_factory=dict_row) as cur:
        analyst = cur.execute("SELECT id, role FROM analysts WHERE id = %s", (analyst_id,)).fetchone()
        if analyst is None:
            raise NotAllowed("Unknown analyst.")
        # Lock the case so two analysts acting at the same moment are handled one after the other.
        # Without it both could release the same transfer and pay the receiver twice.
        case = cur.execute("SELECT id, status, transfer_id FROM cases WHERE id = %s FOR UPDATE", (case_id,)).fetchone()
        if case is None:
            raise CaseNotFound("Case not found.")
        if case["status"] in ("released", "rejected"):
            raise CaseClosed(f"This case was already {case['status']}.")
        if case["status"] == "escalated":
            if action == "escalate":
                raise CaseClosed("This case is already escalated.")
            # Who may do what: once a case is escalated, the money decision belongs to a senior.
            if action in ("release", "reject") and analyst["role"] != "senior":
                raise NotAllowed("Only a senior analyst can release or reject an escalated case.")
            # Escalating exists to get a second person's view; a senior who escalates must not also approve it.
            if action in ("release", "reject"):
                escalator = cur.execute(
                    "SELECT analyst_id FROM case_events WHERE case_id = %s AND action = 'escalate' ORDER BY id DESC LIMIT 1",
                    (case_id,),
                ).fetchone()
                if escalator and escalator["analyst_id"] == analyst["id"]:
                    raise NotAllowed("The analyst who escalated this case cannot also decide it.")

        if action == "release":
            ledger.settle(cur, case["transfer_id"], deliver=True)
        elif action == "reject":
            ledger.settle(cur, case["transfer_id"], deliver=False)
        if action in NEXT_STATUS:
            cur.execute("UPDATE cases SET status = %s, updated_at = now() WHERE id = %s", (NEXT_STATUS[action], case_id))
        cur.execute(
            "INSERT INTO case_events (case_id, analyst_id, action, note) VALUES (%s, %s, %s, %s)",
            (case_id, analyst_id, action, note.strip()),
        )
    return detail(conn, case_id)
