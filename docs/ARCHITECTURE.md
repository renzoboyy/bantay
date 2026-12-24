# Architecture and design

How Bantay is put together, and why. The problem it solves is in [SYSTEM_ANALYSIS.md](SYSTEM_ANALYSIS.md); every column is in [DATA_DICTIONARY.md](DATA_DICTIONARY.md).

There is no class diagram, because there are almost no classes: the code is functions over plain SQL. The component diagram and the module table do that job.

## Components

```mermaid
flowchart LR
    subgraph Browser
        UI["Web UI (Next.js)<br/>queue, case, accounts, transfers,<br/>send money, dashboard"]
    end
    subgraph API["API (FastAPI)"]
        M["main.py<br/>endpoints, sign-in"]
        L["ledger.py<br/>moves money"]
        F["fraud.py<br/>five rules"]
        C["cases.py<br/>actions, audit log"]
        SC["score.py<br/>advisory score"]
        LK["lookup.py<br/>accounts, search"]
        DB1["dashboard.py<br/>patterns"]
        SU["summary.py<br/>case summary"]
    end
    DB[("PostgreSQL<br/>constraints, row locks, triggers")]
    LLM["Language model API<br/>(optional, off by default)"]

    UI -- "JSON over HTTP, token" --> M
    M --> L & C & SC & LK & DB1 & SU
    L -- "judge" --> F
    L -- "open case" --> C
    C -- "settle" --> L
    L & F & C & SC & LK & DB1 --> DB
    SU -. "case facts only" .-> LLM
```

| Module | Writes | Reads |
| --- | --- | --- |
| `ledger.py` | transfers, ledger entries, balances, fraud flags | accounts |
| `fraud.py` | nothing | the sender's recent transfers |
| `cases.py` | cases, audit log | everything about one case |
| `score.py` | scores | six features of one transfer |
| `lookup.py`, `dashboard.py`, `summary.py` | nothing | what they show |

Three rules shape the code:

1. **Only `ledger.py` moves money.** Case actions call `ledger.settle()` and the seed calls `ledger.fund()`; nothing else writes ledger entries or balances.
2. **The database is the last line of defence.** `CHECK (balance_centavos >= 0)`, `UNIQUE (idempotency_key)`, the amount limit, the zero-sum trigger and the append-only triggers hold even if the Python code has a bug.
3. **Plain SQL, no ORM.** Transactions, locks and constraints stay visible in the code.

## What happens when Maria sends ₱5,000

Everything inside the box is one database transaction: it all commits or none of it does.

```mermaid
sequenceDiagram
    participant App as Maria's app
    participant API
    participant DB as PostgreSQL

    App->>API: POST /transfers (idempotency key, from, to, amount)
    API->>API: amount above ₱0 and at most ₱50,000? different accounts?
    rect rgba(128, 128, 128, 0.15)
    note over API,DB: one transaction
    API->>DB: lock both account rows, lowest id first (SELECT ... FOR UPDATE)
    API->>DB: insert transfer ... ON CONFLICT (key) DO NOTHING
    alt key already used
        DB-->>API: nothing inserted
        API-->>App: the original transfer (no money moves)
    else new key
        API->>API: balance enough? (else save it as refused, no entries)
        API->>DB: fraud facts: recent sends, recent receipts, account age
        alt no rule fires
            API->>DB: entries: Maria −5,000 · Ben +5,000
        else a rule fires
            API->>DB: status = held, save reasons, open case
            API->>DB: entries: Maria −5,000 · Suspense +5,000
        end
    end
    end
    API-->>App: transfer with status and reasons
```

### Why each step is where it is

