# Threat model

What could go wrong on purpose, what stops it, and what does not. Bantay holds no real money or data, so this treats it as if it did. The last section says what a real deployment would still need.

## 1. What is worth protecting

| Asset | Harm if it fails |
| --- | --- |
| Correct balances | Money created, lost or spent twice |
| The hold on suspicious money | A scam pays out |
| The audit log | Nobody can be held to a decision |
| Analyst identity | Decisions made in someone else's name |
| Account and transfer data | Privacy, and a map for the next scam |

## 2. Trust boundaries

Data crossing a dashed box is not trusted until it has been checked on the other side.

```mermaid
flowchart LR
    subgraph T0["Untrusted: anyone's browser or script"]
        W["Web UI"]
        S["Any other client"]
    end
    subgraph T1["Trusted code"]
        A["API<br/>token check, role check, input limits"]
    end
    subgraph T2["Trusted store"]
        D[("PostgreSQL<br/>constraints, locks, triggers")]
    end
    subgraph T3["Outside party, off by default"]
        M["Language model provider"]
    end

    W -- "1 HTTP + token" --> A
    S -- "1 HTTP + token" --> A
    A -- "2 SQL with parameters" --> D
    A -. "3 case facts out, text back" .-> M

    style T0 stroke-dasharray: 5 5
    style T1 stroke-dasharray: 5 5
    style T2 stroke-dasharray: 5 5
    style T3 stroke-dasharray: 5 5
```

The web UI is on the untrusted side. It hides buttons a person may not use, but only as a courtesy. The API decides.

## 3. Who might attack

| Attacker | Has | Wants |
| --- | --- | --- |
| Scammer with a taken-over account | A customer's access | To move the money out before anyone looks |
| Mule | Their own account | To pass stolen money along unnoticed |
| Outsider | Network access to the API | To read data or act without a token |
| Dishonest analyst | A valid analyst token | To release a hold for a friend, or hide having done it |
| Careless operator | Database access | Nothing, but can damage records by accident |

## 4. Threats to moving money

| # | Threat | What stops it | Proved by |
| --- | --- | --- | --- |
| T1 | Repeat a request to be paid twice | Unique idempotency key, claimed inside the transaction | `test_same_key_at_the_same_time_pays_once` |
| T2 | Reuse a key with a changed amount | Details are compared, and the request is refused | `test_same_key_with_different_details_is_refused` |
| T3 | Send many transfers at once to overspend | Row lock before the balance check, plus a database constraint | `test_concurrent_transfers_cannot_overdraw`, `test_negative_balance_is_rejected` |
| T4 | Freeze the system with opposing transfers | Locks always taken in the same order | `test_opposite_transfers_do_not_deadlock` |
| T5 | Send a negative amount to pull money in | Range check in code and in the database | `test_amount_outside_limit_is_rejected` |
| T6 | Create money through a bug or a second program | The zero-sum trigger refuses it at commit | `test_database_refuses_entries_that_do_not_sum_to_zero` |
| T7 | Have a refused send go through later without the user knowing | The refusal is stored under its key | `test_refused_send_stays_refused_on_retry` |

## 5. Threats to fraud detection

| # | Threat | What stops it | Proved by |
| --- | --- | --- | --- |
| F1 | Drain an account in many small sends | Velocity rule; refused attempts count too | `test_velocity_holds_the_sixth_quick_transfer`, `test_refused_attempts_count_toward_velocity` |
| F2 | Stay just under the amount threshold | Rolling sum over 10 minutes | `test_splitting_under_the_near_limit_threshold_is_held` |
| F3 | Race two sends past a rule | Rules run while the sender is locked | Same lock as T3 |
| F4 | Pass money straight on | Rapid in-and-out rule; mule chains on the dashboard | `test_rapid_in_and_out_is_held`, `test_mule_chain_at_90_percent` |
| F5 | Spend held money again | It has already left the sender, for suspense | `test_held_transfer_parks_money_in_suspense` |
| F6 | Break the score so that it lets something through | The score has no part in holding or releasing | `test_a_scoring_failure_never_fails_the_transfer` |
| F7 | Hide an instruction for the language model in a note | It is off by default, only drafts text, and nothing acts on that text | `test_model_is_off_by_default` |

