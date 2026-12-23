# System analysis

## 1. The problem

An instant transfer is final within seconds. That is what makes it useful, and what makes it attractive to scammers: by the time a victim notices, the money has usually been passed on through several accounts.

An operator therefore has two jobs that pull against each other. It must move ordinary payments at once and exactly, and it must stop the few suspicious ones before the money is gone. Stopping a payment has a cost too, because most people whose transfer looks odd have done nothing wrong.

Bantay models that situation with invented data. It answers one question: **how can a transfer system be correct under load, hold what looks like fraud, and leave a person accountable for each decision?**

## 2. Goals

| Goal | How it is judged |
| --- | --- |
| Money is always exact | Every transfer's entries sum to zero, at every moment |
| A retry never pays twice | The same request sent many times creates one transfer |
| Suspicious money waits | A flagged transfer sits in suspense, out of reach of both sides |
| Decisions can be explained | Each hold has a plain reason; each decision has a name, a time and a note |
| Patterns are visible | A senior can see shapes that no single transfer shows |

## 3. People and systems involved

| Who | What they need | In Bantay |
| --- | --- | --- |
| Account holder | Send money, and have it arrive once | Represented by the Send money screen. Customers do not sign in |
| Analyst | Work the queue, understand a case quickly, decide or pass it on | Role `analyst` |
| Senior analyst | Decide escalated cases, watch patterns across institutions | Role `senior` |
| Institutions | Know where held money sits | Four invented banks and e-wallets |
| Operator | Run, reset and check the system | Whoever runs `docker compose` |
| Language model provider | Nothing; it is asked to draft text | Optional, off by default |

## 4. Current situation and proposed system

There is no existing system to replace, since Bantay is a simulation. The comparison is with the simplest design that could move money: update two balances, and review fraud reports afterwards.

| Concern | Simplest design | Bantay |
| --- | --- | --- |
| Connection drops, app retries | May pay twice | The idempotency key returns the original result |
| Two transfers at the same moment | Both may read the same balance and overspend | Row locks make one wait for the other |
| Something crashes halfway | One side changes and the other does not | One database transaction: all or nothing |
| A scam is noticed later | The money is gone | The transfer was held before delivery |
| "Who approved this?" | Depends on memory or loose logs | An audit log that cannot be edited |

## 5. Feasibility

| Kind | Finding |
| --- | --- |
| Technical | PostgreSQL already provides the hard parts: transactions, row locks, constraints. No special infrastructure is needed |
| Operational | One command starts it. Three demo users and seeded cases mean it can be tried immediately |
| Economic | Free to run locally. The only possible cost is the optional language model, which is off |
| Legal and ethical | Synthetic data only, with no real bank, brand or person. With real data it would need privacy, retention and regulatory work that is out of scope |
| Schedule | Built in steps from November 12 to December 22, 2026, each one a pull request with passing tests |

## 6. Scope

**In scope:** transfers between simulated accounts, five fraud rules, holds and case handling, a fraud score that only advises, account and transfer lookup, a dashboard for seniors.

**Out of scope:** real banks or payment networks, customer sign-up and login, batch transfers, fees, foreign currency.

**Future work, considered and set aside:**

| Idea | Why not now |
| --- | --- |
| Customer accounts and login | A second product. It would show nothing new about fraud handling |
| A real wallet app for customers | The front page has a small invented one, enough to show Bantay at work. Bills, cards and top-ups would be a second product |
| Notifying the sender about a hold | Needs customer contact details, which do not exist here |
| Disputes and refunds | A completed transfer is final by design; a refund is a new transfer |
| Exported reports | The dashboard answers the same questions live |
| Public hosting | The project runs locally. [DEPLOY.md](DEPLOY.md) describes a route |

## 7. Context diagram

What is inside the system, and what crosses its edge.

```mermaid
flowchart LR
    AH["Account holder<br/>(simulated)"]
    AN["Analyst"]
    SR["Senior analyst"]
    OP["Operator"]
    LM["Language model provider<br/>(optional, off by default)"]
    B(("Bantay"))

    AH -- "transfer request" --> B
    B -- "completed, held or refused" --> AH
    AN -- "sign-in, searches, case decisions" --> B
    B -- "queue, case evidence, account history" --> AN
    SR -- "sign-in, escalated decisions" --> B
    B -- "cases and cross-institution patterns" --> SR
    OP -- "start, seed, train" --> B
    B -. "case facts" .-> LM
    LM -. "draft summary" .-> B
```

