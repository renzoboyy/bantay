# Requirements

What Bantay must do, what "done" means for each point, and where to find the proof. The reasons behind them are in [SYSTEM_ANALYSIS.md](SYSTEM_ANALYSIS.md). Test names are in [`tests/`](../tests).

## Functional requirements

| # | Requirement | Code | Status |
| --- | --- | --- | --- |
| R1 | Double-entry: every transfer's entries sum to zero | `ledger.py`, `schema.sql` | Done |
| R2 | Never pay twice: the same idempotency key returns the original result | `ledger.py` | Done |
| R3 | Never overdraw, even with many transfers at the same time | `ledger.py`, `schema.sql` | Done |
| R4 | Refuse transfers above ₱50,000 or at or below ₱0 | `ledger.py`, `schema.sql` | Done |
| R5 | Hold suspicious transfers, with plain-language reasons | `fraud.py` | Done |
| R6 | Case queue: review, hold, release, reject, escalate, with a full audit log | `cases.py` | Done |
| R7 | Dashboard for seniors, across institutions | `dashboard.py` | Done |
| R8 | Fraud score with its top factors, advisory only | `score.py`, `scripts/train.py` | Done |
| R9 | Look up any account's history, and search transfers | `lookup.py` | Done |
| R10 | A public wallet where a visitor sends money, sees each step, decides what is held and tries four attacks | `demo.py` | Done |

### R1 Double-entry

| Accepted when | Proved by |
| --- | --- |
| A completed transfer writes two entries, one negative and one positive | `test_transfer_moves_money_with_two_balanced_entries` |
| All entries sum to zero, also while money is held and after a decision | `test_held_transfer_parks_money_in_suspense`, `test_release_delivers_the_money`, `test_reject_returns_the_money_to_the_sender` |
| The database itself refuses a transfer that does not balance | `test_database_refuses_entries_that_do_not_sum_to_zero` |
| A stored balance equals the sum of the account's entries | `test_stored_balance_equals_sum_of_entries`, `test_seed_data_is_consistent` |
| Opening balances come through the ledger too | `test_funding_comes_through_the_ledger_in_pieces` |
| Entries cannot be changed, deleted or emptied | `test_history_cannot_be_edited_deleted_or_emptied` |

### R2 Idempotency

| Accepted when | Proved by |
| --- | --- |
| The same key again returns the original and moves nothing | `test_same_key_pays_once_and_returns_original` |
| The same key many times at once creates one transfer | `test_same_key_at_the_same_time_pays_once` |
| The same key with different details is refused | `test_same_key_with_different_details_is_refused` |
| A refusal for lack of funds is saved, and a retry gets the same refusal | `test_refused_send_stays_refused_on_retry`, `test_insufficient_funds_is_saved_as_refused_and_moves_no_money` |
| Retrying a held transfer does not hold more money | `test_retrying_a_held_transfer_returns_it_without_holding_more` |

### R3 No overdraft

| Accepted when | Proved by |
| --- | --- |
| 20 simultaneous transfers of ₱1,000 from ₱10,000: exactly 10 succeed and the balance ends at ₱0 | `test_concurrent_transfers_cannot_overdraw` |
| Opposite transfers between two accounts never deadlock | `test_opposite_transfers_do_not_deadlock` |
| Even a direct database write cannot store a negative balance | `test_negative_balance_is_rejected` |

### R4 Amount limit

| Accepted when | Proved by |
| --- | --- |
| ₱0, negative amounts and anything above ₱50,000 are refused and not saved | `test_amount_outside_limit_is_rejected` |
| Exactly ₱50,000 is accepted | `test_exactly_the_limit_is_accepted` |
| Sending to the same account is refused | `test_sending_to_yourself_is_rejected` |

### R5 Fraud rules

| Accepted when | Proved by |
| --- | --- |
| An ordinary transfer is left alone | `test_normal_transfer_is_not_flagged` |
| Velocity: the sixth send within 10 minutes is held | `test_velocity_holds_the_sixth_quick_transfer`, `test_old_transfers_do_not_count_toward_velocity`, `test_refused_attempts_count_toward_velocity` |
| Near limit: ₱45,000 or more is held | `test_held_transfer_parks_money_in_suspense` |
| Rolling sum: ₱100,000 or more within 10 minutes is held | `test_splitting_under_the_near_limit_threshold_is_held`, `test_refused_sends_do_not_count_toward_the_rolling_sum` |
| New account: a large amount from a new account is held | `test_new_account_sending_a_large_amount_is_held` |
| Rapid in-and-out: money passed straight on is held | `test_rapid_in_and_out_is_held`, `test_opening_balance_is_not_money_passed_along` |
| Several rules can fire together, each with its own reason | `test_several_rules_can_fire_together`, `test_api_shows_status_and_reasons` |

### R6 Cases and audit log