| Step | Why |
| --- | --- |
| Lock both rows first | Without the lock, two transfers read the same balance and both spend it. It comes before the insert because the insert's foreign keys take a weaker lock on the same rows, and two transfers upgrading from that at once deadlock. The concurrency test found this. |
| Lowest id first | Maria→Ben and Ben→Maria at the same moment would otherwise each hold one row and wait for the other forever. A fixed order means one simply waits. |
| Claim the key with `ON CONFLICT DO NOTHING` | The database decides whether a key is new, atomically. A retry gets the original back and no money moves. The same key with different details is refused. |
| Balance check after the lock | The balance read under the lock cannot change before the transfer commits. A refusal is saved under its key, so a delayed retry after a top-up gets the same refusal instead of sending money the user thought was never sent. |
| Fraud rules inside the transaction | They read the sender's history while the sender is locked, so two fast transfers are judged one after the other and cannot both slip under the velocity rule. |
| Two entries, one statement | Every posting is a balanced pair, so a transfer's entries always sum to zero. The database checks it again at commit and refuses anything else. |

### A retry

The phone loses signal after sending, so the app sends the same request again.

```mermaid
sequenceDiagram
    participant App as Maria's app
    participant API
    participant DB as PostgreSQL

    App->>API: POST /transfers, key K
    API->>DB: transfer 147 saved under K, committed
    API--xApp: the reply is lost
    App->>API: POST /transfers, key K again
    API->>DB: insert with key K
    DB-->>API: K is taken, nothing inserted
    API->>DB: read the transfer saved under K
    API-->>App: transfer 147, same as before
```

If both requests arrive at the same moment, the second waits for the account locks, then finds the key taken.

## Transfer states

```mermaid
stateDiagram-v2
    [*] --> completed: no rule fires
    [*] --> held: a rule fires
    [*] --> refused: not enough balance
    held --> completed: case released
    held --> rejected: case rejected
    completed --> [*]
    rejected --> [*]
    refused --> [*]
```

## Holding money: the suspense account

A held transfer still takes the money from the sender. It parks it in Bantay's own **suspense account** instead of delivering it.

```mermaid
flowchart LR
    M["Maria<br/>−48,000"] -- "held" --> S(("Suspense"))
    S -- "release" --> B["Ben<br/>+48,000"]
    S -- "reject" --> M2["Maria<br/>+48,000"]
```

Each arrow is a normal balanced pair of entries under the same transfer, so a held-then-released transfer has four entries that sum to zero. The sender cannot spend held money a second time, and a release can never fail for lack of funds. Lock order stays consistent because the suspense row is always touched after the customer rows.

## Case states

```mermaid
stateDiagram-v2
    [*] --> open: fraud rule fires
    open --> open: hold (note only)
    open --> escalated: escalate
    open --> released: release
    open --> rejected: reject
    escalated --> escalated: hold (note only)
    escalated --> released: release (a different senior)
    escalated --> rejected: reject (a different senior)
    released --> [*]
    rejected --> [*]
```

| Action | Who | Effect on the money |
| --- | --- | --- |
| hold | any analyst | none; logs "looked at it, keep holding" |
| escalate | any analyst | none; hands the decision to a senior |
| release | any analyst on an open case; once escalated, a senior other than the one who escalated it | suspense → receiver |
| reject | same as release | suspense → sender |

### Deciding a case

```mermaid
sequenceDiagram
    participant S as Sofia (senior)
    participant API
    participant DB as PostgreSQL

    S->>API: POST /cases/5/actions, release, note
    API->>DB: whose token is this?
    DB-->>API: Sofia, senior
    rect rgba(128, 128, 128, 0.15)
    note over API,DB: one transaction
    API->>DB: lock case 5
    API->>API: still undecided? senior? not the one who escalated it?
    API->>DB: lock the receiver, then post suspense −19,000 and receiver +19,000
    API->>DB: transfer completed, case released, audit entry
    end
    API-->>S: the updated case
```

### Signing in

```mermaid
sequenceDiagram
    participant A as Analyst
    participant UI as Web UI
    participant API
    participant DB as PostgreSQL

    A->>UI: paste token
    UI->>API: GET /me with the token
    API->>DB: find the analyst with SHA-256(token)
    alt found
        DB-->>API: name and role
        API-->>UI: 200
        UI->>UI: keep the token until the tab closes
    else not found
        API-->>UI: 401
        UI-->>A: sign-in form with the reason
    end
```

