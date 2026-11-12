-- Bantay ledger schema. Money is always whole centavos (₱1.00 = 100).

CREATE TABLE institutions (
    id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('bank', 'ewallet'))
);

CREATE TABLE accounts (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    institution_id   BIGINT NOT NULL REFERENCES institutions(id),
    holder_name      TEXT NOT NULL,
    -- Cached balance: lets Phase 2 lock this row during a transfer.
    -- Must always equal the sum of this account's ledger_entries.
    balance_centavos BIGINT NOT NULL DEFAULT 0,
    -- Last line of defense against overdrafts, even if app code is wrong.
    CHECK (balance_centavos >= 0),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE transfers (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- Created by the app on each manual send; retries reuse it.
    idempotency_key UUID NOT NULL UNIQUE,
    from_account_id BIGINT NOT NULL REFERENCES accounts(id),
    to_account_id   BIGINT NOT NULL REFERENCES accounts(id),
    -- ₱50,000 per-transfer limit = 5,000,000 centavos.
    amount_centavos BIGINT NOT NULL CHECK (amount_centavos > 0 AND amount_centavos <= 5000000),
    status          TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed', 'held')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (from_account_id <> to_account_id)
);

-- Two rows per transfer (−amount sender, +amount receiver); every transfer's entries sum to 0.
-- shortcut: zero-sum is enforced by the transfer code and a test, not the DB; add a constraint trigger in Phase 2 if needed.
CREATE TABLE ledger_entries (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id     BIGINT NOT NULL REFERENCES transfers(id),
    account_id      BIGINT NOT NULL REFERENCES accounts(id),
    amount_centavos BIGINT NOT NULL CHECK (amount_centavos <> 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ON ledger_entries (account_id);
CREATE INDEX ON ledger_entries (transfer_id);
