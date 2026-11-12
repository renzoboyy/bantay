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
