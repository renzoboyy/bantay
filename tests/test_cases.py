import psycopg
import pytest
from fastapi.testclient import TestClient

from app import cases
from app.main import app
from tests.conftest import ANDREA_TOKEN, SOFIA_TOKEN, balance, bearer
from tests.test_safeguards import in_threads

client = TestClient(app)


def suspense_balance(conn):
    return conn.execute("SELECT balance_centavos FROM accounts WHERE kind = 'suspense'").fetchone()[0]


def entries_sum(conn):
    return conn.execute("SELECT sum(amount_centavos) FROM ledger_entries").fetchone()[0]


def test_held_transfer_opens_a_case_with_a_system_event(conn, held_case):
    case = cases.detail(conn, held_case)
    assert case["status"] == "open"
    assert (case["sender"], case["receiver"], case["amount_centavos"]) == ("Maria", "Ben", 4800000)
    assert case["flags"][0]["rule"] == "near_limit"
    assert [(e["action"], e["analyst"]) for e in case["events"]] == [("open", None)]


def test_release_delivers_the_money(conn, accounts, analysts, held_case):
    maria, ben = accounts
    andrea, _ = analysts
    case = cases.act(conn, held_case, andrea, "release", "Called the sender, transfer is genuine.")

    assert (case["status"], case["transfer_status"]) == ("released", "completed")
    assert balance(conn, ben) == 1000000 + 4800000
    assert balance(conn, maria) == 200000
    assert suspense_balance(conn) == 0
    assert entries_sum(conn) == 0
    assert case["events"][-1]["action"] == "release"
    assert case["events"][-1]["analyst"] == "Andrea"


def test_reject_returns_the_money_to_the_sender(conn, accounts, analysts, held_case):
    maria, ben = accounts
    andrea, _ = analysts
    case = cases.act(conn, held_case, andrea, "reject", "Sender confirms they did not make this transfer.")

    assert (case["status"], case["transfer_status"]) == ("rejected", "rejected")
    assert balance(conn, maria) == 5000000
    assert balance(conn, ben) == 1000000
    assert suspense_balance(conn) == 0
    assert entries_sum(conn) == 0


def test_hold_keeps_the_case_open_and_logs_the_note(conn, analysts, held_case):
    andrea, _ = analysts
    case = cases.act(conn, held_case, andrea, "hold", "Waiting for the sender to call back.")
    assert (case["status"], case["transfer_status"]) == ("open", "held")
    assert case["events"][-1]["note"] == "Waiting for the sender to call back."
    assert suspense_balance(conn) == 4800000


def test_escalated_case_can_only_be_decided_by_a_senior(conn, accounts, analysts, held_case):
    _, ben = accounts
    andrea, sofia = analysts
    assert cases.act(conn, held_case, andrea, "escalate", "Pattern matches a known scam, needs a senior.")["status"] == "escalated"

    for action in ("release", "reject"):
        with pytest.raises(cases.NotAllowed):
            cases.act(conn, held_case, andrea, action, "Trying anyway.")
    assert balance(conn, ben) == 1000000  # nothing moved

    with pytest.raises(cases.CaseClosed):
        cases.act(conn, held_case, sofia, "escalate", "Already escalated.")
    # An analyst can still add a note to an escalated case.
    cases.act(conn, held_case, andrea, "hold", "Sender sent a screenshot of the chat.")
    assert cases.act(conn, held_case, sofia, "release", "Reviewed, genuine.")["status"] == "released"


def test_an_analyst_cannot_decide_a_case_someone_else_escalated(conn, accounts, analysts, held_case):
    """Safeguard: fails if the role check is removed. Here the second-person rule would let Andrea through."""
    andrea, sofia = analysts
    cases.act(conn, held_case, sofia, "escalate", "Second look, please.")
    for action in ("release", "reject"):
        with pytest.raises(cases.NotAllowed):
            cases.act(conn, held_case, andrea, action, "Trying anyway.")


def test_closed_case_cannot_be_acted_on_again(conn, accounts, analysts, held_case):
    _, ben = accounts
    andrea, sofia = analysts
    cases.act(conn, held_case, andrea, "release", "Genuine.")
    for action in cases.ACTIONS:
        with pytest.raises(cases.CaseClosed):
            cases.act(conn, held_case, sofia, action, "Too late.")
    assert balance(conn, ben) == 5800000


