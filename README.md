# Bantay

A simulated instant-transfer ledger with fraud monitoring. *Bantay* is Filipino for "guard".

**Try it: https://bantay-rosy.vercel.app** No sign-in needed. The data resets every day.

> **Synthetic data only.** Bantay is a learning and portfolio project. It uses no real money, accounts or personal data, and has no affiliation with or branding from BSP, InstaPay or any bank. Every institution and person in it is invented.

When Maria sends ₱5,000 to Ben, Bantay:

1. **moves the money correctly** with double-entry bookkeeping,
2. **never does it twice and never lets her overspend**, even with retries and many transfers at once,
3. **judges whether it looks like a scam** with five explainable rules,
4. **holds suspicious transfers** in a suspense account until a human analyst releases or rejects them,
5. **logs every analyst action** in an audit log that cannot be edited, and
6. **scores every transfer** with a small model that explains its top factors, in shadow mode: it ranks, it never holds.

![Alon Wallet beside Bantay: a ₱48,000 transfer is on hold, and the panel shows the rule that fired](docs/img/wallet.jpg)

![A held case: the money waits in suspense between sender and receiver](docs/img/case-page.jpg)

| After a rejection, the money is back with the sender | Dark mode |
| --- | --- |
| ![A rejected case](docs/img/case-rejected.jpg) | ![The case page in dark mode](docs/img/case-dark.jpg) |

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and nothing else.

```bash
git clone https://github.com/renzoboyy/bantay.git
cd bantay
docker compose up --build
```

Then open:

- **http://localhost:3000** Alon Wallet, an invented e-wallet with Bantay working inside it. Send money, fall for the scam in the inbox, or try to beat it. No sign-in
- **http://localhost:3000/cases** the analyst's web UI
- **http://localhost:8000/docs** the API, with a page to try every endpoint

**Sign in** with one of these demo analyst tokens (also in [`.env.example`](.env.example)). They are public on purpose: the data is synthetic, so there is nothing to protect.

| Analyst | Role | Token |
| --- | --- | --- |
| Andrea | analyst | `demo-andrea-token-0001` |
| Miguel | analyst | `demo-miguel-token-0002` |
| Sofia | senior | `demo-sofia-token-0003` |

The first start fills the database with 25 invented accounts, about 90 ordinary transfers and one fraud scenario per rule, so the case queue already has cases in it.

Updating from an older copy? Run the next command once, because the wallet needs new tables.

To start again from fresh data: `docker compose exec api python -m scripts.seed`

## Try these

| Do this | What it shows |
| --- | --- |
| **Send money:** any sender, any receiver, ₱1,000 | A normal transfer completes at once |
| **Send money:** ₱48,000 | Held: the amount is within 10% of the ₱50,000 limit. The sender's balance drops, the receiver's does not |
| Press **Retry the same request** | Idempotency: same transfer number, balances do not move again |
| **Send money:** ₱60,000 | Refused: over the limit |
| Send ₱100 from the same sender six times quickly | The sixth is held by the velocity rule |
| **Cases:** signed in as Andrea, open a case, write a note, **Escalate** | The case moves to Escalated; Release and Reject are no longer offered to Andrea |
| **Sign out**, sign in with Sofia's token, then **Release** | The money reaches the receiver and the audit log shows who did what and why |

## How it works

| Part | Where | What it does |
| --- | --- | --- |
| Ledger | [`app/ledger.py`](app/ledger.py) | The only code that moves money. Locks, idempotency, balance check, double-entry posting |
| Fraud rules | [`app/fraud.py`](app/fraud.py) | Velocity, near limit, rolling sum, new account, rapid in-and-out. Each gives a plain-language reason |
| Fraud score | [`app/score.py`](app/score.py) | Six features, a logistic regression from [`app/model.json`](app/model.json), the top three factors behind each score |
| Training | [`scripts/generate.py`](scripts/generate.py), [`scripts/train.py`](scripts/train.py) | Labeled synthetic data through the real ledger, then training and evaluation on unseen fraud shapes |
| Cases | [`app/cases.py`](app/cases.py) | Hold, escalate, release, reject. Role rules and the audit log |
| Lookup | [`app/lookup.py`](app/lookup.py) | An account's history, and transfer search |
| Patterns | [`app/dashboard.py`](app/dashboard.py) | Patterns across transfers, for seniors |
| Wallet | [`app/demo.py`](app/demo.py) | The public wallet: a set of accounts for each visitor, the steps behind each transfer, and four attacks to try |
| Case summary | [`app/summary.py`](app/summary.py) | A short summary of a case. A template by default; optionally drafted by a language model |
| API | [`app/main.py`](app/main.py) | FastAPI endpoints over the modules above, and sign-in |
| Database | [`db/schema.sql`](db/schema.sql) | PostgreSQL tables, constraints and append-only triggers |
| Web UI | [`web/`](web) | Next.js: cases, transfers, accounts, patterns, send money |
| Seed data | [`scripts/seed.py`](scripts/seed.py) | Invented accounts, traffic and fraud scenarios |

