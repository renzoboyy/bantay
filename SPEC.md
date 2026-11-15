# Bantay spec

One-page spec. Approved 2026-11-12.

## Purpose

Bantay is a simulated instant-transfer system, similar to InstaPay, that moves money correctly and flags transfers that look like fraud for a human analyst to review. It is a portfolio project built on synthetic data only, with no affiliation with or branding from BSP, InstaPay or any bank.

## The core flow

Maria sends ₱5,000 to Ben.

1. Maria's app sends a transfer request with an idempotency key.
2. Bantay checks the request: valid accounts, amount above ₱0 and at most ₱50,000, enough balance.
3. Bantay records two ledger entries in one database transaction: Maria −₱5,000, Ben +₱5,000. Both are saved or neither is.
4. Fraud rules score the transfer. A normal transfer completes. A suspicious one is put on hold with a reason.
5. An analyst reviews held transfers and releases, holds or escalates them. Every action is logged.

## What Bantay must do

| # | Requirement | Phase |
| --- | --- | --- |
| R1 | Move money with double-entry: every transfer's entries sum to zero | 1 |
| R2 | Never pay twice: the same idempotency key returns the original result | 2 |
| R3 | Never overdraw, even with many transfers at the same time | 2 |
| R4 | Reject transfers above ₱50,000 or at or below ₱0 | 2 |
| R5 | Flag suspicious transfers with plain-language reasons (rules first) | 2 |
| R6 | Case queue: analysts review, hold, release or escalate, with a full audit log | 2–3 |
| R7 | Supervisor dashboard: anomaly patterns across institutions | 4 |
| R8 | ML score with top-factor explanations | 4 |

## Rules and assumptions

- Currency is PHP only. Money is stored as whole centavos (₱5,000.00 = 500000), never as decimals with rounding errors.
- All accounts, people and transfers are generated. No real data.
- A transfer is final once completed. Refunds are new transfers, not edits to old ones.
- "Institutions" are simulated banks and e-wallets inside Bantay. There is no connection to real ones.

## Out of scope

Each item is cut because it's either impossible without a real bank partner or adds work without demonstrating anything new about instant-transfer fraud.

- Real bank or InstaPay connections
- User sign-up, logins and passwords for account holders (analyst roles are in scope for R6)
- PESONet-style batch transfers
- Fees, foreign currency, interest

## Quality bar

- Automated tests for R1–R4, including a concurrency test for R3
- CI runs the tests on every push
- Deployed with a live link, and a stranger can run it locally from the README

## Answered questions

- Stored balance or calculated? Stored on the account row so it can be locked, and a test checks it always equals the sum of the account's entries.
- Analyst permission levels? Yes, two: any analyst can act on an open case, only a senior can release or reject an escalated one.
- What happens to the money while a transfer is held? It sits in a suspense account until an analyst releases or rejects it. See `docs/BUILD_PLAN.md`.