## 8. Data flow

### Level 0

```mermaid
flowchart TB
    AH["Account holder"]
    AN["Analyst"]
    SR["Senior analyst"]

    P1(["1. Move money"])
    P2(["2. Judge a transfer"])
    P3(["3. Handle cases"])
    P4(["4. Look things up"])
    P5(["5. Show patterns"])

    D1[("D1 Accounts")]
    D2[("D2 Transfers and ledger")]
    D3[("D3 Flags and scores")]
    D4[("D4 Cases and audit log")]

    AH -- "transfer request" --> P1
    P1 -- "result" --> AH
    P1 -- "sender, amount" --> P2
    P2 -- "reasons, or none" --> P1
    P1 <--> D1
    P1 --> D2
    D2 -- "recent history" --> P2
    P2 --> D3
    P1 -- "held transfer" --> P3
    P3 --> D4
    AN -- "action and note" --> P3
    P3 -- "case evidence" --> AN
    P3 -- "release or reject" --> P1
    AN -- "search" --> P4
    P4 -- "transfers, account history" --> AN
    D1 & D2 & D4 --> P4
    D2 & D3 --> P5
    P5 -- "dashboard" --> SR
```

### Level 1: process 1, move money

```mermaid
flowchart TB
    R["Transfer request"] --> A(["1.1 Check the amount<br/>and the accounts"])
    A -- "outside the limit" --> X["Refused, nothing saved"]
    A --> B(["1.2 Lock both accounts,<br/>lowest id first"])
    B <--> D1[("D1 Accounts")]
    B --> C(["1.3 Claim the<br/>idempotency key"])
    C -- "key seen before" --> O["The original result"]
    C --> D2[("D2 Transfers and ledger")]
    C --> E(["1.4 Check the balance"])
    E -- "not enough" --> F["Saved as refused,<br/>no entries"]
    E --> G(["1.5 Ask for a judgement<br/>(process 2)"])
    G -- "looks normal" --> H(["1.6 Post to the receiver"])
    G -- "a rule fired" --> I(["1.7 Post to suspense<br/>and open a case"])
    H --> D2
    I --> D2
    I --> D4[("D4 Cases and audit log")]
```

Steps 1.2 to 1.7 are one database transaction.

### Level 1: process 3, handle cases

```mermaid
flowchart TB
    N["Action and note"] --> A(["3.1 Identify the analyst<br/>from the token"])
    A -- "unknown token" --> X["Refused"]
    A --> B(["3.2 Lock the case"])
    B <--> D4[("D4 Cases and audit log")]
    B --> C(["3.3 Check status, role<br/>and second-person rule"])
    C -- "not allowed" --> X
    C -- "hold or escalate" --> E(["3.5 Write status<br/>and audit entry"])
    C -- "release or reject" --> D(["3.4 Settle the money<br/>out of suspense"])
    D --> D2[("D2 Transfers and ledger")]
    D --> E
    E --> D4
```

Steps 3.2 to 3.5 are one database transaction.

## 9. Use cases

```mermaid
flowchart LR
    AH["Account holder"]
    AN["Analyst"]
    SR["Senior analyst"]

    subgraph Bantay
        U1(["Send money"])
        U2(["Retry a request"])
        U3(["Sign in"])
        U4(["Work the case queue"])
        U5(["Review a case"])
        U6(["Look up an account"])
        U7(["Search transfers"])
        U8(["Release or reject an open case"])
        U9(["Escalate a case"])
        U10(["Decide an escalated case"])
        U11(["Watch patterns"])
    end

    AH --> U1
    AH --> U2
    AN --> U3 & U4 & U5 & U6 & U7 & U8 & U9
    SR --> U10 & U11
    SR -. "is also an" .-> AN
```

### UC1 Send money

