import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import cases, summary
from app.main import app
from tests.conftest import ANDREA_TOKEN, bearer

client = TestClient(app)


def fake_sdk(monkeypatch, text="A drafted summary.", stop_reason="end_turn", error=None):
    """Stand in for the anthropic package so no test ever calls the real API. Returns the list of calls made."""
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        if error:
            raise error
        return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)])

    sdk = SimpleNamespace(Anthropic=lambda **_: SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create))))
    monkeypatch.setitem(sys.modules, "anthropic", sdk)
    return calls


def test_template_summary_states_the_facts(conn, analysts, held_case):
    andrea, _ = analysts
    text = summary.template(cases.detail(conn, held_case))
    assert "Maria (Sample Bank) sent ₱48,000.00 to Ben (Sample Bank)" in text
    assert "within 10% of the ₱50,000" in text
    assert "open and the money is waiting in suspense" in text
    assert "Last action" not in text  # only the automatic event so far

    text = summary.template(cases.act(conn, held_case, andrea, "reject", "Sender denies it."))
    assert "rejected and the money was returned to the sender" in text
    assert 'reject by Andrea, who noted: "Sender denies it."' in text


def test_model_is_off_by_default(conn, held_case, monkeypatch):
    calls = fake_sdk(monkeypatch)
    monkeypatch.delenv("BANTAY_LLM_SUMMARY", raising=False)
    assert summary.summarize(cases.detail(conn, held_case))["source"] == "template"
    assert calls == []


def test_model_drafts_when_switched_on_and_sees_only_case_facts(conn, held_case, monkeypatch):
    calls = fake_sdk(monkeypatch)
    monkeypatch.setenv("BANTAY_LLM_SUMMARY", "1")
    assert summary.summarize(cases.detail(conn, held_case)) == {"text": "A drafted summary.", "source": "model"}
    sent = calls[0]["messages"][0]["content"]
    assert "₱48,000.00" in sent and "Maria" in sent
    assert "account_id" not in sent and "idempotency" not in sent


def test_any_model_failure_falls_back_to_the_template(conn, held_case, monkeypatch):
    monkeypatch.setenv("BANTAY_LLM_SUMMARY", "1")
    case = cases.detail(conn, held_case)
    fake_sdk(monkeypatch, error=RuntimeError("no key, timeout, anything"))
    assert summary.summarize(case)["source"] == "template"
    fake_sdk(monkeypatch, stop_reason="refusal")
    assert summary.summarize(case)["source"] == "template"
    fake_sdk(monkeypatch, text="   ")
    assert summary.summarize(case)["source"] == "template"


def test_api_summary(conn, analysts, held_case, monkeypatch):
    monkeypatch.delenv("BANTAY_LLM_SUMMARY", raising=False)
    body = client.get(f"/cases/{held_case}/summary", headers=bearer(ANDREA_TOKEN)).json()
    assert body["source"] == "template" and "Maria" in body["text"]
    assert client.get("/cases/999999/summary", headers=bearer(ANDREA_TOKEN)).status_code == 404