### Who is acting

Each analyst has one token, sent as `Authorization: Bearer <token>`. The database holds only its SHA-256 hash (`analysts.token_hash`), and a FastAPI dependency looks the analyst up from it. A missing or unknown token is a 401 on every endpoint except `GET /health`, reads included. A test walks the API's own list of endpoints, so a new one cannot be left open by accident. The analyst id used for the role check and the audit log always comes from the token, never from the request body or a header the caller chooses.

A fast hash is enough because the tokens are long and random; slow password hashing exists for low-entropy human passwords. Rejected: bcrypt (solves a problem long random tokens do not have), JWT (needs signing keys and expiry for no gain with three fixed analysts) and OAuth (an identity provider for a demo).

Every action needs a note. The status change, the money movement and the audit entry commit in one transaction. The case row is locked first, so two analysts acting at once are handled one after the other and the second is told the case is closed.

## Fraud rules

| Rule | Fires when | The scam it is aimed at |
| --- | --- | --- |
| Velocity | the sender already made 5 or more transfers in the last 10 minutes | an account taken over and drained in many quick transfers |
| Near limit | the amount is ₱45,000 or more | moving the most money possible per transfer |
| New account | the sender's account is under 24 hours old and the amount is ₱10,000 or more | accounts opened only to move stolen money |
| Rolling sum | the sender's completed and held transfers in the last 10 minutes, this one included, reach ₱100,000 | splitting a large theft into pieces just under the near-limit threshold |
| Rapid in-and-out | the sender received ₱5,000 or more in the last 10 minutes and sends 80% or more of it on | mule accounts passing money along |

Any rule that fires holds the transfer. Thresholds are constants at the top of `app/fraud.py`. The rules are deliberately simple: an analyst, or an interviewer, can see exactly why a transfer was held.

## Data model

```mermaid
erDiagram
    institutions ||--o{ accounts : has
    accounts ||--o{ transfers : sends
    accounts ||--o{ transfers : receives
    transfers ||--o{ ledger_entries : "posts in pairs"
    accounts ||--o{ ledger_entries : "is affected by"
    transfers ||--o{ fraud_flags : "is flagged by"
    transfers ||--o| cases : "opens if held"
    cases ||--|{ case_events : "is logged in"
    analysts |o--o{ case_events : "acts in"
    transfers ||--o{ scores : "is scored by"
    accounts ||--o| demo_accounts : "may be"
    demo_visits ||--|{ demo_accounts : opens

    institutions {
        bigint id PK
        text name UK
        text kind "bank, ewallet, system"
    }
    accounts {
        bigint id PK
        bigint institution_id FK
        text holder_name
        text kind "customer, suspense, funding"
        bigint balance_centavos "at least 0, except funding"
        timestamptz created_at
    }
    transfers {
        bigint id PK
        uuid idempotency_key UK
        bigint from_account_id FK
        bigint to_account_id FK
        bigint amount_centavos "1 to 5,000,000"
        text status "completed, held, rejected, refused"
        timestamptz created_at
    }
    ledger_entries {
        bigint id PK
        bigint transfer_id FK
        bigint account_id FK
        bigint amount_centavos "not 0, sums to 0 per transfer"
        timestamptz created_at
    }
    fraud_flags {
        bigint id PK
        bigint transfer_id FK
        text rule
        text reason
        timestamptz created_at
    }
    analysts {
        bigint id PK
        text name UK
        text role "analyst, senior"
        text token_hash UK
    }
    cases {
        bigint id PK
        bigint transfer_id FK, UK
        text status "open, escalated, released, rejected"
        timestamptz created_at
        timestamptz updated_at
    }
    case_events {
        bigint id PK
        bigint case_id FK
        bigint analyst_id FK "empty for the system"
        text action
        text note
        timestamptz created_at
    }
    scores {
        bigint id PK
        bigint transfer_id FK
        text model_version
        real score "0 to 1"
        jsonb factors
        timestamptz created_at
    }
    demo_visits {
        uuid id PK "the visitor's only key"
        timestamptz created_at
    }
    demo_accounts {
        bigint account_id PK, FK
        uuid visit_id FK
        text role "me, attack, payer, contact, scammer"
    }
```

