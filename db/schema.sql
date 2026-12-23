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
    -- 'funding' is where all money enters Bantay: opening balances are transfers out of it.
    kind             TEXT NOT NULL DEFAULT 'customer' CHECK (kind IN ('customer', 'suspense', 'funding')),
    -- Cached balance: lets Phase 2 lock this row during a transfer.
    -- Must always equal the sum of this account's ledger_entries.
    balance_centavos BIGINT NOT NULL DEFAULT 0,
    -- Last line of defense against overdrafts, even if app code is wrong.
    -- The funding account is the one exception: its negative balance is all the money ever put into Bantay.
    CHECK (balance_centavos >= 0 OR kind = 'funding'),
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
    -- refused: not enough balance; saved with its key so a retry gets the same answer. It has no entries.
    status          TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed', 'held', 'rejected', 'refused')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (from_account_id <> to_account_id)
);

-- Entries come in balanced pairs (−amount one account, +amount another); every transfer's entries sum to 0.
-- A completed transfer has one pair. A held one has a pair into suspense, then a second pair out of it.
-- The trigger zero_sum, below, refuses to commit anything else.
CREATE TABLE ledger_entries (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id     BIGINT NOT NULL REFERENCES transfers(id),
    account_id      BIGINT NOT NULL REFERENCES accounts(id),
    amount_centavos BIGINT NOT NULL CHECK (amount_centavos <> 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ON ledger_entries (account_id);
CREATE INDEX ON ledger_entries (transfer_id);

-- Exactly one suspense account and one funding account.
CREATE UNIQUE INDEX one_suspense_account ON accounts (kind) WHERE kind = 'suspense';
CREATE UNIQUE INDEX one_funding_account ON accounts (kind) WHERE kind = 'funding';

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

-- People who review held transfers. A senior can do everything an analyst can, plus decide escalated cases.
CREATE TABLE analysts (
    id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('analyst', 'senior')),
    -- SHA-256 hex of the bearer token. Tokens are long and random, so a fast hash is enough; slow password hashing is for low-entropy human passwords.
    token_hash TEXT NOT NULL UNIQUE
);

-- One case per held transfer. released: money delivered. rejected: money returned to the sender.
CREATE TABLE cases (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id BIGINT NOT NULL UNIQUE REFERENCES transfers(id),
    status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'escalated', 'released', 'rejected')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ON cases (status);

-- The audit log: every action on a case, who took it and why. analyst_id is NULL for the system.
CREATE TABLE case_events (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    case_id    BIGINT NOT NULL REFERENCES cases(id),
    analyst_id BIGINT REFERENCES analysts(id),
    action     TEXT NOT NULL CHECK (action IN ('open', 'hold', 'escalate', 'release', 'reject')),
    note       TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ON case_events (case_id);

-- The fraud score (R8), shadow mode: shown and ranked, never used to hold a transfer.
-- One row per transfer per model version; a new model adds rows, it never rewrites what an older one said.
CREATE TABLE scores (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id   BIGINT NOT NULL REFERENCES transfers(id),
    model_version TEXT NOT NULL,
    score         REAL NOT NULL CHECK (score >= 0 AND score <= 1),
    factors       JSONB NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (transfer_id, model_version)
);

CREATE INDEX ON scores (score DESC);

-- One row per visitor to the wallet (R10). The id is their only key to it.
CREATE TABLE demo_visits (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX ON demo_visits (created_at);

-- The accounts a visitor may reach. me: their wallet. attack: a fresh account to try an attack from.
-- payer: sent a mule account its money.
CREATE TABLE demo_accounts (
    account_id BIGINT PRIMARY KEY REFERENCES accounts(id),
    visit_id   UUID NOT NULL REFERENCES demo_visits(id),
    role       TEXT NOT NULL CHECK (role IN ('me', 'attack', 'payer', 'contact', 'scammer'))
);

CREATE INDEX ON demo_accounts (visit_id);

-- Who the audit log names when a visitor to the wallet decides. No token hashes to 'none', so nobody can sign in as them.
INSERT INTO analysts (name, role, token_hash) VALUES ('Wallet visitor', 'analyst', 'none');

-- History is never edited or deleted, even by a bug or a careless query. Corrections are new rows.
CREATE FUNCTION forbid_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
END
$$ LANGUAGE plpgsql;

CREATE TRIGGER ledger_entries_append_only BEFORE UPDATE OR DELETE ON ledger_entries
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER case_events_append_only BEFORE UPDATE OR DELETE ON case_events
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER fraud_flags_append_only BEFORE UPDATE OR DELETE ON fraud_flags
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER scores_append_only BEFORE UPDATE OR DELETE ON scores
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
-- TRUNCATE skips row triggers, so it needs its own.
CREATE TRIGGER ledger_entries_no_truncate BEFORE TRUNCATE ON ledger_entries
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE TRIGGER case_events_no_truncate BEFORE TRUNCATE ON case_events
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE TRIGGER fraud_flags_no_truncate BEFORE TRUNCATE ON fraud_flags
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();
CREATE TRIGGER scores_no_truncate BEFORE TRUNCATE ON scores
    FOR EACH STATEMENT EXECUTE FUNCTION forbid_change();

-- Double-entry, enforced at commit: a transfer whose entries do not sum to zero cannot be saved, whoever writes it.
-- Deferred, because a pair may be written one row at a time and is only expected to balance once both are in.
CREATE FUNCTION check_zero_sum() RETURNS trigger AS $$
BEGIN
    IF (SELECT sum(amount_centavos) FROM ledger_entries WHERE transfer_id = NEW.transfer_id) <> 0 THEN
        RAISE EXCEPTION 'entries of transfer % do not sum to zero', NEW.transfer_id USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER zero_sum AFTER INSERT ON ledger_entries
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_zero_sum();

INSERT INTO institutions (name, kind) VALUES ('Bantay', 'system');
INSERT INTO accounts (institution_id, holder_name, kind)
    SELECT id, 'Held funds', 'suspense' FROM institutions WHERE kind = 'system';
INSERT INTO accounts (institution_id, holder_name, kind)
    SELECT id, 'Funding', 'funding' FROM institutions WHERE kind = 'system';