| Accepted when | Proved by |
| --- | --- |
| Every held transfer opens one case, with a first log entry | `test_held_transfer_opens_a_case_with_a_system_event` |
| Release delivers, reject returns, hold and escalate move nothing | `test_release_delivers_the_money`, `test_reject_returns_the_money_to_the_sender`, `test_hold_keeps_the_case_open_and_logs_the_note` |
| Only a senior decides an escalated case | `test_escalated_case_can_only_be_decided_by_a_senior`, `test_an_analyst_cannot_decide_a_case_someone_else_escalated` |
| The person who escalated it cannot decide it | `test_escalating_analyst_cannot_decide_their_own_escalation` |
| A closed case cannot be acted on, even by two people at once | `test_closed_case_cannot_be_acted_on_again`, `test_two_analysts_releasing_at_once_pay_the_receiver_once` |
| Every action needs a note and a known analyst | `test_every_action_needs_a_note_and_a_known_analyst` |
| The queue shows unresolved cases first, oldest first | `test_queue_lists_unresolved_oldest_first_then_resolved_newest_first` |
| A case has a summary that works without a language model | `test_template_summary_states_the_facts`, `test_any_model_failure_falls_back_to_the_template` |

### R7 Dashboard

| Accepted when | Proved by |
| --- | --- |
| Only a senior can open it | `test_needs_a_senior` |
| It lists receivers paid by five or more people within the hour | `test_fan_in` |
| It lists money received and passed straight on | `test_mule_chain_at_90_percent`, `test_no_mule_chain_at_50_percent`, `test_sending_more_than_arrived_or_tiny_amounts_is_not_a_chain` |
| It totals held money by pair of institutions | `test_held_by_institution_pair` |
| It lists completed transfers with a high score | `test_watchlist_has_scored_completed_transfers_only` |

### R8 Fraud score

| Accepted when | Proved by |
| --- | --- |
| Each transfer is scored after it commits | `test_a_transfer_is_scored_after_it_commits` |
| A scoring failure never affects the transfer | `test_a_scoring_failure_never_fails_the_transfer` |
| The score names what raised it | `test_predict_explains_with_the_factors_that_raised_the_score` |
| It uses only what was known at the time of the transfer | `test_features_are_as_of_the_moment_of_the_transfer` |
| Its quality is reported honestly | [README](../README.md#the-fraud-score-and-how-good-it-is) |

### R9 Lookup

| Accepted when | Proved by |
| --- | --- |
| An account shows its balance, cases and every transfer | `test_account_shows_balance_cases_and_every_transfer` |
| Transfers can be searched by person, status, amount and date | `test_search_filters`, `test_search_dates_are_manila_days` |
| Results are newest first and come in pages | `test_search_lists_customer_transfers_newest_first`, `test_search_pages` |
| System accounts are not shown as customers | `test_system_and_unknown_accounts_are_404` |

### R10 Public wallet

| Accepted when | Proved by |
| --- | --- |
| An ordinary transfer goes through and shows every step | `test_an_ordinary_transfer_goes_through_and_shows_every_step` |
| The steps stop where the ledger stopped | `test_the_steps_stop_where_the_ledger_stopped` |
| The scam transfer is held, and rejecting it returns the money | `test_the_scam_is_held_and_rejecting_returns_the_money` |
| Releasing it really delivers the money | `test_releasing_really_delivers_the_money` |
| Each attack fails | `test_a_retry_after_a_lost_reply_is_charged_once`, `test_splitting_is_caught_by_the_total`, `test_passing_money_straight_on_is_held_every_time`, `test_twenty_at_once_never_overspends` |
| A visitor reaches only their own accounts and cases | `test_a_visitor_cannot_reach_anyone_elses_money_or_cases`, `test_visitors_at_the_same_time_never_meet` |
| A visitor cannot store their own words | `test_a_visitor_can_only_release_or_reject_and_never_write_text` |
| Visits, transfers and attacks are capped | `test_new_visits_are_capped`, `test_transfers_and_attacks_are_capped_per_visit` |
| A daily reset clears every visitor's data, and visitors never get an error from it | `test_a_reset_closes_old_wallets_and_new_ones_work`, `test_visitors_during_a_reset_never_get_an_error` |
| Only the schedule can reset, and a failed reset keeps the data | `test_only_the_schedule_can_reset`, `test_a_reset_that_fails_keeps_the_data` |
| The code shown on the page is the real code | `web/lib/steps.test.ts` |

## Non-functional requirements

| # | Requirement | Measure | Evidence |
| --- | --- | --- | --- |
| N1 | Correct under load | No overdraft, double payment or deadlock with simultaneous requests | R2 and R3 tests |
| N2 | Fast enough | A transfer takes under 50 ms at the 95th percentile with 8 connections | 5.3 ms, see [TEST_PLAN.md](TEST_PLAN.md#speed) |
| N3 | Secure by default | Every endpoint except the health check and the wallet needs a token or, for the reset, a secret | `test_missing_or_wrong_token_gets_401`, [THREAT_MODEL.md](THREAT_MODEL.md) |
| N4 | Accountable | Each decision has a name, a time and a note, and cannot be edited | `test_history_cannot_be_edited_deleted_or_emptied` |
| N5 | Explainable | Each hold has a reason a person can read | R5 tests |
| N6 | Easy to run | One command, with only Docker installed | [README](../README.md#run-it) |
| N7 | Tested | Every safeguard has a test that fails without it; tests run on every pull request | [TEST_PLAN.md](TEST_PLAN.md#do-the-tests-notice) |
| N8 | Private | Invented data only | `scripts/seed.py` |
| N9 | Usable | Works on a desktop and a phone, by keyboard, in light and dark | Checked by hand on each screen. The list is in [TEST_PLAN.md](TEST_PLAN.md#manual-checks) |
