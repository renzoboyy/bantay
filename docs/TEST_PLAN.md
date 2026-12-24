# Test plan and results

## Approach

Most of the risk in Bantay is in money moving at the same moment, so most tests run against a real PostgreSQL database and not a stand-in. A stand-in would have no locks to test.

| Level | What | Tool |
| --- | --- | --- |
| Database | Constraints and triggers, by writing to the tables directly | pytest |
| Function | Transfers, rules, cases, score, lookup | pytest |
| Concurrency | Many threads, each with its own connection | pytest |
| API | Status codes, sign-in, roles | pytest with FastAPI's test client |
| Web logic | Turning typed amounts into centavos | Node's test runner |
| Web build | Types and production build | `next build` |
| Screens | Each screen by hand | A browser, desktop and phone size |

The API tests use their own database, `bantay_test`. They never touch the data you see in the app.

## How to run them

```bash
docker compose up -d db
pytest
```

```bash
cd web && npm test && npm run build
```

GitHub Actions runs both on every pull request, and `main` only accepts a change when the API tests pass.

## Results

On December 24, 2026:

| Suite | File | Tests |
| --- | --- | --- |
| Database rules | `tests/test_schema.py` | 7 passed |
| Transfers | `tests/test_transfer.py` | 6 passed |
| Safeguards | `tests/test_safeguards.py` | 29 passed |
| Fraud rules | `tests/test_fraud.py` | 13 passed |
| Cases and audit log | `tests/test_cases.py` | 12 passed |
| Accounts and search | `tests/test_lookup.py` | 7 passed |
| Dashboard | `tests/test_dashboard.py` | 7 passed |
| Fraud score | `tests/test_score.py` | 8 passed |
| Training data | `tests/test_generate.py` | 1 passed |
| Case summary | `tests/test_summary.py` | 5 passed |
| Public wallet | `tests/test_wallet.py` | 18 passed |
| Daily reset | `tests/test_reset.py` | 7 passed |
| **All API tests** | | **120 passed, 0 failed** |
| Web logic | `web/lib/api.test.ts`, `web/lib/steps.test.ts` | 11 passed |
| Web build | | Succeeded |

## Do the tests notice?

A passing test proves little if it would pass anyway. So each safeguard below was removed in a copy of the code, one at a time, and its test was run against the damaged copy.

| Safeguard removed | Test | Result |
| --- | --- | --- |
| Row lock on accounts | `test_concurrent_transfers_cannot_overdraw` | Failed, as it should |
| Fixed order of locks | `test_opposite_transfers_do_not_deadlock` | Failed, as it should |
| Balance check | `test_insufficient_funds_is_saved_as_refused_and_moves_no_money` | Failed, as it should |
| Handling of a repeated key | `test_same_key_pays_once_and_returns_original` | Failed, as it should |
| Comparison of details for a reused key | `test_same_key_with_different_details_is_refused` | Failed, as it should |
| Keeping a refusal under its key | `test_refused_send_stays_refused_on_retry` | Failed, as it should |
| Zero-sum trigger | `test_database_refuses_entries_that_do_not_sum_to_zero` | Failed, as it should |
| Append-only triggers | `test_history_cannot_be_edited_deleted_or_emptied` | Failed, as it should |
| Rolling sum rule | `test_splitting_under_the_near_limit_threshold_is_held` | Failed, as it should |
| Lock on the case | `test_two_analysts_releasing_at_once_pay_the_receiver_once` | Failed, as it should |
| Second person on an escalation | `test_escalating_analyst_cannot_decide_their_own_escalation` | Failed, as it should |
| Senior role on an escalation | `test_an_analyst_cannot_decide_a_case_someone_else_escalated` | Failed, as it should |
| Sign-in on one endpoint | `test_missing_or_wrong_token_gets_401` | Failed, as it should |
| Owner check on a wallet's accounts | `test_a_visitor_cannot_reach_anyone_elses_money_or_cases` | Failed, as it should |
| Owner check on a wallet's cases | `test_a_visitor_cannot_reach_anyone_elses_money_or_cases` | Failed, as it should |
| Row lock, seen from the wallet | `test_twenty_at_once_never_overspends` | Failed, as it should |
| Cap on new wallets | `test_new_visits_are_capped` | Failed, as it should |
| Cap on a wallet's transfers | `test_transfers_and_attacks_are_capped_per_visit` | Failed, as it should |
| Private tokens on a hosted database | `test_published_tokens_do_not_work_on_a_hosted_database` | Failed, as it should |

**One was missed the first time.** With the senior check removed, the existing test still passed: its analyst had also escalated the case, so the second-person rule stopped them instead. The code was right, but nothing was guarding it. The test in the table was added for that.

## Speed

Measured on an Apple M5 laptop with PostgreSQL in Docker, calling the transfer function directly. The time includes locks, fraud rules and commit, but not HTTP or scoring.

| Connections at once | Transfers per second | Median | 95th percentile |
| --- | --- | --- | --- |
| 1 | 558 | 1.7 ms | 2.3 ms |
| 8 | 1,863 | 4.1 ms | 5.3 ms |

After 6,500 transfers, all entries summed to exactly zero and all 2,000 balances matched their entries. With that much data, a name search took 3.6 ms and an account page 2.7 ms.

This is one short run on one laptop, among 2,000 accounts. It shows the locking is cheap when transfers touch different accounts. It says nothing about millions of rows or a busy network.

## Manual checks

Done on 2026-12-22 in a Chromium browser, against the production build and the seed data.

| Check | Result |
| --- | --- |
| Every screen at 1440 px wide, and the case page at 1024 px | Nothing cut off or overlapping |
| Queue, case, transfer search and send money at 375 px wide | The page does not scroll sideways, and amounts stay in view |
| Light and dark | Both follow the system setting |
| Wrong token | Refused with a message |
| An action without a note | Refused, and the cursor moves to the note |
| Reject a case | The window shows the money back with the sender, the case leaves the queue, and the entries shown add up to ₱0.00 |
| Send ₱48,000, then retry the same request | Held with its reasons. The retry gives the same transfer number and moves nothing |
| Patterns, signed in as an analyst | Not in the menu, and the address says only a senior can see it |
| A case that does not exist | Says so, with a way back |
| Tab key | The focused control has a visible outline |
| A reply lost after the server saved the transfer, then Send again | The same transfer number comes back. No second payment |
| Release a case at 375 px wide | Focus moves to the amount, and the window is in view as the money moves |

## Not tested

- Screens have no automated tests. They are checked by hand.
- The optional language model is tested with a stand-in, never the real service.
- Loss of power in the middle of a commit is left to PostgreSQL's own guarantees.
- Behaviour with a very large amount of data.
