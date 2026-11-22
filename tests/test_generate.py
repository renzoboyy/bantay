import time

from scripts.generate import generate
from tests.conftest import SCHEMA
from tests.test_transfer import assert_ledger_balances

LABELED = (
    "SELECT t.from_account_id, t.to_account_id, t.amount_centavos, t.status"
    " FROM scenario_labels l JOIN transfers t ON t.id = l.transfer_id ORDER BY l.transfer_id"
)


def test_generate_is_labeled_balanced_and_repeatable(conn):
    started = time.monotonic()
    generate(conn, scale=0.05)
    assert time.monotonic() - started < 600

    assert {tuple(r) for r in conn.execute("SELECT DISTINCT split, is_fraud FROM scenario_labels")} == {
        (s, f) for s in ("train", "test") for f in (True, False)
    }
    assert conn.execute("SELECT count(*) FROM scenario_labels l JOIN transfers t ON t.id = l.transfer_id WHERE t.status = 'refused'").fetchone()[0] == 0
    assert_ledger_balances(conn)
    first = conn.execute(LABELED).fetchall()

    # Same seed, fresh database: the same accounts, pairs, amounts and outcomes in the same order.
    conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    conn.execute(SCHEMA)
    generate(conn, scale=0.05)
    assert conn.execute(LABELED).fetchall() == first
