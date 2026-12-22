"""The supervisor dashboard (R7): patterns across many transfers that the per-transfer rules cannot see.

Read-only plain SQL. Money is whole centavos; the 80% test is integer math, never floats.
"""

from psycopg.rows import dict_row

from app.fraud import IN_OUT_MIN_CENTAVOS  # same "worth noticing" floor as the rapid in-and-out rule

FAN_IN_MIN_SENDERS = 5
FAN_IN_WINDOW = "1 hour"
CHAIN_PASS_ON_NUM, CHAIN_PASS_ON_DEN = 4, 5  # the middle account passes on at least 4/5 (80%) of what it received
CHAIN_WINDOW = "10 minutes"
LIST_LIMIT = 20

FAN_IN = f"""
SELECT r.id AS receiver_id, r.holder_name AS receiver, i.name AS institution,
       count(DISTINCT t.from_account_id) AS senders, sum(t.amount_centavos)::bigint AS total_centavos,
       max(t.created_at) AS last_at
  FROM transfers t
  JOIN accounts s ON s.id = t.from_account_id AND s.kind = 'customer'
  JOIN accounts r ON r.id = t.to_account_id
  JOIN institutions i ON i.id = r.institution_id
 WHERE t.status <> 'refused' AND t.created_at > now() - interval '{FAN_IN_WINDOW}'
 GROUP BY r.id, r.holder_name, i.name
HAVING count(DISTINCT t.from_account_id) >= {FAN_IN_MIN_SENDERS}
 ORDER BY senders DESC, last_at DESC
"""

MULE_CHAINS = f"""
SELECT a.id AS first_id, a.holder_name AS first, b.id AS middle_id, b.holder_name AS middle,
       c.id AS last_id, c.holder_name AS last,
       tin.amount_centavos AS in_centavos, tout.amount_centavos AS out_centavos,
       tin.created_at AS in_at, tout.created_at AS out_at
  FROM transfers tin
  JOIN transfers tout ON tout.from_account_id = tin.to_account_id AND tout.id > tin.id
                     AND tout.created_at BETWEEN tin.created_at AND tin.created_at + interval '{CHAIN_WINDOW}'
                     -- Passed on: between 80% and all of what came in. Sending more than arrived is the
                     -- account's own money, not a pass-through, and tiny amounts are everyday noise.
                     AND tout.amount_centavos * {CHAIN_PASS_ON_DEN} >= tin.amount_centavos * {CHAIN_PASS_ON_NUM}
                     AND tout.amount_centavos <= tin.amount_centavos
                     AND tin.amount_centavos >= {IN_OUT_MIN_CENTAVOS}
  JOIN accounts a ON a.id = tin.from_account_id AND a.kind = 'customer'
  JOIN accounts b ON b.id = tin.to_account_id AND b.kind = 'customer'
  JOIN accounts c ON c.id = tout.to_account_id AND c.kind = 'customer'
 WHERE tin.status = 'completed' AND tout.status <> 'refused' AND tout.to_account_id <> tin.from_account_id
 ORDER BY tout.created_at DESC
 LIMIT {LIST_LIMIT}
"""

HELD_BY_PAIR = """
SELECT si.name AS sender_institution, ri.name AS receiver_institution,
       count(*) AS transfers, sum(t.amount_centavos)::bigint AS total_centavos
  FROM transfers t
  JOIN accounts s ON s.id = t.from_account_id JOIN institutions si ON si.id = s.institution_id
  JOIN accounts r ON r.id = t.to_account_id JOIN institutions ri ON ri.id = r.institution_id
 WHERE t.status = 'held'
 GROUP BY si.name, ri.name
 ORDER BY total_centavos DESC
"""

# Completed transfers are final, so this list has no actions. Latest score of each transfer.
WATCHLIST = f"""
SELECT t.id AS transfer_id, t.amount_centavos, t.created_at,
       s.id AS sender_id, s.holder_name AS sender, r.id AS receiver_id, r.holder_name AS receiver,
       sc.score, sc.factors
  FROM transfers t
  JOIN accounts s ON s.id = t.from_account_id AND s.kind = 'customer'
  JOIN accounts r ON r.id = t.to_account_id
  JOIN LATERAL (SELECT score, factors FROM scores WHERE transfer_id = t.id ORDER BY id DESC LIMIT 1) sc ON true
 WHERE t.status = 'completed'
 ORDER BY sc.score DESC, t.id DESC
 LIMIT {LIST_LIMIT}
"""


def panels(conn):
    cur = conn.cursor(row_factory=dict_row)
    return {
        "fan_in": cur.execute(FAN_IN).fetchall(),
        "mule_chains": cur.execute(MULE_CHAINS).fetchall(),
        "held_by_institution_pair": cur.execute(HELD_BY_PAIR).fetchall(),
        "watchlist": cur.execute(WATCHLIST).fetchall(),
    }
