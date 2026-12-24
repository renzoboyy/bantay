# Operations and maintenance

For whoever runs Bantay. It covers one computer with Docker; [DEPLOY.md](DEPLOY.md) covers putting it online.

## Start, stop, reset

| To | Run |
| --- | --- |
| Start everything | `docker compose up --build` |
| Start in the background | `docker compose up --build -d` |
| Stop, keeping the data | `docker compose down` |
| Reset to fresh demo data | `docker compose exec api python -m scripts.seed` |
| Stop and delete the data | `docker compose down -v` |

A reset erases every transfer, case and audit entry. It builds the new demo data beside the old and swaps it in at the end, so the app keeps working and a reset that fails changes nothing. The append-only triggers do not prevent it, because it drops the tables and does not edit them. Online, `GET /reset` does the same once a day, see [DEPLOY.md](DEPLOY.md).

The web UI is on port 3000, the API on 8000 and PostgreSQL on 5432. All three answer only to this computer.

## Settings

Set these in the environment, or in a `.env` file next to `docker-compose.yml`, which Git ignores.

| Name | Used by | Default | Meaning |
| --- | --- | --- | --- |
| `DATABASE_URL` | API, seed | The local database | Where the data is |
| `CORS_ORIGINS` | API | `http://localhost:3000` | Web addresses allowed to call the API, separated by commas |
| `BANTAY_ANALYST_TOKENS` | Seed | The published tokens if `DATABASE_URL` is not set, otherwise random ones nobody knows | Sign-in tokens for Andrea, Miguel and Sofia, separated by commas |
| `CRON_SECRET` | API | None | The secret `GET /reset` asks for. Without it that endpoint is closed |
| `NEXT_PUBLIC_API_URL` | Web | `http://localhost:8000` | Where the browser finds the API. Fixed when the web UI is built |
| `BANTAY_LLM_SUMMARY` | API | `0` | `1` lets a language model draft case summaries |
| `ANTHROPIC_API_KEY` | API | None | Needed only when the setting above is `1` |
| `BANTAY_SUMMARY_MODEL` | API | See `app/summary.py` | Which model drafts them |
| `TEST_DATABASE_URL` | Tests | `bantay_test`, locally | Erased at the start of every test run, so never point it at real data |

Docker Compose sets `BANTAY_ANALYST_TOKENS` to the published tokens, and passes on the two summary settings, `BANTAY_LLM_SUMMARY` and `ANTHROPIC_API_KEY`. The others need a line in `docker-compose.yml`.

## Is it healthy?

`GET /health` answers `{"status":"ok"}` when the API can reach the database. For the money itself, open the database:

```bash
docker compose exec db psql -U bantay
```

Each of these should return 0:

```sql
-- Transfers whose entries do not balance
SELECT count(*) FROM (
  SELECT transfer_id FROM ledger_entries GROUP BY 1 HAVING sum(amount_centavos) <> 0
) unbalanced;

-- Accounts whose stored balance disagrees with their entries
SELECT count(*) FROM accounts a WHERE balance_centavos <>
  (SELECT coalesce(sum(amount_centavos), 0) FROM ledger_entries WHERE account_id = a.id);

-- Suspense compared with the transfers now held
SELECT (SELECT balance_centavos FROM accounts WHERE kind = 'suspense')
     - (SELECT coalesce(sum(amount_centavos), 0) FROM transfers WHERE status = 'held');
```

If one does not, stop the API, take a backup, and find the transfer involved before changing anything. Correct it with a new transfer and never by editing an entry.

Logs: `docker compose logs -f api`. A failed score or a failed model summary is logged as a warning. The transfer or page still works.

## Back up and restore

```bash
docker compose exec -T db pg_dump -U bantay -Fc bantay > bantay.dump
```

Restore into a new database first, and check it there:

```bash
docker compose exec -T db createdb -U bantay bantay_restore
```

```bash
docker compose exec -T db pg_restore -U bantay -d bantay_restore < bantay.dump
```

Run the three checks above against `bantay_restore` before relying on it.

## Common problems

| What you see | Likely cause | What to do |
| --- | --- | --- |
| A port is already in use | Another program, or a second copy of Bantay | Stop it, or change the left-hand port in `docker-compose.yml` |
| The page loads but shows no data | The API is not running, or its address is not in `CORS_ORIGINS` | Check `/health`, then that setting |
| Signed out with "Sign in with a valid analyst token" | The token is wrong, or the data was reset with other tokens | Sign in again with a token from the README |
| A new safeguard in `schema.sql` has no effect | The database was created before it | Reset the data |
| Scores are missing on some transfers | Scoring failed after the transfer | Read the API log. The transfer itself is safe |

## Changing it

1. Make a branch. `main` accepts only pull requests with passing tests.
2. Change the code, and add a test that fails without the change if it protects money or decisions.
3. Update the document that describes it. [The index](README.md) says which.
4. Merge when the checks pass.

**Changing the database.** There are no migrations. The schema is applied when the data is reset, which suits a demo with disposable data. Before Bantay ever holds data worth keeping, it needs a migration tool.

**Changing a fraud rule.** The thresholds are constants at the top of `app/fraud.py`. A new rule needs a reason an analyst can read, a test that it fires, and a test that ordinary transfers pass.

**Retraining the score.** Run `python -m scripts.generate`, then `python -m scripts.train`, with `requirements-dev.txt` installed. This rewrites `app/model.json`. Give it a new version, so that old scores stay beside the new ones.

**Updating dependencies.** Python versions are in `requirements.txt` and web versions in `web/package-lock.json`. Update, run both test suites, then try a transfer and a case by hand.
