from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from app import ledger
from app.db import get_conn

app = FastAPI(title="Bantay", description="A simulated instant-transfer ledger with fraud monitoring. Synthetic data only.")


class TransferRequest(BaseModel):
    idempotency_key: UUID
    from_account_id: int
    to_account_id: int
    amount_centavos: int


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
