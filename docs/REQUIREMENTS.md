# Requirements

Each requirement from `SPEC.md` with what "done" means and the tests that prove it. Run them with `pytest -v`.

## Status

| # | Requirement | Status |
| --- | --- | --- |
| R1 | Double-entry: every transfer's entries sum to zero | Done |
| R2 | Never pay twice: the same idempotency key returns the original result | Done |
| R3 | Never overdraw, even with many transfers at the same time | Done |
| R4 | Reject transfers above ₱50,000 or at or below ₱0 | Done |
| R5 | Flag suspicious transfers with plain-language reasons | Done (rules) |
| R6 | Case queue: review, hold, release, escalate, with a full audit log | Done |
| R7 | Supervisor dashboard across institutions | Phase 4 |
| R8 | ML score with top-factor explanations | Phase 4 |

## R1 Double-entry

**Accepted when**

- A completed transfer writes exactly two entries: −amount for the sender, +amount for the receiver.
- The sum of all ledger entries is zero at all times, including while transfers are held.
- An account's stored balance equals its opening balance plus the sum of its entries.
- Ledger entries cannot be updated or deleted.

**Proved by**

- `test_transfer.py::test_transfer_moves_money_with_two_balanced_entries`
- `test_transfer.py::test_stored_balance_equals_sum_of_entries`
- `test_fraud.py::test_held_transfer_parks_money_in_suspense` (zero-sum while held)
- `test_cases.py::test_release_delivers_the_money`, `test_reject_returns_the_money_to_the_sender` (zero-sum after four entries)
- `test_schema.py::test_ledger_entries_are_append_only`
- `test_fraud.py::test_seed_data_is_consistent`

## R2 Idempotency

**Accepted when**

- Sending the same key again returns the original transfer and moves no money.
- The same key sent many times at the same moment still creates one transfer.
- The same key with different details is refused (HTTP 409).
- A transfer that failed does not use up its key.

**Proved by** `test_safeguards.py`

- `test_same_key_pays_once_and_returns_original`
- `test_same_key_at_the_same_time_pays_once`
- `test_same_key_with_different_details_is_refused`
- `test_failed_transfer_does_not_use_up_the_key`
- `test_fraud.py::test_retrying_a_held_transfer_returns_it_without_holding_more`

## R3 No overdraft under concurrency

**Accepted when**

- 20 simultaneous transfers of ₱1,000 from an account holding ₱10,000: exactly 10 succeed, the other 10 are refused cleanly, the balance ends at exactly ₱0.
- Transfers in opposite directions between the same two accounts never deadlock.
- A negative balance cannot be stored even by a direct database write.

**Proved by**

- `test_safeguards.py::test_concurrent_transfers_cannot_overdraw` (fails without `FOR UPDATE`)
- `test_safeguards.py::test_opposite_transfers_do_not_deadlock` (fails without the fixed lock order)
- `test_transfer.py::test_insufficient_funds_saves_nothing` (fails without the balance check)
- `test_schema.py::test_negative_balance_is_rejected`

## R4 Amount limit

**Accepted when**

- ₱0, negative amounts and anything above ₱50,000 are refused (HTTP 422) and nothing is saved.
- Exactly ₱50,000 is accepted.
- Sending to the same account is refused.

**Proved by** `test_safeguards.py`

- `test_amount_outside_limit_is_rejected` (0, −100, 5,000,001 centavos)
- `test_exactly_the_limit_is_accepted`
- `test_sending_to_yourself_is_rejected`

## R5 Fraud flags with reasons

**Accepted when**

- Each of the four rules holds a transfer that matches it and leaves alone one that does not.
- A held transfer has status `held` and one plain-language reason per rule that fired.
- Held money leaves the sender, does not reach the receiver, and sits in suspense.
- Several rules can fire on one transfer.

**Proved by** `test_fraud.py`

- `test_normal_transfer_is_not_flagged`
- `test_held_transfer_parks_money_in_suspense`
- `test_velocity_holds_the_sixth_quick_transfer`, `test_old_transfers_do_not_count_toward_velocity`
- `test_new_account_sending_a_large_amount_is_held`
- `test_rapid_in_and_out_is_held`
- `test_several_rules_can_fire_together`
- `test_api_shows_status_and_reasons`

## R6 Case management and audit log

**Accepted when**

- Every held transfer opens exactly one case, with an automatic first log entry.
- Release delivers the money; reject returns it; hold and escalate move nothing.
- Once a case is escalated, only a senior can release or reject it.
- A closed case cannot be acted on again.
- Two analysts releasing the same case at once pay the receiver once.
- Every action needs a note and a known analyst; a refused action logs nothing.
- The audit log cannot be updated or deleted.
- The queue can be listed by status and each case shows its full history.

**Proved by** `test_cases.py`

- `test_held_transfer_opens_a_case_with_a_system_event`
- `test_release_delivers_the_money`, `test_reject_returns_the_money_to_the_sender`
- `test_hold_keeps_the_case_open_and_logs_the_note`
- `test_escalated_case_can_only_be_decided_by_a_senior`
- `test_closed_case_cannot_be_acted_on_again`
- `test_two_analysts_releasing_at_once_pay_the_receiver_once` (fails without the case row lock)
- `test_every_action_needs_a_note_and_a_known_analyst`
- `test_audit_log_is_append_only`
- `test_api_case_queue`

The case summary shown on the case page is covered by `test_summary.py`, including that the language model is off by default and that any failure falls back to the template.

## Quality bar

| Item from the spec | Status |
| --- | --- |
| Automated tests for R1–R4, including a concurrency test for R3 | Done: 44 tests |
| CI runs the tests on every push | Done: GitHub Actions, API tests plus web tests and build |
| A stranger can run it locally from the README | Done: `docker compose up --build` |
| Deployed with a live link | Not yet: see `docs/DEPLOY.md` |