Money is always whole centavos in `BIGINT` (₱1.00 = 100). There are no floats anywhere in the money path, including the web UI's amount parser.

## Where a language model fits, and where it does not

| Place | Decision | Why |
| --- | --- | --- |
| Moving money | Never | Must be exact and repeatable. A constraint and a transaction give that; a model does not. |
| Deciding to hold a transfer | Never | The decision must be explainable and identical for identical inputs. Rules are; so is the simple score. A model can also be steered by text it reads, and transfer data contains text that fraudsters control. |
| Releasing or rejecting | Never | A person is accountable for that decision, and the audit log records which person. |
| Summarising a case for the analyst | Optional | It only restates facts already on the page, a wrong sentence is cheap to spot, and the template is always there as a fallback. |

Guardrails on the one allowed use: off by default; the model sees only the case's facts, with amounts pre-formatted so it does no arithmetic; its output is displayed and never parsed or acted on; analyst notes are passed as data with an instruction to ignore any instructions inside them; any failure falls back to the template. With real customer data there would be one more question to answer first: whether case details may be sent to an outside provider at all.

## Training data

`python -m scripts.generate` builds labeled data for a fraud model in its own database, `bantay_train` (dropped and recreated each run; it never touches the dev database). Every transfer goes through the real `ledger.transfer()`, so each one has the status and `fraud_flags` the live rules would give it. A model trained on it sees the same signals it will see in serving.

It runs in two phases because the rules read Postgres `now()` over 10-minute windows:

1. **History.** About 300 accounts and 1,500 ordinary transfers between people and their 2-5 regular payees, each backdated to between 2 hours and 30 days ago right after it is created. Not labeled.
2. **Recent.** Scenarios run in real time, no backdating. Each instance uses its own fresh accounts, so the windows of different instances never overlap. Every transfer here is labeled in `scenario_labels` (`scenario`, `is_fraud`, `split`).

Each instance is `train` or `test` as a whole. The fraud scenarios use different shapes per split: for example a takeover drain is 6-8 sends of ₱2,000-₱8,000 in train and 9-12 sends of ₱500-₱2,000 in test, and a mule chain is 3 payments in train and 5 in test. Normal traffic includes false positives, such as a ₱45,000 rent payment the near-limit rule holds. So the model cannot lean on "first payment to this receiver" alone, half the mule networks have paid each other before, and the test split's splitting goes to a payee the sender already knows.

Limit: the model learns this generator, not real fraud. The held-out shapes only show whether it generalizes beyond the exact numbers it was trained on, not whether it would catch fraud nobody here imagined.

## Fraud score

A logistic regression over six features gives every transfer a score between 0 and 1, plus the top three factors that pushed it up. It runs in shadow mode: the score is shown and ranked, but only the rules hold a transfer.

| Feature | Why it is there |
| --- | --- |
| amount | bigger transfers do more damage |
| sends in the last 10 minutes | a taken-over account is drained quickly (overlaps velocity) |
| out/in ratio | a mule sends on most of what just arrived (overlaps rapid in-and-out) |
| first payment to this receiver | most scams pay someone the victim has never paid before |
| receiver's distinct senders in the last hour | many victims paying one mule (fan-in), which no sender-side rule can see |
| cross-institution | stolen money is usually moved out of the victim's bank or wallet |

