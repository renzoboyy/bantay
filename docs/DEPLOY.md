# Deploying Bantay

Bantay runs locally with `docker compose up --build`. This guide puts it online for free. **It has been live since 2026-12-25** at https://bantay-rosy.vercel.app, with the API at https://bantay-api.vercel.app. The free-plan terms were checked on 2026-12-24.

## What needs hosting

| Part | Where | Why it fits |
| --- | --- | --- |
| Web UI (`web/`) | Vercel, first project | Next.js |
| API (`app/`) | Vercel, second project, same repo | [It runs FastAPI as one function](https://vercel.com/docs/frameworks/backend/fastapi), and its [free plan includes a daily schedule](https://vercel.com/docs/cron-jobs/usage-and-pricing), which does the reset |
| Database | Neon free plan, Singapore | PostgreSQL with 1 GB of storage and [room for about 105 connections](https://neon.com/docs/connect/connection-pooling); the "20 at once" attack needs 21 |

An earlier version of this plan put the API on Render. Its free service sleeps after 15 minutes without visitors and can take about a minute to wake, which is too long for someone who opened a portfolio link. Every transaction and lock here starts and ends within one request, so a function suits the API too.

The database also sleeps when idle, so the first request after a pause is a little slower.

## Order of work

### 1. Database (Neon)

1. Create a project in the **AWS Asia Pacific (Singapore)** region. The default database, `neondb`, is fine. The live one runs PostgreSQL 18, while Docker Compose runs 16.
2. Copy the **direct** connection string, the one without `-pooler` in its host name. The reset and its lock do not work through the pooler.
3. Keep it out of the repo. It goes into the API project's environment settings. `neon init` also leaves a copy in `.env.local`, which git ignores, and creates a `package.json` and `neon.ts`: delete those two, because the API is Python and does not use them.

### 2. API (Vercel)

1. New project → import the GitHub repo → keep the root directory as it is. `vercel.json` sets the Singapore region and the daily schedule.
2. Environment variables, for Production only:
   - `DATABASE_URL` = the Neon connection string
   - `CRON_SECRET` = a long random text. Vercel sends it with the daily request
   - `BANTAY_ANALYST_TOKENS` = three long random texts, separated by commas
   - `CORS_ORIGINS` = the web UI's address from step 3 (set it after step 3, then redeploy)
3. Deploy, then fill the empty database by asking for the first reset yourself, with the same secret: `curl -H "Authorization: Bearer $CRON_SECRET" https://<your-api>/reset`
4. Check `https://<your-api>/health` returns `{"status":"ok"}`.

### 3. Web UI (Vercel)

1. New project → import the same repo → **Root Directory** `web`.
2. Environment variable: `NEXT_PUBLIC_API_URL` = the API's address from step 2. It is baked in at build time, so redeploy after changing it.
3. Deploy, then go back and set `CORS_ORIGINS` on the API to this site's address.

### 4. Check it end to end

- The wallet on the front page works on a phone, from the scam message to the decision, and all four attacks run.
- The case queue loads with the seeded cases, signed in with a private token.
- A ₱48,000 transfer from Send money is held and appears in the queue.
- Escalate as an analyst, release as a senior.
- The day after, the API's log shows a `200` for `/reset`.

Then add the live link to the README's first screen and to the resume.

## Good to know once it is public

- **Share the front page.** It needs no sign-in, and each visitor gets their own copy.
- **The data resets every day**, between 04:00 and 05:00 in Manila. A wallet open at that moment closes and says so, and Start over opens a new one.
- **The published tokens do not work on a hosted database.** Only the three in `BANTAY_ANALYST_TOKENS` do.
- **Leave the language-model summary off** (`BANTAY_LLM_SUMMARY` unset). With it on, every analyst's page view would spend from your API key.
- **Never commit a connection string, token or API key.** `.env` is already in `.gitignore`.

## If Azure later

The same two containers run on Azure Container Apps with Azure Database for PostgreSQL. That costs money, so it is a deliberate step, not the default.
