-- Bantay ledger schema. Money is always whole centavos (₱1.00 = 100).

CREATE TABLE institutions (
    id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('bank', 'ewallet', 'system'))
);

CREATE TABLE accounts (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    institution_id   BIGINT NOT NULL REFERENCES institutions(id),
    holder_name      TEXT NOT NULL,
    -- 'suspense' is Bantay's own account where held money waits for an analyst.
    kind             TEXT NOT NULL DEFAULT 'customer' CHECK (kind IN ('customer', 'suspense')),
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
    -- completed: receiver has the money. held: money is in suspense. rejected: money went back to the sender.
    status          TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed', 'held', 'rejected')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (from_account_id <> to_account_id)
);

-- Entries come in balanced pairs (−amount one account, +amount another); every transfer's entries sum to 0.
-- A completed transfer has one pair. A held one has a pair into suspense, then a second pair out of it.
-- shortcut: zero-sum is enforced by the ledger code and a test, not the DB; add a constraint trigger if a second writer ever appears.
CREATE TABLE ledger_entries (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id     BIGINT NOT NULL REFERENCES transfers(id),
    account_id      BIGINT NOT NULL REFERENCES accounts(id),
    amount_centavos BIGINT NOT NULL CHECK (amount_centavos <> 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ON ledger_entries (account_id);
CREATE INDEX ON ledger_entries (transfer_id);

-- Exactly one suspense account.
CREATE UNIQUE INDEX one_suspense_account ON accounts (kind) WHERE kind = 'suspense';

-- Why a transfer was held: one row per fraud rule that fired, in plain language.
CREATE TABLE fraud_flags (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id BIGINT NOT NULL REFERENCES transfers(id),
    rule        TEXT NOT NULL,
    reason      TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ON fraud_flags (transfer_id);
CREATE INDEX ON transfers (from_account_id, created_at);
CREATE INDEX ON transfers (to_account_id, created_at);

-- History is never edited or deleted, even by a bug or a careless query. Corrections are new rows.
CREATE FUNCTION forbid_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER ledger_entries_append_only BEFORE UPDATE OR DELETE ON ledger_entries
    FOR EACH ROW EXECUTE FUNCTION forbid_change();

INSERT INTO institutions (name, kind) VALUES ('Bantay', 'system');
INSERT INTO accounts (institution_id, holder_name, kind)
    SELECT id, 'Held funds', 'suspense' FROM institutions WHERE kind = 'system';
