# Presenting Bantay

A five-minute demo script, a one-minute version, and the questions most likely to follow.

## Before you start

```bash
docker compose up --build
docker compose exec api python -m scripts.seed
```

The second command gives you the same fresh data every time, so the demo always looks the same. Open http://localhost:3000/cases and http://localhost:8000/docs in two tabs. Sign in with Andrea's token, `demo-andrea-token-0001`. All three demo tokens are in the README and `.env.example`; they are public on purpose, because the data is synthetic.

## The one-sentence pitch

> Bantay is a simulated instant-transfer system: it moves money with double-entry bookkeeping, proves it cannot pay twice or overdraw under load, holds transfers that look like fraud, and gives analysts a case queue with an audit log. All on invented data.

## Start here: the wallet

Open http://localhost:3000. It needs no sign-in, and it works for people who know nothing about fraud.

1. **Send ₱500 to Paulo.** Bantay slides in and shows what it did. Say: "This is a normal wallet. Bantay checks every transfer inside it, and most just go through."
2. **Open the inbox and fall for the scam.** Say: "₱48,000 left my balance, but the scammer does not have it. Bantay is what stops the money after you have already fallen for it." Then decide it.
3. **Hand over the keyboard.** Point at **Try to beat it**. "20 at once" is the best one to end on: 20 transfers, money for 10, and the balance stops at exactly zero.

For a technical listener, open any step. It shows the real line of code and the test that guards it. The steps are the ledger's own notes from that transfer, played back slowly; the real time is beside them.

If they ask whether it read the scam message: it did not. It held the transfer because ₱48,000 is close to the ₱50,000 limit. The rules look at how money moves, so a ₱2,000 scam could get through.

## Five-minute demo

**1. A normal transfer (30 seconds).** Send money → any two people → `1000` → Send.
Say: "This completes at once. Underneath, one database transaction wrote two ledger entries, minus ₱1,000 and plus ₱1,000, and moved both balances. Either all of that happens or none of it."

**2. A suspicious transfer (45 seconds).** Same screen → `48000` → Send.
Say: "This one is held. The amount is within 10% of the ₱50,000 limit, which is one of five fraud rules. Notice the sender's balance dropped but the receiver's did not. The money is in a suspense account, so the sender cannot spend it twice while we decide."

**3. Idempotency (30 seconds).** Press **Retry the same request**.
Say: "This re-sends the identical request, like a phone retrying after losing signal. Same transfer number, balances unchanged. The request carries an idempotency key, and the database refuses to create a second transfer for the same key."

**4. The case queue (45 seconds).** Open Cases.
Say: "Every held transfer opens a case. The seed data includes one scenario per rule: an account drained in quick small transfers, a near-limit amount, a brand-new account moving ₱15,000, and a mule account that received ₱20,000 and passed ₱19,000 straight on." Open one: the window shows where the money is now, and the reason is under it.

**5. Roles and the audit log (90 seconds).** Open the rapid in-and-out case. Write a note → **Escalate**.
Say: "Every action needs a note, and it lands in the audit log with who and when. Now that it is escalated, look: Release and Reject are gone for Andrea. Only a senior can decide an escalated case." **Sign out**, sign in with Sofia's token, `demo-sofia-token-0003` → note → **Reject**.
Say: "Watch the window: rejecting moved the money from suspense back to the sender, as another balanced pair of entries. The status change, the money movement and the log entry committed together. And the log is append-only: a database trigger refuses any update or delete."

**5b. Patterns (optional, 30 seconds).** Still signed in as Sofia, open Patterns (analysts do not see it).
Say: "These are patterns across many transfers: many people paying one account, money passed straight on, held money by institution pair, and a read-only watchlist of the highest-scoring completed transfers."

**6. The proof (60 seconds).** Show `tests/test_safeguards.py` or run `pytest -v`.
Say: "The part I care most about is that each safeguard has a test that fails if you remove it. This one fires 20 transfers at once at an account that can afford ten. Exactly ten succeed and the balance ends at exactly zero. When I first wrote the locking I got a real deadlock from this test, and fixing it taught me the lock has to come before the insert."

## One-minute version

Steps 2, 3 and the Sofia half of step 5. Held transfer, retry, senior rejects, audit log.

## Likely questions

**Walk me through what happens when Maria sends ₱5,000.**
Validate the amount. Open a transaction. Lock both account rows, lowest id first. Insert the transfer with the idempotency key; if the key exists, return the original. Check the balance under the lock. Run the five fraud rules. Post a balanced pair of entries, to the receiver if clean or to suspense if flagged, and open a case if flagged. Commit.

**Why lock in id order?**
Maria→Ben and Ben→Maria at the same moment would each lock their own sender and wait for the other: a deadlock. With a fixed order both ask for the same row first, so one waits and then proceeds.

**Why lock before inserting the transfer?**
The insert has foreign keys to both accounts, which take a weak lock on those rows. Two transfers on the same accounts could both hold the weak lock and both wait to upgrade to the strong one. Taking the strong lock first avoids that. My concurrency test caught it.

**Why store the balance instead of summing the entries?**
You can lock a row; you cannot lock a sum. The stored balance is what `FOR UPDATE` protects. A test checks it always equals the sum of the entries, opening balance included.

**What if the app code has a bug and tries to overdraw?**
The database has `CHECK (balance_centavos >= 0)`. The transaction fails and nothing is saved. Tests prove that too.

**Why whole centavos?**
Floats cannot represent most decimal amounts exactly: 19.99 × 100 is 1998.9999999999998. Money is `BIGINT` centavos everywhere, including the browser's amount parser.

**Why a suspense account instead of just marking the transfer as held?**
If the money stayed with the sender they could spend it while the case is open, and a later release would fail. Moving it keeps double-entry intact at every moment: the entries always sum to zero.

**Why rules and not machine learning?**
Rules are explainable and repeatable: the analyst sees exactly why. There is also a machine-learning score, but it runs beside the rules and never holds anything. It names the factors behind each score, and it was trained on synthetic data, so I treat its numbers with care.

**Why not use an LLM to detect fraud?**
A hold decision must be the same for the same input and explainable afterwards, and transfer data includes text a fraudster controls. So the language model is limited to drafting a case summary for the analyst: off by default, reads only facts already on the page, never acts, and falls back to a template.

**How do you know who took an action?**
From the sign-in token. Each analyst has one, the database keeps only its hash, and every endpoint except the health check and the wallet needs it. The tokens are fixed and public because the data is invented. A real system would use an identity provider with expiry and a second factor.

**What would you do next?**
An identity provider, a separate database role that cannot remove the triggers, a connection pool, and a second person on large releases. The threat model lists what is not defended yet.

**What was the hardest bug?**
The deadlock above. The lesson was that locks you did not ask for (from foreign keys) still count.

## What to be able to explain without looking

- the transfer function and its locking order
- idempotency handling
- why every transfer's entries sum to zero, including held ones
- the five fraud rules and what scam each targets
- who is allowed to take which case action
- where the language model is allowed and why only there
