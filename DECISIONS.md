# Decisions log

3-4 lines per session: what was built, why, and what was rejected.

## 2026-11-12
- Named the project Bantay (Filipino for "guard/watch") and created the repo.
- Using Docker Compose for Postgres so there is no local Postgres install to manage.
- Wrote the glossary (InstaPay, PESONet, idempotency, double-entry) and checked it against sources. Biggest correction: an idempotency key belongs to the user's manual send, not to matching transfer details, so two identical transfers on purpose are two transfers.
- Ledger schema: four tables (institutions, accounts, transfers, ledger_entries). Each account stores its balance so Phase 2 can lock the row and stop double-spending; a test will check it always equals the sum of its entries. Rejected calculating balances only from entries (slower, and you can't lock a sum).
- Plain SQL with psycopg instead of an ORM, so transactions, locking and constraints stay visible. Zero-sum is enforced in code and tests for now, not by a DB trigger.
- Switched to branch + pull request for every step, with CI running the tests on each PR, and I review and merge.
- Break test: without `CHECK (balance_centavos >= 0)`, Postgres happily saved an account at −₱100. With it, the insert was rejected and nothing was saved.

## 2026-11-15
- Built Phases 1 to 3 in one long session: transfer function, idempotency, locking, limit, fraud rules, case queue, audit log, web UI, Docker stack and docs. Phase 4 (ML score, supervisor dashboard) stays for January.
- Changed the workflow to merge on green CI without a manual review.
- Lock first, then claim the idempotency key. The first version did it the other way round and deadlocked under the concurrency test: the insert's foreign keys take a weaker lock on the account rows, and two transfers upgrading from it at once block each other.
- Held money goes to a suspense account instead of staying with the sender. Rejected holding without moving money, because the sender could spend it while the case is open and a release could then fail.
- Fraud rules run inside the transfer transaction, under the sender's lock. Rejected a background job after commit (a fast second transfer could get out first) and a weighted score (that is what the Phase 4 ML score is for; rules stay explainable).
- Two analyst roles. Any analyst can act on an open case; only a senior can release or reject an escalated one. Analysts sign in with a fixed demo token (see the Phase 4 entry below).
- Ledger entries and the audit log are append-only by database trigger, so even a careless query cannot rewrite history.
- A language model is allowed in exactly one place: drafting a case summary for the analyst, off by default, with a template fallback. Rejected using one for scoring or decisions: not repeatable, not explainable enough, and it can be steered by text that fraudsters control.
- Deployment stays local for now. Rejected Azure for the moment because it costs money; the deploy guide describes a free route instead.

## 2026-11-22
- Went through a four-round design review of Phases 1–3 and Phase 4. The goal is now explicit: a strong portfolio piece in cybersecurity and fraud detection, and something I can defend line by line. The live link moves to after Jan 3.
- Closed the gaps the review found: refusals after the key is claimed are saved, so a retry can't probe for funds; a 10-minute rolling sum stops splitting ₱200,000 into ₱44,999 pieces; opening balances come through the ledger from a `funding` account so the whole ledger sums to zero; an escalated case needs a second person; analysts sign in with hashed demo tokens instead of a header. Rejected auto-releasing old cases (it rewards waiting out the analyst).
- The ML score runs in shadow mode: it ranks transfers and explains its top factors but never holds anything, because rules stay the explainable decision. Logistic regression served in plain Python from a committed coefficients file. Rejected a bigger model and an accuracy figure (meaningless when fraud is rare); I'll report top-20 precision, recall, and frauds no rule caught.
- The supervisor dashboard is for seniors only, with no new role.
- Built the plan the same day: funding account, saved refusals, rolling sum, second person on escalations, case aging, analyst tokens, the training generator, the score and the dashboard, each as its own PR. The test database name became configurable first, so two branches could run their tests at the same time without dropping each other's schema.
- The first model's held-out numbers: 100% precision in the top 20, 65.5% recall, and 23 frauds that no rule caught, against 36.5% precision and 34.5% recall for the rules alone. "First payment to this receiver" carries most of the weight, partly because my generator's ordinary customers rarely pay anyone new. That is the first thing to fix if the numbers are ever meant to be believed.
- Features are computed "as of" the transfer (only rows with a lower id) by one query that training and serving share. Rejected storing a separate training CSV: the classic way a fraud model breaks in production is computing a feature one way offline and another way live.
- Model v2: the first model leaned on "first payment to this receiver" because my generator made every fraud a new payee and almost no ordinary payment one. Gave ordinary customers more new payees, made half the mule networks established, sent the test's splitting to a known payee, and stopped counting "sent more than arrived" as pass-through. Recall dropped from 65.5% to 50.9%; I'd rather defend the lower number.

## 2026-12-22
- Finished the system instead of adding to it. Four additions passed the test "is it incomplete without this": sign-in on every endpoint, zero-sum checked by the database, an account page, and transfer search. Rejected customer logins, notifications, disputes and reports: each is a second product and shows nothing new about fraud handling.
- Zero-sum moved into a deferred trigger, checked at commit. Checking on each insert is impossible, because the first of two entries is always unbalanced. This reverses the November choice to keep it in code and tests only.
- Wrote the threat model and fixed what it exposed: a database with a public password open to the local network, `TRUNCATE` slipping past the append-only triggers, editable fraud reasons, and containers running as root. What stays undefended is listed there, including that one analyst can send money and release the hold.
- Removed each safeguard in a copy of the code to see whether its test noticed. Twelve of thirteen did. The senior-only check was covered by another rule, so I added a test that isolates it.
- Redesigned every screen around one question: where is the money now? The case page shows a window with three openings, sender, suspense and receiver, and the money slides when a case is decided. Chosen from four sketches. Rejected a UI library and charts, because an analyst needs the evidence and the reason, not decoration.
- Reviewing the new Send money page showed a gap in how it used idempotency: after a lost reply it made a new key, so pressing Send again could pay twice. It now repeats the unanswered request with its own key. The ledger was right all along; the client was throwing away what makes it safe.

## 2026-12-23
- Added a public demo at `/demo`, because the analyst's queue is a job few people have seen, while everyone has had a scam text. The visitor sends the money, sees it held, then decides the case. Rejected an online shop as the setting: the shop would distract from the transfer.
- Each visit gets two accounts of its own on the real ledger, one transfer and one decision. Rejected a shared demo account, which the first visitor would empty, and a pretend version in the browser, which would prove nothing.
- The visit id is also the idempotency key of its transfer, so pressing Send twice cannot send twice.
- Visitors cannot type a note, because the audit log cannot be edited. The published analyst tokens now work only on a local database, so forgetting a setting locks a hosted copy instead of opening it.
- Replaced that demo the same day. It was a story to click through, with one fixed amount and the technical work hidden until the end. The front page is now an e-wallet people can use freely, with Bantay as a panel that shows what it did with their own transfer.
- The panel shows notes the ledger takes while it runs, not an animation made up in the browser. The code and test names on it are checked against the source, so they cannot go stale.
- Added four attacks because failing to break something is more convincing than being told it is safe. Each starts from a new side account, so earlier tries never change the result.
- The wallet has its own brand and is not modelled on a real one. A public copy of a real wallet with a scam message in it could be mistaken for the real thing.

## 2026-12-24
- Built the daily reset for the public wallet. The new data is built beside the old and swapped in at the end, because the first way, wiping and then refilling, would have shown visitors errors and lost everything if it stopped halfway.
- My first swap deadlocked with visitors' transfers as soon as I tested it under real traffic. Each request now holds a shared lock and the swap waits for them, so a request sees the old data or the new, never both.
- Changed the hosting plan from Render to Vercel for the API. Render's free service can take about a minute to wake, and nobody waits that long for a portfolio link. Rejected a GitHub Actions schedule for the reset, because GitHub switches it off after 60 days without a commit.

## 2026-12-25
- Put Bantay online: both apps on Vercel, the database on Neon. The first reset filled the empty database in about four seconds, and the scam, the three other attacks and an escalated case all behaved on the live site as they do in the tests.
- The API connects to Neon's direct address, because the reset sets options and holds a lock that the pooler does not support.
- Kept Neon's generated `neon.ts` and `package.json` out of the repo. The API is Python, and a `package.json` beside it could confuse the build.
