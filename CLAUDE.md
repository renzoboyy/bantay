# Bantay: rules for AI agents

Bantay is a simulated instant-transfer ledger with fraud monitoring. Read `SPEC.md` (requirements R1–R8), `docs/BUILD_PLAN.md` and `GLOSSARY.md` before changing code.

## Workflow
- Every change goes on a branch and a pull request. Never commit to `main`. Merge a pull request yourself once its `test` check is green.
- Put the plan (what, why, alternatives rejected) in the pull request description.
- One commit per concept. Keep PRs small.
- Every PR states its test results. CI must pass before merging.

## Code rules
- Money is always whole centavos in `BIGINT` (₱1.00 = 100). Never floats or decimals.
- Plain SQL with `psycopg`. No ORM: transactions, locking and constraints must stay visible.
- Let the database enforce what it can (CHECK, UNIQUE, foreign keys) instead of duplicating checks in Python.
- Ledger history is never edited or deleted. Corrections are new transfers.
- Comment only the why. Known limits get `# shortcut: <limit>, <when to upgrade>`.
- Synthetic data only. No real names of banks, BSP, InstaPay or real people's data.

## Docs
- Project docs (README, SPEC, GLOSSARY, DECISIONS) are written in the owner's voice. Never mention Claude or AI in them.

## Running locally
- `docker compose up -d` starts Postgres.
- `.\.venv\Scripts\activate` then `pytest` runs the tests against a separate `bantay_test` database.