**Not stopped:** a patient scammer. Sending under ₱45,000 at a slow pace from an old account trips no rule. The thresholds are also public in this repository. The score and the watchlist may surface such a transfer afterwards, but it will have completed.

## 6. Threats from people with access

| # | Threat | What stops it | Proved by |
| --- | --- | --- | --- |
| P1 | Act without signing in | Every endpoint but the health check and the wallet needs a token | `test_missing_or_wrong_token_gets_401`, which reads the list of endpoints from the API itself |
| P2 | Claim to be someone else | Identity comes only from the token | `test_an_analysts_token_cannot_act_as_the_senior` |
| P3 | Decide an escalated case as an analyst | Role check | `test_escalated_case_can_only_be_decided_by_a_senior` |
| P4 | Escalate a case, then approve it oneself | The escalating person is excluded | `test_escalating_analyst_cannot_decide_their_own_escalation` |
| P5 | Release the same case twice | Case lock, then a status check | `test_two_analysts_releasing_at_once_pay_the_receiver_once` |
| P6 | Edit, delete or empty the records | Triggers on the ledger, audit log, fraud reasons and scores | `test_history_cannot_be_edited_deleted_or_emptied` |
| P7 | Steal tokens from the database | Only SHA-256 hashes of long random tokens are stored | `analysts` holds no token column |
| P8 | Inject SQL through a search | Every value is a query parameter | `test_search_filters` |
| P9 | Use the wallet to reach someone else's money or case | Every account and case is checked against the visit, whose id is random | `test_a_visitor_cannot_reach_anyone_elses_money_or_cases`, `test_visitors_at_the_same_time_never_meet`, `test_an_unknown_visit_reaches_nothing` |
| P10 | Write something offensive in the audit log through the wallet | The server writes the note | `test_a_visitor_can_only_release_or_reject_and_never_write_text` |
| P11 | Fill the database through the wallet | A cap on new visits, and on transfers and attacks in each | `test_new_visits_are_capped`, `test_transfers_and_attacks_are_capped_per_visit` |
| P12 | Sign in to a hosted copy with a published token | The seed creates those only in a local database | `test_published_tokens_do_not_work_on_a_hosted_database` |

**Not stopped:**

- **One analyst can release an open case alone.** The note and the audit log make it visible, not impossible. Only escalated cases need a second person.
- **An analyst can send as any customer.** The Send money screen stands in for a banking app, and a transfer does not record who pressed the button. An analyst could send from any account and release the hold themselves. A real system would keep the two completely apart.
- **One person can use up the wallet's daily visits.** The cap is shared by everyone. It protects the database and not the other visitors.
- **The database owner can remove the triggers.** The API connects as the owner. A real system would give it a role that can only insert and read history.

## 7. What writing this changed

| Gap found | Fix |
| --- | --- |
| Postgres, with a public password, was reachable from the local network | Ports are published on `127.0.0.1` only |
| `TRUNCATE` skipped the append-only triggers | It now has its own |
| Recorded fraud reasons could be edited | `fraud_flags` is append-only |
| Containers ran as root | They run as an unprivileged user |

## 8. Accepted for a demo, required for real use

| Gap | Why it is acceptable here | What real use needs |
| --- | --- | --- |
| Demo tokens are published | The data is invented | An identity provider, expiry, revocation, a second factor |
| One secret can erase all data | It guards the daily reset, the data is invented, and the endpoint is closed until the secret is set | No such endpoint |
| No limit on requests or sign-in attempts | Only reachable from this machine | Rate limits, lockout, alerts |
| No encryption in transit | Traffic never leaves the machine | TLS everywhere, including to the database |
| Token kept in the browser tab's storage | Forgotten when the tab closes | A cookie that scripts cannot read, plus a content security policy |
| Database owner used by the API | One person runs everything | A separate role with the least rights |
| Reading data is not logged | No real person is in it | A log of who looked at which account |
| Case facts can go to an outside provider, if switched on | Invented data, and off by default | A legal basis and an agreement, or a model run in-house |
