# Build plan (Phases 1–3)

How Bantay gets from a schema to a working, documented system. Each step is one branch and one pull request, merged when CI is green. Requirements (R1–R8) are in `SPEC.md`. R7 (supervisor dashboard) and R8 (ML score) are Phase 4 and not part of this plan.

## Steps

| # | Step | Covers | Done when |
| --- | --- | --- | --- |
| 1 | FastAPI app + first transfer | R1 | `POST /transfers` posts two entries that sum to zero and both balances move |
| 2 | Idempotency, locking, limit | R2, R3, R4 | A retried key returns the original transfer; 20 concurrent transfers cannot overdraw; each safeguard has a test that fails without it |
| 3 | Fraud rules, holds, seed data | R5 | A suspicious transfer is held with plain-language reasons and its money is parked, not delivered |
| 4 | Case queue API + audit log | R6 | An analyst can release, reject, escalate or note a case; every action is logged; role rules are enforced |
| 5 | Web UI | R6 | The queue, a case page and a send-money page work in the browser |
| 6 | Optional case summary | R6 | A case has a plain-language summary; a language model drafts it only when switched on |
| 7 | Full stack + docs | Quality bar | `docker compose up` runs everything; a stranger can run it from the README |

## Design decisions made up front

**Held money goes to a suspense account.** A held transfer moves the money from the sender to a system "suspense" account. Release moves it on to the receiver; reject moves it back to the sender. Every one of those is a normal double-entry posting, so the zero-sum rule holds at every moment and the sender cannot spend held money twice. Rejected: holding with no ledger entries (the sender could spend the money while the case is open, so release could fail).

**Locking order.** A transfer first locks the account rows it touches with `SELECT ... FOR UPDATE` in ascending id order. Two transfers going opposite ways between the same pair then wait for each other instead of deadlocking. The lock comes before the transfer row is inserted: the insert's foreign keys take a weaker lock on the same account rows, and two transfers upgrading from it at the same time deadlock (found by the concurrency test).

**Idempotency lives in the database.** After locking, the transfer row is inserted with `ON CONFLICT (idempotency_key) DO NOTHING`. If nothing was inserted, the key was already used and the original transfer is returned. The same key with different details is refused (409). A transfer that fails rolls back its key too, so a retry can succeed later.

**Fraud rules run inside the transfer transaction.** They read the sender's recent history while the sender row is locked, so two simultaneous transfers cannot both slip under a velocity rule. Any rule that fires holds the transfer. Four rules: velocity, amount near the limit, new-account burst, rapid in-and-out.

**Analyst roles.** Two roles: `analyst` and `senior`. Either can release, reject, escalate or add a note on an open case. Once a case is escalated, only a senior can release or reject it. Analysts are identified by an `X-Analyst-Id` header; there are no passwords because logins are out of scope for a synthetic demo.

**History is append-only.** Ledger entries and case events cannot be updated or deleted; a database trigger refuses it.

**Language model: summary only.** A language model never touches money movement or the hold/release decision. Its only job is drafting a case summary for the analyst from facts already in the database. It is off by default and falls back to a fixed template.

## Deployment

Local only for now (`docker compose up`). `docs/DEPLOY.md` describes a free hosting route for later.
