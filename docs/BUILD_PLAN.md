# Build plan

How Bantay gets from a schema to a working, documented system. Each step is one branch and one pull request, merged when CI is green. Requirements (R1–R10) are in `SPEC.md`. All steps but the last are done.

## Phases 1–3 steps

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

**Idempotency lives in the database.** After locking, the transfer row is inserted with `ON CONFLICT (idempotency_key) DO NOTHING`. If nothing was inserted, the key was already used and the original transfer is returned. The same key with different details is refused (409). A transfer that fails rolls back its key too, so a retry can succeed later. (Changed in Phase 4 step 3: a refusal for insufficient funds is saved with its key.)

**Fraud rules run inside the transfer transaction.** They read the sender's recent history while the sender row is locked, so two simultaneous transfers cannot both slip under a velocity rule. Any rule that fires holds the transfer. Five rules: velocity, amount near the limit, rolling sum, new-account burst, rapid in-and-out.

**Analyst roles.** Two roles: `analyst` and `senior`. Either can release, reject, escalate or add a note on an open case. Once a case is escalated, only a senior can release or reject it. Analysts are identified by an `X-Analyst-Id` header; there are no passwords because logins are out of scope for a synthetic demo. (Replaced in Phase 4 step 7 by hashed demo tokens.)

**History is append-only.** Ledger entries and case events cannot be updated or deleted; a database trigger refuses it.

**Language model: summary only.** A language model never touches money movement or the hold/release decision. Its only job is drafting a case summary for the analyst from facts already in the database. It is off by default and falls back to a fixed template.

## Deployment

Live at https://bantay-rosy.vercel.app since 2026-12-25; `docs/DEPLOY.md` describes the hosting. Locally: `docker compose up`.

## Phase 4 and review fixes (decided 2026-11-22)

Steps 2–7 must be merged by Jan 3. Steps 9–13 may run past it. Every new safeguard gets a test in `tests/test_safeguards.py` that fails without it.

| # | Step | Covers | Done when |
| --- | --- | --- | --- |
| 1 | Record the decisions | Docs | `SPEC.md`, `DECISIONS.md` and this plan describe Phase 4 |
| 2 | Funding account + `ledger.fund()` | R1 | Opening balances come from a system `funding` account in pieces of at most ₱50,000, skipping fraud checks; the seed backdates them; fraud facts ignore system senders; a test checks all entries sum to exactly zero and every balance equals the sum of its entries |
| 3 | Saved refusals | R2, R5 | An insufficient-funds refusal is saved as `refused` with no entries; a retry with the same key gets the same refusal; refused attempts count toward velocity and the reason says so |
| 4 | Rolling sum rule | R5 | Five transfers of ₱44,999 within 10 minutes: the 3rd is held; refused transfers don't count |
| 5 | Second person on escalated cases | R6 | The analyst who escalated a case cannot release or reject it; open cases still need only one analyst |
| 6 | Case aging | R6 | The queue lists oldest first with each case's age; nothing is decided automatically |
| 7 | Analyst tokens | R6 | One demo token per analyst, stored hashed in `analysts`, sent as `Authorization: Bearer`; bad token gets 401; `X-Analyst-Id` is gone; web sign-in form keeps the token in sessionStorage; plain demo tokens listed in `.env.example` and the README |
| 8 | Threat model | Quality bar | `docs/THREAT_MODEL.md` lists attackers, what each can do, which safeguard and test stops them, and what is not defended |
| 9 | Scenario generator + `bantay_train` | R8 | A generator sends labelled normal and fraud scenarios through the real `ledger.transfer` into a separate `bantay_train` database |
| 10 | Feature SQL, training, model file | R8 | Six features come from the same SQL the API uses; an offline scikit-learn script (dev-only) trains logistic regression and writes a versioned coefficients JSON to the repo |
| 11 | Shadow scores | R8 | Each transfer is scored after commit in its own transaction into an append-only `scores` table (score, top 3 factors, model version); a scoring failure never fails the transfer; the case page shows the factors |
| 12 | Supervisor dashboard | R7 | Seniors see fan-in receivers, mule chains A→B→C, held amounts by institution pair, and a read-only watchlist of completed high-score transfers |
| 13 | Model metrics in the README | R8 | Precision in the top 20 per day, recall, and frauds ranked high that no rule fired on, measured on held-out scenario variants; no accuracy figure |

**ML score stays in shadow mode.** It ranks and explains but never holds a transfer; the rules make the decision. Serving is plain Python reading the coefficients file, so scikit-learn is never a runtime dependency.

## Phase 5: completion (decided 2026-12-22)

| # | Step | Covers | Done when |
| --- | --- | --- | --- |
| 14 | Sign-in on every endpoint | N3 | Everything except the health check answers 401 without a token |
| 15 | Zero-sum in the database | R1 | A transfer whose entries do not balance cannot be committed |
| 16 | Account lookup and transfer search | R9 | An analyst can see what a person normally does before deciding |
| 17 | Threat model fixes | N3, N4 | The gaps found while writing it are closed or listed |
| 18 | New interface | N9 | Every screen redesigned, with pages for accounts and transfers |
| 19 | Full documentation | All | One document per stage, indexed in [README.md](README.md) |

## Phase 6: a demo anyone can try (decided 2026-12-23)

| # | Step | Covers | Done when |
| --- | --- | --- | --- |
| 20 | Scam demo | R10 | A stranger can fall for the text and decide the case, on their own copy, without signing in |
| 21 | A wallet with Bantay inside it | R10 | A stranger can send any amount, see every step the ledger took, decide what is held and try four attacks. Replaces the page from step 20 |
| 22 | Put it online | R10 | The wallet has a public address and its data resets every day |

Set aside: customer logins, notifications, disputes, exported reports. The reasons are in [SYSTEM_ANALYSIS.md](SYSTEM_ANALYSIS.md#6-scope).
