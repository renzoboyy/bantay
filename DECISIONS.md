# Decisions log

3-4 lines per session: what was built, why, and what was rejected.

## 2026-11-12
- Named the project Bantay (Filipino for "guard/watch") and created the repo.
- Using Docker Compose for Postgres so there is no local Postgres install to manage.
- Wrote the glossary (InstaPay, PESONet, idempotency, double-entry) and checked it against sources. Biggest correction: an idempotency key belongs to the user's manual send, not to matching transfer details, so two identical transfers on purpose are two transfers.
- Switched to a review-first workflow: most code is generated, and I review the plan and reasoning before it's written. Rejected hand-typing everything because it would be too slow for the Jan 3 target.
- Ledger schema: four tables (institutions, accounts, transfers, ledger_entries). Each account stores its balance so Phase 2 can lock the row and stop double-spending; a test will check it always equals the sum of its entries. Rejected calculating balances only from entries (slower, and you can't lock a sum).
- Plain SQL with psycopg instead of an ORM, so transactions, locking and constraints stay visible. Zero-sum is enforced in code and tests for now, not by a DB trigger.
- Switched to branch + pull request for every step, with CI running the tests on each PR, and I review and merge. This matches how teams work with AI agents now: implementation is generated, and humans own the spec, the review and the merge.
- Break test: without `CHECK (balance_centavos >= 0)`, Postgres happily saved an account at −₱100. With it, the insert was rejected and nothing was saved.

## 2026-11-15
- Built Phases 1 to 3 in one long session: transfer function, idempotency, locking, limit, fraud rules, case queue, audit log, web UI, Docker stack and docs. Phase 4 (ML score, supervisor dashboard) stays for January.
- Changed the workflow to merge on green CI without a manual review. I steer by the goal for each step and check understanding in the weekly explain-back.
- Lock first, then claim the idempotency key. The first version did it the other way round and deadlocked under the concurrency test: the insert's foreign keys take a weaker lock on the account rows, and two transfers upgrading from it at once block each other.
- Held money goes to a suspense account instead of staying with the sender. Rejected holding without moving money, because the sender could spend it while the case is open and a release could then fail.
- Fraud rules run inside the transfer transaction, under the sender's lock. Rejected a background job after commit (a fast second transfer could get out first) and a weighted score (that is what the Phase 4 ML score is for; rules stay explainable).
- Two analyst roles. Any analyst can act on an open case; only a senior can release or reject an escalated one. No real logins: the analyst comes from a header, which is fine for synthetic data and marked as a shortcut.
- Ledger entries and the audit log are append-only by database trigger, so even a careless query cannot rewrite history.
- A language model is allowed in exactly one place: drafting a case summary for the analyst, off by default, with a template fallback. Rejected using one for scoring or decisions: not repeatable, not explainable enough, and it can be steered by text that fraudsters control.
- Deployment stays local for now. Rejected Azure for the moment because it costs money; the deploy guide describes a free route instead.

## 2026-11-22
- Went through a four-round design review of Phases 1–3 and Phase 4. The goal is now explicit: a strong portfolio piece in cybersecurity and fraud detection, and something I can defend line by line. The live link moves to after Jan 3.
- Closed the gaps the review found: refusals after the key is claimed are saved, so a retry can't probe for funds; a 10-minute rolling sum stops splitting ₱200,000 into ₱44,999 pieces; opening balances come through the ledger from a `funding` account so the whole ledger sums to zero; an escalated case needs a second person; analysts sign in with hashed demo tokens instead of a header. Rejected auto-releasing old cases (it rewards waiting out the analyst).
- The ML score runs in shadow mode: it ranks transfers and explains its top factors but never holds anything, because rules stay the explainable decision. Logistic regression served in plain Python from a committed coefficients file. Rejected a bigger model and an accuracy figure (meaningless when fraud is rare); I'll report top-20 precision, recall, and frauds no rule caught.
- The supervisor dashboard is for seniors only, with no new role. I'm writing the threat model myself.
