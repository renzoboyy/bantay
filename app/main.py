from uuid import UUID

import os
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app import cases, ledger, summary
from app.db import get_conn

app = FastAPI(title="Bantay", description="A simulated instant-transfer ledger with fraud monitoring. Synthetic data only.")

# The web UI runs on another origin (port 3000), so the browser needs permission to call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


class TransferRequest(BaseModel):
    idempotency_key: UUID
    from_account_id: int
    to_account_id: int
    amount_centavos: int


class CaseAction(BaseModel):
    action: Literal["hold", "escalate", "release", "reject"]
    note: str


@app.get("/health")
def health(conn=Depends(get_conn)):
    conn.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/accounts")
def list_accounts(conn=Depends(get_conn)):
    return conn.execute(
        "SELECT a.id, a.holder_name, a.balance_centavos, i.name AS institution"
        " FROM accounts a JOIN institutions i ON i.id = a.institution_id WHERE a.kind = 'customer' ORDER BY a.id"
    ).fetchall()


@app.get("/transfers/{transfer_id}")
def read_transfer(transfer_id: int, conn=Depends(get_conn)):
    found = ledger.get_transfer(conn, transfer_id)
    if found is None:
        raise HTTPException(404, "Transfer not found.")
    return found


@app.post("/transfers", status_code=201)
def create_transfer(req: TransferRequest, conn=Depends(get_conn)):
    try:
        return ledger.transfer(conn, req.idempotency_key, req.from_account_id, req.to_account_id, req.amount_centavos)
    except ledger.AccountNotFound as e:
        raise HTTPException(404, str(e))
    except ledger.IdempotencyConflict as e:
        raise HTTPException(409, str(e))
    except ledger.TransferError as e:
        raise HTTPException(422, str(e))


@app.get("/analysts")
def list_analysts(conn=Depends(get_conn)):
    return conn.execute("SELECT id, name, role FROM analysts ORDER BY id").fetchall()


@app.get("/cases")
def list_cases(status: Literal["open", "escalated", "released", "rejected"] | None = None, conn=Depends(get_conn)):
    return cases.find(conn, status=status)


@app.get("/cases/{case_id}")
def read_case(case_id: int, conn=Depends(get_conn)):
    try:
        return cases.detail(conn, case_id)
    except cases.CaseNotFound as e:
        raise HTTPException(404, str(e))


@app.get("/cases/{case_id}/summary")
# shortcut: drafted again on every view, store it per case event if model cost or latency starts to matter
def read_case_summary(case_id: int, conn=Depends(get_conn)):
    try:
        return summary.summarize(cases.detail(conn, case_id))
    except cases.CaseNotFound as e:
        raise HTTPException(404, str(e))


@app.post("/cases/{case_id}/actions")
# shortcut: the analyst is whoever the header says, with no login; add real authentication before any non-demo use
def act_on_case(case_id: int, body: CaseAction, x_analyst_id: int = Header(), conn=Depends(get_conn)):
    try:
        return cases.act(conn, case_id, x_analyst_id, body.action, body.note)
    except cases.CaseNotFound as e:
        raise HTTPException(404, str(e))
    except cases.NotAllowed as e:
        raise HTTPException(403, str(e))
    except cases.CaseClosed as e:
        raise HTTPException(409, str(e))
    except cases.CaseError as e:
        raise HTTPException(422, str(e))