The design in one paragraph: the database enforces what it can (no negative balances, unique idempotency keys, append-only history), and the transfer function does the rest inside one transaction. It locks both account rows in a fixed order, claims the idempotency key, checks the balance, runs the fraud rules, and posts a balanced pair of ledger entries. A flagged transfer's money goes to a suspense account instead of the receiver, and a case is opened. An analyst's decision later moves it on or back with another balanced pair.

## Documentation

[`docs/README.md`](docs/README.md) lists every document by stage: analysis, requirements, design, data dictionary, API, threat model, tests, operations. Good places to start:

| Document | What is in it |
| --- | --- |
| [User manual](docs/USER_MANUAL.md) | How an analyst or a senior works in it |
| [System analysis](docs/SYSTEM_ANALYSIS.md) | The problem, the users, data flow and use cases |
| [Architecture and design](docs/ARCHITECTURE.md) | How it is put together, with diagrams |
| [Threat model](docs/THREAT_MODEL.md) | What could be attacked, what stops it, and what does not |
| [Test plan and results](docs/TEST_PLAN.md) | What is tested, and whether the tests notice a fault |
| [Decisions](DECISIONS.md) | What was chosen, and what was rejected |

## Develop and test

```bash
docker compose up -d db                 # just the database
python -m venv .venv
.venv\Scripts\activate                  # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest                                  # API tests, against a separate bantay_test database
python -m scripts.seed                  # reset the dev database with synthetic data
uvicorn app.main:app --reload           # API on http://localhost:8000
```

```bash
cd web
npm install
npm test                                # money, time and label tests
npm run dev                             # UI on http://localhost:3000
```

Every pull request runs both test suites and the production web build in GitHub Actions.

The tests in [`tests/test_safeguards.py`](tests/test_safeguards.py) are worth reading first. Each one fails if its safeguard is removed from the ledger: 20 simultaneous transfers that would overdraw an account, opposite transfers that would deadlock, the same request sent eight times at once.

## The fraud score, and how good it is

Every transfer gets a score from 0 to 100% and the three factors that raised it most, for example "First payment from this sender to this receiver". It runs in **shadow mode**: the score is shown on the case page and can reorder the queue, but only the rules hold a transfer. That is how a new model is usually introduced: measure it next to the rules before trusting it with money.

**How it was measured.** [`scripts/generate.py`](scripts/generate.py) runs about 1,700 labeled transfers through the real ledger: ordinary traffic plus five fraud shapes (account takeover, splitting, mule chains, many victims paying one mule, a new account cashing out). The model trains on one variant of each shape and is tested on a different one it never saw. A mule chain has 3 hops in training and 5 in the test. Fan-in has 6 victims of ₱5,000–₱9,000 in training and 12 victims of ₱1,000–₱3,000 in the test. Splitting goes to new receivers in training, but to a payee the sender has paid before in the test.

| On the held-out test set (859 transfers, 57 of them fraud) | Model (v2-2026-11-22) | Rules alone |
| --- | --- | --- |
| Precision in the top 20, about what an analyst reviews in a day | 100% | |
| Precision of everything held | | 21.2% |
| Recall (frauds caught) | 50.9% at a score of 50% or more | 36.8% |
| Frauds the model scored 50%+ that no rule fired on | 22 | |

**What these numbers do not prove.**

- **The model learned my generator.** Every row is synthetic, so the honest claim is narrower than "it catches fraud": it generalises from one shape of each scam to a different shape of the same scam.
- **"First payment to this receiver" is still the strongest feature** (2.5 after scaling, against 1.1 for amount and 0.6 for pass-through). The first model leaned on it at 5.7, because the generator's ordinary customers rarely paid anyone new and every fraud did. Version 2 gives ordinary customers more new payees, makes half the mule networks pay people they have paid before, and sends the test's splitting to a known payee. The weight halved and recall fell from 65.5% to 50.9%: the lower number is the more honest one.
- **One weight points the wrong way.** "Sends in the last 10 minutes" has a negative weight (-0.4), because the generator's ordinary customers also send in quick bursts. Real customers spread their payments out. Velocity stays a rule for that reason.
- **Pass-through means passing on, not sending more.** The out/in feature is the share of what just arrived that is going straight out. Sending more than arrived counts as 0, because that is the sender's own money.
- **Accuracy is not reported.** About 6% of rows are fraud, so a model that always says "not fraud" would score 94% and catch nothing.

To retrain: `pip install -r requirements-dev.txt`, `python -m scripts.generate`, `python -m scripts.train`. That rewrites `app/model.json`, metrics included.

## Optional: language-model case summary

The case page shows a short summary of each case. By default it is a fixed template. To have a language model draft it instead, create a `.env` file next to `docker-compose.yml`:

```
BANTAY_LLM_SUMMARY=1
ANTHROPIC_API_KEY=your-key
```

The model only reads facts already shown on the case page and its text is only displayed. It has no part in moving money or in deciding whether a transfer is held. If the key is missing or the call fails, the template is shown instead. Why it is limited to this is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#where-a-language-model-fits-and-where-it-does-not).

## Status

Requirements R1 to R10 are built and tested. Bantay runs locally; there is no public deployment.

## License

[MIT](LICENSE)
