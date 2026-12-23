import hashlib
import logging
import os
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app import cases, dashboard, demo, ledger, lookup, score, summary
from app.db import get_conn

app = FastAPI(title="Bantay", description="A simulated instant-transfer ledger with fraud monitoring. Synthetic data only.")

# The web UI runs on another origin (port 3000), so the browser needs permission to call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ids in the URL must fit a Postgres BIGINT; anything else is a 422 here instead of a database error.
Id = Annotated[int, Path(ge=1, le=2**63 - 1)]


class TransferRequest(BaseModel):
    idempotency_key: UUID
    from_account_id: int
    to_account_id: int
    amount_centavos: int


class CaseAction(BaseModel):
    action: Literal["hold", "escalate", "release", "reject"]
    note: str = Field(max_length=2000)


class DemoDecision(BaseModel):
    action: Literal["release", "reject"]


# auto_error off: a missing token gets the same 401 and message as a wrong one, below.
Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False, description="A demo analyst token from the README."))]


def current_analyst(bearer: Bearer, conn=Depends(get_conn)):
    """The signed-in analyst, from `Authorization: Bearer <token>`. Missing or unknown token: 401."""
    if bearer:
        found = conn.execute(
            "SELECT id, name, role FROM analysts WHERE token_hash = %s", (hashlib.sha256(bearer.credentials.encode()).hexdigest(),)
        ).fetchone()
        if found:
            return found
    raise HTTPException(401, "Sign in with a valid analyst token.", headers={"WWW-Authenticate": "Bearer"})


Analyst = Annotated[dict, Depends(current_analyst)]


@app.get("/health")
def health(conn=Depends(get_conn)):
    conn.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/accounts")
def list_accounts(_: Analyst, conn=Depends(get_conn)):
    return conn.execute(
        "SELECT a.id, a.holder_name, a.balance_centavos, i.name AS institution"
        " FROM accounts a JOIN institutions i ON i.id = a.institution_id WHERE a.kind = 'customer' ORDER BY a.id"
    ).fetchall()


@app.get("/accounts/{account_id}")
def read_account(_: Analyst, account_id: Id, conn=Depends(get_conn)):
    found = lookup.account(conn, account_id)
    if found is None:
        raise HTTPException(404, "Account not found.")
    return found


Centavos = Annotated[int | None, Query(ge=0, le=ledger.LIMIT_CENTAVOS)]


@app.get("/transfers")
def search_transfers(
    _: Analyst,
    name: Annotated[str | None, Query(max_length=100, description="Part of the sender's or receiver's name.")] = None,
    status: Literal["completed", "held", "rejected", "refused"] | None = None,
    min_centavos: Centavos = None,
    max_centavos: Centavos = None,
    since: Annotated[date | None, Query(description="First day, Manila time.")] = None,
    until: Annotated[date | None, Query(description="Last day, Manila time, included.")] = None,
    account_id: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    conn=Depends(get_conn),
):
    return lookup.transfers(
        conn, account_id=account_id, name=name, status=status, min_centavos=min_centavos,
        max_centavos=max_centavos, since=since, until=until, page=page,
    )


@app.get("/transfers/{transfer_id}")
def read_transfer(_: Analyst, transfer_id: Id, conn=Depends(get_conn)):
    found = ledger.get_transfer(conn, transfer_id)
    if found is None:
        raise HTTPException(404, "Transfer not found.")
    return found


def record_score(conn, transfer_id):
    """Scored after the transfer has committed, in its own transaction: the score is shadow mode, so a broken
    model or a slow feature query must never fail, slow down or undo a payment."""
    try:
        score.record(conn, transfer_id)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).warning("Scoring transfer %s failed.", transfer_id, exc_info=True)


@app.post("/transfers", status_code=201)
def create_transfer(_: Analyst, req: TransferRequest, conn=Depends(get_conn)):
    try:
        t = ledger.transfer(conn, req.idempotency_key, req.from_account_id, req.to_account_id, req.amount_centavos)
    except ledger.AccountNotFound as e:
        raise HTTPException(404, str(e))
    except ledger.IdempotencyConflict as e:
        raise HTTPException(409, str(e))
    except ledger.TransferError as e:
        raise HTTPException(422, str(e))
    record_score(conn, t["id"])
    return t


@app.get("/me")
def me(analyst: Analyst):
    return analyst


@app.get("/dashboard")
def read_dashboard(analyst: Analyst, conn=Depends(get_conn)):
    if analyst["role"] != "senior":
        raise HTTPException(403, "Only a senior analyst can see the dashboard.")
    return dashboard.panels(conn)


@app.get("/analysts")
def list_analysts(_: Analyst, conn=Depends(get_conn)):
    return conn.execute("SELECT id, name, role FROM analysts ORDER BY id").fetchall()


@app.get("/cases")
def list_cases(_: Analyst, status: Literal["open", "escalated", "released", "rejected"] | None = None, conn=Depends(get_conn)):
    return cases.find(conn, status=status)


@app.get("/cases/{case_id}")
def read_case(_: Analyst, case_id: Id, conn=Depends(get_conn)):
    try:
        return cases.detail(conn, case_id)
    except cases.CaseNotFound as e:
        raise HTTPException(404, str(e))


@app.get("/cases/{case_id}/summary")
# shortcut: drafted again on every view, store it per case event if model cost or latency starts to matter
def read_case_summary(_: Analyst, case_id: Id, conn=Depends(get_conn)):
    try:
        return summary.summarize(cases.detail(conn, case_id))
    except cases.CaseNotFound as e:
        raise HTTPException(404, str(e))


@app.post("/cases/{case_id}/actions")
def act_on_case(analyst: Analyst, case_id: Id, body: CaseAction, conn=Depends(get_conn)):
    try:
        return cases.act(conn, case_id, analyst["id"], body.action, body.note)
    except cases.CaseNotFound as e:
        raise HTTPException(404, str(e))
    except cases.NotAllowed as e:
        raise HTTPException(403, str(e))
    except cases.CaseClosed as e:
        raise HTTPException(409, str(e))
    except cases.CaseError as e:
        raise HTTPException(422, str(e))


# The public demo (R10). No sign-in: the visit id is unguessable and reaches only that visitor's own accounts and case.


@app.post("/demo", status_code=201)
def start_demo(conn=Depends(get_conn)):
    try:
        return demo.start(conn)
    except demo.Busy as e:
        raise HTTPException(429, str(e))


def current_visit(visit_id: UUID, conn=Depends(get_conn)):
    found = demo.find(conn, visit_id)
    if found is None:
        raise HTTPException(404, "This demo has ended. Start a new one.")
    return found


Visit = Annotated[dict, Depends(current_visit)]


@app.post("/demo/{visit_id}/send")
def send_in_demo(visit: Visit, conn=Depends(get_conn)):
    record_score(conn, demo.send(conn, visit)["id"])
    return demo.state(conn, visit)


@app.post("/demo/{visit_id}/decide")
def decide_in_demo(visit: Visit, body: DemoDecision, conn=Depends(get_conn)):
    try:
        return demo.decide(conn, visit, body.action)
    except cases.CaseNotFound as e:
        raise HTTPException(404, str(e))
    except cases.NotAllowed as e:  # an analyst escalated it from the real queue
        raise HTTPException(403, str(e))
    except cases.CaseClosed:  # pressed again after a lost reply: show what was already decided
        return demo.state(conn, visit)
