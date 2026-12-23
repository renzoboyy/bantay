# API reference

Base address when run locally: `http://localhost:8000`. Requests and responses are JSON. The running API also describes itself at [`/docs`](http://localhost:8000/docs), where every endpoint can be tried after pressing **Authorize**.

## Signing in

Every endpoint except `GET /health` and the [demo](#the-demo) needs an analyst token:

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

### The demo

No token. The visit `id` in the first answer is the only key to a visit, and it reaches nothing but that visitor's own two accounts and case.

| Method and path | Does |
| --- | --- |
| `POST /demo` | Opens two accounts, one holding ₱50,000, and returns the visit. `429` when 30 visits started in the last minute or 1,000 in the last day |
| `POST /demo/{id}/send` | Sends ₱48,000, which the near-limit rule holds. Sending again returns the same transfer |
| `POST /demo/{id}/decide` | `{"action": "reject"}` or `{"action": "release"}`. The note is written by the server. Deciding again returns what was already decided |

All three answer with the visit: `id`, `balance_centavos`, `amount_centavos` and `case`, which is empty until the money is sent. An unknown id gets `404`.