def test_two_analysts_releasing_at_once_pay_the_receiver_once(conn, accounts, analysts, held_case):
    """Safeguard: fails if the FOR UPDATE on the case row is removed."""
    _, ben = accounts
    andrea, _ = analysts
    results = in_threads(8, lambda c, i: cases.act(c, held_case, andrea, "release", "Genuine."))
    assert sum(1 for r in results if isinstance(r, cases.CaseClosed)) == 7
    assert balance(conn, ben) == 5800000
    assert suspense_balance(conn) == 0


def test_every_action_needs_a_note_and_a_known_analyst(conn, analysts, held_case):
    andrea, _ = analysts
    with pytest.raises(cases.CaseError):
        cases.act(conn, held_case, andrea, "release", "   ")
    with pytest.raises(cases.NotAllowed):
        cases.act(conn, held_case, 999999, "release", "Who am I?")
    with pytest.raises(cases.CaseNotFound):
        cases.act(conn, 999999, andrea, "release", "No such case.")
    assert len(cases.detail(conn, held_case)["events"]) == 1


def test_audit_log_is_append_only(conn, analysts, held_case):
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("UPDATE case_events SET note = 'rewritten'")
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("DELETE FROM case_events")


def test_api_case_queue(conn, analysts, held_case):
    as_andrea = bearer(ANDREA_TOKEN)
    assert client.get("/me", headers=as_andrea).json() == {"id": analysts[0], "name": "Andrea", "role": "analyst"}
    assert [a["role"] for a in client.get("/analysts", headers=as_andrea).json()] == ["analyst", "analyst", "senior"]  # the first is the demo visitor
    assert [c["id"] for c in client.get("/cases?status=open", headers=as_andrea).json()] == [held_case]
    assert client.get("/cases?status=released", headers=as_andrea).json() == []
    assert client.get("/cases?status=nonsense", headers=as_andrea).status_code == 422
    assert client.get("/cases/999999", headers=as_andrea).status_code == 404
    assert client.get("/cases/99999999999999999999999", headers=as_andrea).status_code == 422  # too big for the database, refused cleanly

    url = f"/cases/{held_case}/actions"
    assert client.post(url, json={"action": "release", "note": "x"}).status_code == 401  # no token
    assert client.post(url, json={"action": "delete", "note": "x"}, headers=bearer(ANDREA_TOKEN)).status_code == 422
    assert client.post(url, json={"action": "release", "note": ""}, headers=bearer(ANDREA_TOKEN)).status_code == 422
    assert client.post(url, json={"action": "release", "note": "x" * 2001}, headers=bearer(ANDREA_TOKEN)).status_code == 422
    assert client.post(url, json={"action": "escalate", "note": "Needs a senior."}, headers=bearer(ANDREA_TOKEN)).json()["status"] == "escalated"
    assert client.post(url, json={"action": "release", "note": "ok"}, headers=bearer(ANDREA_TOKEN)).status_code == 403

    released = client.post(url, json={"action": "release", "note": "Reviewed."}, headers=bearer(SOFIA_TOKEN))
    assert released.status_code == 200
    assert [e["action"] for e in released.json()["events"]] == ["open", "escalate", "release"]
    assert client.post(url, json={"action": "reject", "note": "Again."}, headers=bearer(SOFIA_TOKEN)).status_code == 409


def test_queue_lists_unresolved_oldest_first_then_resolved_newest_first(conn, accounts, analysts, held_case):
    from uuid import uuid4

    from app import ledger

    maria, ben = accounts
    andrea, _ = analysts
    ids = [held_case]
    for _ in range(3):
        conn.execute("UPDATE accounts SET balance_centavos = 5000000 WHERE id = %s", (maria,))
        t = ledger.transfer(conn, uuid4(), maria, ben, 4800000)
        ids.append(conn.execute("SELECT id FROM cases WHERE transfer_id = %s", (t["id"],)).fetchone()[0])
    a, b, c, d = ids  # ages in days: a 1, b 4, c 3, d 2
    for case_id, days in zip(ids, (1, 4, 3, 2)):
        conn.execute("UPDATE cases SET created_at = now() - make_interval(days => %s) WHERE id = %s", (days, case_id))
    cases.act(conn, c, andrea, "release", "Genuine.")  # resolved, so it moves behind the unresolved ones
    cases.act(conn, d, andrea, "escalate", "Needs a senior.")  # escalated is still unresolved

    assert [x["id"] for x in cases.find(conn)] == [b, d, a, c]
