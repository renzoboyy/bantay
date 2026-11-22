"""Fraud rules. Each rule that fires gives a plain-language reason an analyst can read (R5)."""

WINDOW_MINUTES = 10
VELOCITY_MAX = 5  # transfers a sender may make inside the window before the next one is held
NEAR_LIMIT_CENTAVOS = 4_500_000  # ₱45,000, within 10% of the ₱50,000 limit
NEW_ACCOUNT_HOURS = 24
NEW_ACCOUNT_CENTAVOS = 1_000_000  # ₱10,000
IN_OUT_MIN_CENTAVOS = 500_000  # ₱5,000 received before the in-and-out rule applies


def peso(centavos):
    return f"₱{centavos // 100:,}.{centavos % 100:02d}"


def check(cur, transfer_id, sender_id, amount):
    """Return [(rule, reason), ...] for a transfer. An empty list means it looks normal.

    Called while the sender's account row is locked, so two transfers from the same sender
    are judged one after the other and cannot both slip under the velocity rule.
    """
    facts = cur.execute(
        """
        SELECT
            -- Every attempt counts, refused ones included: many failed sends in a row is someone probing
            -- an account they have taken over.
            (SELECT count(*) FROM transfers
              WHERE from_account_id = %(sender)s AND id <> %(transfer)s
                AND created_at > now() - make_interval(mins => %(window)s)) AS sent,
            (SELECT count(*) FROM transfers
              WHERE from_account_id = %(sender)s AND status = 'refused'
                AND created_at > now() - make_interval(mins => %(window)s)) AS refused,
            -- Only completed transfers count as received: held money never reached the sender.
            -- Money from Bantay's own accounts (opening balances) is not a customer passing money along.
            (SELECT coalesce(sum(amount_centavos), 0)::bigint FROM transfers
              WHERE to_account_id = %(sender)s AND status = 'completed'
                AND from_account_id IN (SELECT id FROM accounts WHERE kind = 'customer')
                AND created_at > now() - make_interval(mins => %(window)s)) AS received,
            (SELECT created_at > now() - make_interval(hours => %(new_hours)s)
               FROM accounts WHERE id = %(sender)s) AS is_new
        """,
        {"sender": sender_id, "transfer": transfer_id, "window": WINDOW_MINUTES, "new_hours": NEW_ACCOUNT_HOURS},
    ).fetchone()

    flags = []
    # Velocity: scammers who control an account drain it in many quick transfers.
    if facts["sent"] >= VELOCITY_MAX:
        refused = f", {facts['refused']} of them refused for lack of funds" if facts["refused"] else ""
        flags.append(("velocity", f"Sender already made {facts['sent']} transfers in the last {WINDOW_MINUTES} minutes{refused}."))
    # Near limit: amounts just under the cap are a way to move the most money per transfer.
    if amount >= NEAR_LIMIT_CENTAVOS:
        flags.append(("near_limit", f"Amount {peso(amount)} is within 10% of the ₱50,000 per-transfer limit."))
    # New account: accounts opened for fraud move large sums right after opening.
    if facts["is_new"] and amount >= NEW_ACCOUNT_CENTAVOS:
        flags.append(("new_account", f"Sender account is less than {NEW_ACCOUNT_HOURS} hours old and is sending {peso(amount)}."))
    # Rapid in-and-out: a mule account passes on most of what it just received.
    # Integer math (amount * 5 >= received * 4) is the 80% test without floats.
    if facts["received"] >= IN_OUT_MIN_CENTAVOS and amount * 5 >= facts["received"] * 4:
        flags.append((
            "rapid_in_out",
            f"Sender received {peso(facts['received'])} in the last {WINDOW_MINUTES} minutes and is sending {peso(amount)} straight out.",
        ))
    return flags
