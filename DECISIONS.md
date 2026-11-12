# Decisions log

3-4 lines per session: what was built, why, and what was rejected.

## 2026-11-12
- Named the project Bantay (Filipino for "guard/watch") and created the repo.
- Using Docker Compose for Postgres so there is no local Postgres install to manage.
- Wrote the glossary (InstaPay, PESONet, idempotency, double-entry) and checked it against sources. Biggest correction: an idempotency key belongs to the user's manual send, not to matching transfer details, so two identical transfers on purpose are two transfers.
- Switched to a review-first workflow: most code is generated, and I review the plan and reasoning before it's written. Rejected hand-typing everything because it would be too slow for the Jan 3 target.
