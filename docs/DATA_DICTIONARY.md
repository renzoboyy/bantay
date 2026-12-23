# Data dictionary

The source is [`db/schema.sql`](../db/schema.sql). PostgreSQL 16. Nine tables.

**Conventions.** Money is whole centavos in `BIGINT` (₱1.00 = 100). Times are `TIMESTAMPTZ`. Every `id` is a generated `BIGINT` primary key. Columns are required unless marked optional. The diagram is in [ARCHITECTURE.md](ARCHITECTURE.md#data-model).

## institutions

The simulated banks and e-wallets, plus Bantay itself.

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | BIGINT | | Primary key |
| `name` | TEXT | Display name | Unique |
| `kind` | TEXT | What sort of institution it is | `bank`, `ewallet` or `system` |

## accounts

Where money sits. A customer's account, or one of Bantay's own two.

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | BIGINT | | Primary key |
| `institution_id` | BIGINT | Where the account is held | → `institutions` |
| `holder_name` | TEXT | Invented name | |
| `kind` | TEXT | `customer`; `suspense` holds money awaiting a decision; `funding` is where all money enters | Default `customer`. Exactly one `suspense` and one `funding` |
| `balance_centavos` | BIGINT | Current balance, kept equal to the sum of the account's entries | At least 0, except `funding`. Default 0 |
| `created_at` | TIMESTAMPTZ | When it was opened. Used by the new-account rule | Default now |

The `funding` balance is negative: its size is all the money ever put into Bantay.

## transfers

One row for each send, including those refused for lack of funds.

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | BIGINT | | Primary key |
| `idempotency_key` | UUID | Made by the app for each manual send and reused by its retries | Unique |
| `from_account_id` | BIGINT | Sender | → `accounts`, differs from the receiver |
| `to_account_id` | BIGINT | Intended receiver, even while the money is held | → `accounts` |
| `amount_centavos` | BIGINT | Amount | 1 to 5,000,000 |
| `status` | TEXT | See below | Default `completed` |
| `created_at` | TIMESTAMPTZ | When it was sent | Default now |

| Status | Where the money is | Entries |
| --- | --- | --- |
| `completed` | With the receiver | 2, or 4 if it was held first |
| `held` | In suspense | 2 |
| `rejected` | Back with the sender | 4 |
| `refused` | Never moved: the balance was too low | 0 |

## ledger_entries

Every movement of money, in balanced pairs. **Append-only.**

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | BIGINT | | Primary key |
| `transfer_id` | BIGINT | The transfer this belongs to | → `transfers`. A transfer's entries must sum to zero at commit |
| `account_id` | BIGINT | The account affected | → `accounts` |
| `amount_centavos` | BIGINT | Negative leaves the account, positive arrives | Not 0 |
| `created_at` | TIMESTAMPTZ | | Default now |

## fraud_flags

Why a transfer was held: one row per rule that fired. **Append-only.**

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | BIGINT | | Primary key |
| `transfer_id` | BIGINT | | → `transfers` |
| `rule` | TEXT | `velocity`, `near_limit`, `rolling_sum`, `new_account` or `rapid_in_out` | |
| `reason` | TEXT | The sentence the analyst reads | |
| `created_at` | TIMESTAMPTZ | | Default now |

## analysts

People who can sign in.

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | BIGINT | | Primary key |
| `name` | TEXT | Display name | Unique |
| `role` | TEXT | A senior can do everything an analyst can, and decide escalated cases | `analyst` or `senior` |
| `token_hash` | TEXT | SHA-256 of the sign-in token. The token itself is not stored | Unique |

## cases

One case for each held transfer.

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | BIGINT | | Primary key |
| `transfer_id` | BIGINT | The held transfer | → `transfers`, unique |
| `status` | TEXT | `open`, `escalated`, `released` or `rejected` | Default `open` |
| `created_at` | TIMESTAMPTZ | When it was held. The queue is ordered by this | Default now |
| `updated_at` | TIMESTAMPTZ | Last change of status | Default now |

## case_events

The audit log. **Append-only.**

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | BIGINT | | Primary key |
| `case_id` | BIGINT | | → `cases` |
| `analyst_id` | BIGINT | Who acted. Empty when it was Bantay itself | → `analysts`, optional |
| `action` | TEXT | `open`, `hold`, `escalate`, `release` or `reject` | |
| `note` | TEXT | Why | Required, up to 2,000 characters through the API |
| `created_at` | TIMESTAMPTZ | | Default now |

## scores

The advisory fraud score. **Append-only.** A new model adds rows and does not replace old ones.

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | BIGINT | | Primary key |
| `transfer_id` | BIGINT | | → `transfers`, unique together with `model_version` |
| `model_version` | TEXT | Which model produced it | |
| `score` | REAL | How much it resembles the fraud in the training data | 0 to 1 |
| `factors` | JSONB | Up to three things that raised it: `feature`, `text`, `push` | |
| `created_at` | TIMESTAMPTZ | | Default now |

## demo_visits

One row for each visitor to the wallet.

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `id` | UUID | The visitor's only key to their wallet | Primary key, random |
| `created_at` | TIMESTAMPTZ | Used to cap new visits | Default now |

## demo_accounts

Which accounts a visitor may reach. The analyst's account list leaves these out.

| Column | Type | Meaning | Rules |
| --- | --- | --- | --- |
| `account_id` | BIGINT | The account | Primary key, → `accounts` |
| `visit_id` | UUID | Whose copy it belongs to | → `demo_visits` |
| `role` | TEXT | `me` and `attack` can send; `contact` and `scammer` can receive; `payer` sent a mule account its money | One of the five |

## Indexes

Beyond primary keys and unique constraints:

| Index on | Serves |
| --- | --- |
| `transfers (from_account_id, created_at)` | Fraud rules, account page |
| `transfers (to_account_id, created_at)` | In-and-out rule, fan-in, account page |
| `ledger_entries (account_id)`, `(transfer_id)` | Balance checks, the zero-sum trigger, the case page |
| `fraud_flags (transfer_id)`, `case_events (case_id)` | The case page |
| `cases (status)` | The queue |
| `scores (score DESC)` | The watchlist |

## Triggers

| Trigger | On | Effect |
| --- | --- | --- |
| `zero_sum` | `ledger_entries` | At commit, refuses a transfer whose entries do not sum to zero |
| `*_append_only` | `ledger_entries`, `case_events`, `fraud_flags`, `scores` | Refuses `UPDATE` and `DELETE` |
| `*_no_truncate` | the same four | Refuses `TRUNCATE`, which skips row triggers |

## A separate table for training

`scripts/generate.py` builds its own database, `bantay_train`, with one extra table, `scenario_labels`: `transfer_id`, `scenario`, `is_fraud` and `split`. It never exists in the running system.
