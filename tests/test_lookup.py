from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app import ledger, lookup
from app.main import app
from tests.conftest import ANDREA_TOKEN, bearer, fund_to

client = TestClient(app)


def search(**params):
    r = client.get("/transfers", params=params, headers=bearer(ANDREA_TOKEN))
    assert r.status_code == 200, r.text
    return [t["amount_centavos"] for t in r.json()["transfers"]]


@pytest.fixture
def history(conn, accounts, analysts):
    """Maria sends Ben ₱100, then ₱200, then ₱48,000, which is held. Ben sends ₱300 back."""
    maria, ben = accounts
    fund_to(conn, maria, 5000000)
    for sender, receiver, amount in [(maria, ben, 10000), (maria, ben, 20000), (maria, ben, 4800000), (ben, maria, 30000)]:
        ledger.transfer(conn, uuid4(), sender, receiver, amount)
    return maria, ben


def test_search_lists_customer_transfers_newest_first(history):
    assert search() == [30000, 4800000, 20000, 10000]  # the opening balances are left out


def test_search_filters(history):
    assert search(status="held") == [4800000]
    assert search(min_centavos=20000, max_centavos=30000) == [30000, 20000]
    assert search(name="mAr") == [30000, 4800000, 20000, 10000]
    assert search(name="nobody") == []
    assert search(name="%") == []  # a wildcard is an ordinary character


def test_search_dates_are_manila_days(conn, history):
    # 23:30 on Dec 1 in Manila is still 15:30 on Dec 1 in UTC; 00:30 on Dec 2 in Manila is Dec 1 in UTC.
    for amount, at in [(10000, "2026-12-01 23:30+08"), (20000, "2026-12-02 00:30+08")]:
        conn.execute("UPDATE transfers SET created_at = %s WHERE amount_centavos = %s", (at, amount))
    assert search(since="2026-12-01", until="2026-12-01") == [10000]
    assert search(since="2026-12-02", until="2026-12-02") == [20000]


def test_search_pages(conn, history, monkeypatch):
    maria, ben = history
    for _ in range(lookup.PAGE_SIZE):
        ledger.transfer(conn, uuid4(), ben, maria, 100)
    first, second = (lookup.transfers(conn, page=p) for p in (1, 2))
    assert len(first["transfers"]) == lookup.PAGE_SIZE and first["has_more"]
    assert len(second["transfers"]) == 4 and not second["has_more"]
    assert not {t["id"] for t in first["transfers"]} & {t["id"] for t in second["transfers"]}


def test_account_shows_balance_cases_and_every_transfer(history):
    maria, _ = history
    found = client.get(f"/accounts/{maria}", headers=bearer(ANDREA_TOKEN)).json()
    assert found["holder_name"] == "Maria"
    assert [c["transfer_status"] for c in found["cases"]] == ["held"]
    # The whole history is here, opening balance included, so it adds up to the balance shown.
    moved = sum(t["amount_centavos"] * (1 if t["receiver_id"] == maria else -1) for t in found["transfers"])
    assert moved == found["balance_centavos"]


def test_system_and_unknown_accounts_are_404(conn, history):
    suspense = ledger.suspense_id(conn.cursor(row_factory=dict_row))
    for account_id in (suspense, 999999):
        assert client.get(f"/accounts/{account_id}", headers=bearer(ANDREA_TOKEN)).status_code == 404


def test_a_case_shows_the_ledger_entries_behind_it(conn, history):
    case_id = conn.execute("SELECT id FROM cases").fetchone()[0]
    entries = client.get(f"/cases/{case_id}", headers=bearer(ANDREA_TOKEN)).json()["entries"]
    assert [(e["kind"], e["amount_centavos"]) for e in entries] == [("customer", -4800000), ("suspense", 4800000)]
