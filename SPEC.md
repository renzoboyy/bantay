# Bantay spec

One-page spec. Approved 2026-11-12, updated 2026-11-22 with the Phase 4 decisions and 2026-12-22 with account lookup (R9).

## Purpose

Bantay is a simulated instant-transfer system, similar to InstaPay, that moves money correctly and flags transfers that look like fraud for a human analyst to review. It is a portfolio project built on synthetic data only, with no affiliation with or branding from BSP, InstaPay or any bank.

I'm building it as a strong portfolio piece in cybersecurity and fraud detection, and as a learning project: I should be able to explain and defend every part of it.

## The core flow

Maria sends ₱5,000 to Ben.

1. Maria's app sends a transfer request with an idempotency key.
2. Bantay checks the request: valid accounts, amount above ₱0 and at most ₱50,000, enough balance. A transfer refused for lack of funds is saved as `refused`, with no ledger entries.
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
| R5 | Flag suspicious transfers with plain-language reasons (rules first, including a 10-minute rolling sum) | 2, 4 |
| R6 | Case queue: signed-in analysts review, hold, release or escalate, oldest first, with a full audit log | 2–4 |
| R7 | Supervisor dashboard for seniors: fan-in receivers, mule chains, held amounts by institution pair, watchlist | 4 |
| R8 | ML score with top-factor explanations, in shadow mode (it never holds a transfer) | 4 |
| R9 | Look up an account's balance, transfers and cases, and search transfers by person, status, amount and date | 5 |
| R10 | A public wallet without sign-in: a visitor sends money on their own copy of the data, sees each step the ledger took, decides what is held, and can try four attacks | 6 |

## Rules and assumptions

- Currency is PHP only. Money is stored as whole centavos (₱5,000.00 = 500000), never as decimals with rounding errors.
- All accounts, people and transfers are generated. No real data.
- A transfer is final once completed. Refunds are new transfers, not edits to old ones.
- Opening balances come through the ledger from a system `funding` account, in pieces of at most ₱50,000, so every centavo has entries behind it. Funding skips the fraud rules, and fraud facts ignore transfers sent from system accounts.
- A refusal after the idempotency key is claimed (insufficient funds) is saved with status `refused`. A retry with the same key gets the same refusal; only a new manual send (a new key) can try again. Refused attempts count toward velocity, and the reason text says so.
- Rolling sum rule: a transfer is held when the sender's total over the last 10 minutes, including this one, is ₱100,000 or more. Completed and held transfers count; refused ones do not.
- A wallet visitor gets accounts of their own on the real ledger, up to 100 transfers and 20 attacks. They cannot type anything that is stored, because the audit log cannot be edited.
- The steps shown for a transfer are noted by the ledger while it runs. The page replays them slowly and shows the real time beside them.
- The published analyst tokens are created only in a local database. A hosted one gets private tokens, or none that anyone knows.
- "Institutions" are simulated banks and e-wallets inside Bantay. There is no connection to real ones.

## Out of scope

Each item is cut because it's either impossible without a real bank partner or adds work without demonstrating anything new about instant-transfer fraud.

- Real bank or InstaPay connections
- User sign-up, logins and passwords for account holders (analysts sign in with a fixed demo token, see below)
- PESONet-style batch transfers
- Fees, foreign currency, interest

## Quality bar

- Automated tests for R1–R4, including a concurrency test for R3
- CI runs the tests on every push
- A stranger can run it locally from the README
- Every safeguard has a test in `tests/test_safeguards.py` (or the case tests) that fails without it

## Answered questions

- Stored balance or calculated? Stored on the account row so it can be locked, and a test checks it always equals the sum of the account's entries.
- Analyst permission levels? Yes, two: any analyst can act on an open case, only a senior can release or reject an escalated one. The release or reject of an escalated case must come from someone other than the analyst who escalated it. An open case can still be decided by one analyst.
- How do analysts sign in? One fixed demo token per analyst, stored hashed in `analysts` and sent as `Authorization: Bearer`. A bad token gets a 401. The plain tokens are public synthetic credentials, listed in `.env.example` and the README. The web UI has a sign-in form and keeps the token in sessionStorage.
- Do old cases age out? No. The queue shows the oldest case first with its age, and nothing is released or rejected automatically.
- How does the ML score (R8) work? Logistic regression on six features: amount, sends in the last 10 minutes, out/in ratio, first time paying this receiver, the receiver's distinct senders in the last hour, and cross-institution. It is scored right after the transfer commits, in its own transaction, into an append-only `scores` table (transfer, score, top three factors, model version). A scoring failure never fails the transfer. It is trained offline on generated scenarios and judged by precision in the top 20 per day, recall, and frauds it ranked high that no rule caught. No accuracy figure, because on rare fraud it says nothing.
- What happens to the money while a transfer is held? It sits in a suspense account until an analyst releases or rejects it. See `docs/BUILD_PLAN.md`.
