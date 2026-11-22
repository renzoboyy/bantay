# Bantay

A simulated instant-transfer ledger with fraud monitoring. *Bantay* is Filipino for "guard".

> **Synthetic data only.** Bantay is a learning and portfolio project. It uses no real money, accounts or personal data, and has no affiliation with or branding from BSP, InstaPay or any bank. Every institution and person in it is invented.

When Maria sends ₱5,000 to Ben, Bantay:

1. **moves the money correctly** with double-entry bookkeeping,
2. **never does it twice and never lets her overspend**, even with retries and many transfers at once,
3. **judges whether it looks like a scam** with four explainable rules,
4. **holds suspicious transfers** in a suspense account until a human analyst releases or rejects them, and
5. **logs every analyst action** in an audit log that cannot be edited.

![Case queue](docs/img/case-queue.jpg)

| Case page | Send money |
| --- | --- |
| ![Case page](docs/img/case-page.jpg) | ![Send money](docs/img/send-money.jpg) |

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and nothing else.

```bash
git clone https://github.com/renzoboyy/bantay.git
cd bantay
docker compose up --build
```

Then open:

- **http://localhost:3000** the web UI (case queue, case pages, send money)
- **http://localhost:8000/docs** the API, with a page to try every endpoint

**Sign in** with one of these demo analyst tokens (also in [`.env.example`](.env.example)). They are public on purpose: the data is synthetic, so there is nothing to protect.

| Analyst | Role | Token |
| --- | --- | --- |
| Andrea | analyst | `demo-andrea-token-0001` |
| Miguel | analyst | `demo-miguel-token-0002` |
| Sofia | senior | `demo-sofia-token-0003` |

The first start fills the database with 25 invented accounts, about 90 ordinary transfers and one fraud scenario per rule, so the case queue already has cases in it.

To start again from fresh data: `docker compose exec api python -m scripts.seed`

## Try these

| Do this | What it shows |
| --- | --- |
| **Send money:** any sender, any receiver, ₱1,000 | A normal transfer completes at once |
| **Send money:** ₱48,000 | Held: the amount is within 10% of the ₱50,000 limit. The sender's balance drops, the receiver's does not |
| Press **Retry the same request** | Idempotency: same transfer number, balances do not move again |
| **Send money:** ₱60,000 | Refused: over the limit |
| Send ₱100 from the same sender six times quickly | The sixth is held by the velocity rule |
| **Case queue:** signed in as Andrea, open a case, write a note, **Escalate** | The case moves to Escalated; Release and Reject are now disabled for Andrea |
| **Sign out**, sign in with Sofia's token, then **Release** | The money reaches the receiver and the audit log shows who did what and why |

## How it works

| Part | Where | What it does |
| --- | --- | --- |
| Ledger | [`app/ledger.py`](app/ledger.py) | The only code that moves money. Locks, idempotency, balance check, double-entry posting |
| Fraud rules | [`app/fraud.py`](app/fraud.py) | Velocity, near limit, new account, rapid in-and-out. Each gives a plain-language reason |
| Cases | [`app/cases.py`](app/cases.py) | Hold, escalate, release, reject. Role rules and the audit log |
| Case summary | [`app/summary.py`](app/summary.py) | A short summary of a case. A template by default; optionally drafted by a language model |
| API | [`app/main.py`](app/main.py) | FastAPI endpoints over the three modules above |
| Database | [`db/schema.sql`](db/schema.sql) | PostgreSQL tables, constraints and append-only triggers |
| Web UI | [`web/`](web) | Next.js: case queue, case page, send money |
| Seed data | [`scripts/seed.py`](scripts/seed.py) | Invented accounts, traffic and fraud scenarios |

The design in one paragraph: the database enforces what it can (no negative balances, unique idempotency keys, append-only history), and the transfer function does the rest inside one transaction. It locks both account rows in a fixed order, claims the idempotency key, checks the balance, runs the fraud rules, and posts a balanced pair of ledger entries. A flagged transfer's money goes to a suspense account instead of the receiver, and a case is opened. An analyst's decision later moves it on or back with another balanced pair.

## Documentation

| Document | What is in it |
| --- | --- |
| [`SPEC.md`](SPEC.md) | One-page spec: purpose, core flow, requirements R1–R8, scope |
| [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) | Each requirement with its acceptance criteria and the tests that prove it |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Diagrams: components, the transfer step by step, case states, data model |
| [`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md) | The build steps and the design decisions made up front |
| [`DECISIONS.md`](DECISIONS.md) | Decision log: what was built, why, what was rejected |
| [`GLOSSARY.md`](GLOSSARY.md) | InstaPay, PESONet, idempotency, double-entry in my own words |
| [`docs/DEMO.md`](docs/DEMO.md) | A five-minute demo script and likely questions with answers |
| [`docs/DEPLOY.md`](docs/DEPLOY.md) | How to put it online on free hosting |

## Develop and test

```bash
docker compose up -d db                 # just the database
python -m venv .venv
.venv\Scripts\activate                  # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest                                  # 44 tests, against a separate bantay_test database
python -m scripts.seed                  # reset the dev database with synthetic data
uvicorn app.main:app --reload           # API on http://localhost:8000
```

```bash
cd web
npm install
npm test                                # peso parsing tests
npm run dev                             # UI on http://localhost:3000
```

Every pull request runs both test suites and the production web build in GitHub Actions.

The tests in [`tests/test_safeguards.py`](tests/test_safeguards.py) are worth reading first. Each one fails if its safeguard is removed from the ledger: 20 simultaneous transfers that would overdraw an account, opposite transfers that would deadlock, the same request sent eight times at once.

## Optional: language-model case summary

The case page shows a short summary of each case. By default it is a fixed template. To have a language model draft it instead, create a `.env` file next to `docker-compose.yml`:

```
BANTAY_LLM_SUMMARY=1
ANTHROPIC_API_KEY=your-key
```

The model only reads facts already shown on the case page and its text is only displayed. It has no part in moving money or in deciding whether a transfer is held. If the key is missing or the call fails, the template is shown instead. Why it is limited to this is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#where-a-language-model-fits-and-where-it-does-not).

## Status

Phases 1–3 are done: ledger, fraud rules, case management, web UI, tests, CI. Still to come: an ML risk score with top-factor explanations (R8), a supervisor dashboard across institutions (R7), and a public deployment.
