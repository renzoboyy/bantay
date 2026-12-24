# API reference

Base address when run locally: `http://localhost:8000`. Requests and responses are JSON. The running API also describes itself at [`/docs`](http://localhost:8000/docs), where every endpoint can be tried after pressing **Authorize**.

## Signing in

Every endpoint except `GET /health`, `GET /reset` and the [wallet](#the-wallet) needs an analyst token:

```
Authorization: Bearer demo-andrea-token-0001
```

The demo tokens are in the [README](../README.md#run-it). The token decides who is acting. An id sent any other way is ignored.

## Conventions

- Amounts are whole centavos: `500000` is ₱5,000.00.
- Times are ISO 8601 with a time zone. Dates in filters are days in Manila.
- An error is `{"detail": "a sentence"}`. For a malformed request, `detail` is a list naming each invalid field.

| Code | Meaning |
| --- | --- |
| 401 | The token is missing or unknown |
| 403 | Signed in, but this person may not do this |
| 404 | No such account, transfer or case |
| 409 | Conflicts with what already happened: a key reused for a different transfer, or a closed case |
| 422 | Refused: an invalid field, an amount outside the limit, or not enough balance |

## Endpoints

| Method and path | Who | Does |
| --- | --- | --- |
| `GET /reset` | The host's daily schedule, with `CRON_SECRET` as its token | Replaces all data with fresh demo data. Closed when `CRON_SECRET` is not set |
| `GET /health` | Anyone | Answers `{"status": "ok"}` if the database is reachable |
| `GET /me` | Any analyst | Who the token belongs to |
| `GET /analysts` | Any analyst | Names and roles |
| `GET /accounts` | Any analyst | Every customer account with its balance |
| `GET /accounts/{id}` | Any analyst | One account with its cases and latest 50 transfers |
| `GET /transfers` | Any analyst | Search transfers |
| `POST /transfers` | Any analyst | Send money, standing in for a customer's app |
| `GET /transfers/{id}` | Any analyst | One transfer with its reasons |
| `GET /cases` | Any analyst | The queue, up to 200 cases |
| `GET /cases/{id}` | Any analyst | One case with its audit log and ledger entries |
| `GET /cases/{id}/summary` | Any analyst | A short summary, and whether a template or a model wrote it |
| `POST /cases/{id}/actions` | Any analyst; see the rules below | Act on a case |
| `GET /dashboard` | Senior | Patterns across transfers |

### POST /transfers

```json
{
  "idempotency_key": "5f0c4a52-6f0e-4b1b-9a55-0e6d7f9c2b11",
  "from_account_id": 4,
  "to_account_id": 9,
  "amount_centavos": 4800000
}
```

Make a new UUID for each manual send, and reuse it for every retry of that send.

`201` with the transfer. `status` is `completed` or `held`; a held transfer lists its reasons:

```json
{
  "id": 147,
  "status": "held",
  "amount_centavos": 4800000,
  "from_account_id": 4,
  "to_account_id": 9,
  "idempotency_key": "5f0c4a52-6f0e-4b1b-9a55-0e6d7f9c2b11",
  "created_at": "2026-12-22T14:02:11.482913+08:00",
  "flags": [
    { "rule": "near_limit", "reason": "Amount ₱48,000.00 is within 10% of the ₱50,000 per-transfer limit." }
  ]
}
```

| Refusal | Code | Saved? |
| --- | --- | --- |
| Zero, negative or over ₱50,000; sender and receiver the same | 422 | No |
| Not enough balance | 422 | Yes, as `refused`. The same key always gets the same refusal |
| Unknown account | 404 | No |
| Key already used with different details | 409 | No |

A retry with the same key and details returns the original transfer and moves nothing.

### GET /transfers

All filters are optional and combine. Newest first, 50 to a page.

| Parameter | Meaning |
| --- | --- |
| `name` | Part of the sender's or receiver's name, any letter case |
| `status` | `completed`, `held`, `rejected` or `refused` |
| `min_centavos`, `max_centavos` | Amount range, both ends included |
| `since`, `until` | First and last day, such as `2026-12-01`, both included |
| `account_id` | Only this account. Also includes its opening balance, which a search otherwise leaves out |
| `page` | Starts at 1 |

Returns `{"transfers": [...], "has_more": true}`. Each transfer has both parties with their account ids and institutions, its `case_id` if it was ever held, and its `score`.

### POST /cases/{id}/actions

```json
{ "action": "release", "note": "Called the sender on the number on file. The payment is genuine." }
```

| Action | Open case | Escalated case |
| --- | --- | --- |
| `hold` | Anyone. Adds a note, changes nothing else | Anyone |
| `escalate` | Anyone | Refused (409) |
| `release`, `reject` | Anyone | A senior who did not escalate it; otherwise 403 |

A blank note is refused (422). Any action on a closed case is refused (409). The response is the updated case.

### GET /cases

`status` filters by `open`, `escalated`, `released` or `rejected`. Unresolved cases come first, oldest first, then resolved ones, newest first.

### GET /dashboard

| Field | Contents |
| --- | --- |
| `fan_in` | Receivers with 5 or more different senders in the last hour |
| `mule_chains` | Money received and 80% to 100% of it sent on within 10 minutes |
| `held_by_institution_pair` | Count and total now held, by sender and receiver institution |
| `watchlist` | The 20 completed transfers with the highest score |

### The wallet

No token. The `visit_id` in the first answer is the only key to a visit, and it reaches nothing but that visitor's own accounts and cases. Anything else gets `404`.

| Method and path | Does |
| --- | --- |
| `POST /wallet` | Opens a wallet with ₱50,000, five contacts and a scammer. `429` when 30 visits started in the last minute or 1,000 in the last day |
| `GET /wallet/{visit_id}` | The wallet: `account`, `contacts` and `transfers`. Add `?account_id=` for a side account |
| `POST /wallet/{visit_id}/transfers` | Sends money. Same body as `POST /transfers`. Answers with a run, below |
| `POST /wallet/{visit_id}/attacks/{kind}` | Opens a side account for `split` (₱120,000), `mule` (₱20,000 just received) or `burst` (₱10,000), and returns it as a wallet |
| `POST /wallet/{visit_id}/burst/{account_id}` | Sends ₱1,000 twenty times at the same moment from that side account. Answers with 20 runs |
| `POST /wallet/{visit_id}/cases/{case_id}` | `{"action": "reject"}` or `{"action": "release"}`. The note is written by the server. Deciding again returns what was already decided |

A run is what the ledger did with one transfer:

| Field | Contents |
| --- | --- |
| `trace` | The steps in order: `limit`, `lock`, `key`, `balance`, `rules`, `post`. It stops where the ledger stopped |
| `ms` | How long the ledger took |
| `refused` | The reason, if it was refused. A refusal is an answer here and not an error, so that its steps can be shown |
| `transfer`, `case` | The transfer, and its case if it was held |

A wallet stops at 100 transfers and 20 attacks with a `429`.