- **One feature query for training and serving.** `app/score.py` computes the features with one SQL query, as of the moment of the transfer (only rows with a lower id count). `scripts/train.py` calls the same function, so training and serving cannot disagree.
- **The model is a JSON file.** `scripts/train.py` uses scikit-learn, a dev-only dependency, and writes the coefficients and scaling to `app/model.json`. Serving is a few lines of arithmetic, and the deployed model can be reviewed in a diff.
- **Scored after the transfer commits, in its own transaction.** The result goes into an append-only `scores` table: transfer, score, top three factors, model version. If scoring fails, the transfer has still gone through; the failure is logged and the score is simply missing. A new model adds rows and never rewrites what an older one said.
- **Factors are coefficient × how unusual the value is.** Only factors that raised the score are offered as reasons.
- **Measured on fraud shapes training never saw.** The figures are kept in `app/model.json` under `metrics`. Accuracy is not reported: fraud is a few percent of rows, so "never fraud" would score above 90%.

## Supervisor dashboard

`GET /dashboard` and the Patterns page at `/dashboard`, for seniors only (an analyst gets 403; there is no new role). `app/dashboard.py` is read-only plain SQL with its windows and thresholds as constants at the top. Four panels, each tied to a scam pattern:

- **Fan-in:** receivers with 5 or more distinct customer senders in the last hour, the shape of many victims paying one account.
- **Mule chains:** A pays B at least ₱5,000, then within 10 minutes B sends between 80% and all of it on to C. Sending more than arrived is B's own money, not a pass-through. The 80% test is integer math (`out * 5 >= in * 4`).
- **Held by institution pair:** count and total centavos of held transfers, by sender institution and receiver institution.
- **Watchlist:** completed transfers with the highest latest fraud score. Completed transfers are final, so it has no actions.

Fan-in lives here and not in the real-time rules because a transfer locks only its sender and receiver rows. Judging one transfer against every other sender to the same receiver would mean reading rows the transfer does not hold locks on, and the pattern spans institutions, which is what R7 is for. A supervisor sees it after the fact, and the fan-in count is also one of the score's features.

## Looking things up

`lookup.py` answers "what does this person normally do?" It is read-only. The name search uses `strpos` and not `LIKE`, so a typed `%` is an ordinary character. A day in a date filter is a day in Manila, wherever the server runs. An account's history includes its opening balance, so the list adds up to the balance shown; a search leaves opening balances out.

## Deployment

```mermaid
flowchart TB
    subgraph PC["One computer"]
        BR["Browser"]
        subgraph DC["Docker Compose"]
            WEB["web<br/>Node 24, Next.js<br/>127.0.0.1:3000"]
            API["api<br/>Python 3.14, Uvicorn<br/>127.0.0.1:8000"]
            DB[("db<br/>PostgreSQL 16<br/>127.0.0.1:5432")]
            V[["pgdata volume"]]
        end
    end
    BR -- "pages" --> WEB
    BR -- "data" --> API
    API --> DB --> V
```

The browser talks to the API directly; the web container only serves the pages. On first start the API fills an empty database with seed data. Every port is published to this computer only. GitHub Actions runs the tests and the production build on each pull request.

[DEPLOY.md](DEPLOY.md) puts the same code online: both apps on Vercel, the database on Neon, and a reset every day.

## Known limits

Marked in the code as `shortcut:` comments.

- **Demo tokens are fixed and public, on a local copy.** A hosted database gets private ones. The three analyst tokens are in the README and `.env.example` on purpose, because the data is synthetic. There is no expiry, rotation, rate limiting or per-user sign-up; real use would need all of them, and an identity provider.
- **No connection pool.** One connection per request.
- **The suspense account is one row.** Every hold and every decision updates it, so under very heavy fraud volume it would become a bottleneck.
- **Cases have no deadline.** The queue lists unresolved cases oldest first and shows how long each has waited; nothing is released or rejected automatically.
- **Summaries are regenerated on every view.**

## Terms used here that are not in the glossary yet

- **Suspense account:** an account owned by the operator where money waits while its final destination is undecided.
- **Funding account:** the operator account all money enters Bantay through. Opening balances are transfers out of it, so its balance is negative: the total ever put in.
- **Mule account:** an account, often belonging to a real person recruited by fraudsters, used to pass stolen money along.
- **Velocity:** how many transactions an account makes in a short time.
- **Audit log:** an append-only record of who did what, when and why.