| | |
| --- | --- |
| Actor | Account holder, represented by the Send money screen |
| Before | Both accounts exist |
| Main flow | 1. Choose sender, receiver and amount. 2. The request carries a new idempotency key. 3. Bantay checks, locks and judges the transfer. 4. The receiver gets the money |
| Alternatives | **Held:** a rule fires, the money goes to suspense and a case opens. **Not enough balance:** the refusal is saved with its key. **Over ₱50,000, zero, or the same account twice:** refused and not saved. **Retry with the same key:** the original result comes back |
| After | The entries of the transfer sum to zero |

### UC2 Decide an open case

| | |
| --- | --- |
| Actor | Analyst or senior |
| Before | The case is open and the money is in suspense |
| Main flow | 1. Read why it was held. 2. Check the sender's history. 3. Write a note. 4. Release to the receiver, or reject back to the sender |
| Alternatives | **Unsure:** keep on hold with a note, or escalate. **Someone else decided first:** the action is refused, because the case is closed |
| After | Status, money movement and audit entry were saved together |

### UC3 Decide an escalated case

| | |
| --- | --- |
| Actor | Senior, and not the person who escalated it |
| Before | The case is escalated |
| Main flow | 1. Read the escalation note and the evidence. 2. Write a note. 3. Release or reject |
| Alternatives | **An analyst tries:** refused. **The senior who escalated it tries:** refused, because escalating means asking for a second person |
| After | As UC2 |

### UC4 Look into an account

| | |
| --- | --- |
| Actor | Analyst or senior |
| Before | Signed in |
| Main flow | 1. Open the account from a case, or find it by searching transfers. 2. Read its balance, age, cases and transfers |
| After | Nothing changes. Lookups are read-only |

## 10. Activity: from a suspicious transfer to a decision

One lane per person or system.

```mermaid
flowchart TB
    subgraph S1["Account holder"]
        A1["Send ₱19,000"]
        A2["Money returned"]
        A3["Money delivered to the receiver"]
    end
    subgraph S2["Bantay"]
        B1["Check, lock, judge"]
        B2{"Did a rule fire?"}
        B3["Deliver at once"]
        B4["Move to suspense, open a case"]
        B5["Return the money and log it"]
        B6["Deliver the money and log it"]
    end
    subgraph S3["Analyst"]
        C1["Read the reason and the history"]
        C2{"Clear enough to decide?"}
        C3["Escalate with a note"]
        C4{"Is it genuine?"}
    end
    subgraph S4["Senior analyst"]
        D1["Review the escalation"]
        D2{"Is it genuine?"}
    end

    A1 --> B1 --> B2
    B2 -- "no" --> B3 --> A3
    B2 -- "yes" --> B4 --> C1 --> C2
    C2 -- "yes" --> C4
    C2 -- "no" --> C3 --> D1 --> D2
    C4 -- "yes" --> B6
    C4 -- "no" --> B5
    D2 -- "yes" --> B6
    D2 -- "no" --> B5
    B6 --> A3
    B5 --> A2
```

## 11. Business rules

| # | Rule | Where it is enforced |
| --- | --- | --- |
| B1 | A transfer is above ₱0 and at most ₱50,000 | `ledger.py`, database constraint |
| B2 | A transfer is final once completed | No operation changes one |
| B3 | One idempotency key means one transfer | Database unique constraint |
| B4 | A customer balance never goes below zero | `ledger.py` under a lock, database constraint |
| B5 | Every transfer's entries sum to zero | `ledger.py`, database trigger at commit |
| B6 | A transfer is held when any fraud rule fires | `fraud.py` |
| B7 | Every case action needs a note | `cases.py` |
| B8 | An escalated case is decided by a senior other than the one who escalated it | `cases.py` |
| B9 | A closed case cannot be acted on | `cases.py` under a lock |
| B10 | The fraud score never holds or decides anything | It is computed after the transfer commits |
| B11 | History is never edited or deleted | Database triggers |

## 12. What the analysis changed

- **Analysts could not see an account's history.** UC2 step 2 was impossible in the first version. The account page and transfer search were added because of it.
- **The same data had two doors.** Cases needed sign-in, but account names, balances and transfers could be read without it. Everything except the health check now needs a token.
- **B5 rested on code alone.** The database now checks it as well.
