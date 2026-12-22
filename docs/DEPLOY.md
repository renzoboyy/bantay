# Deploying Bantay

Bantay runs locally with `docker compose up --build`. This guide is the plan for putting it online for free. **It has not been carried out yet**, so treat the provider steps as a starting point and check each provider's current free-tier terms before relying on them.

## What needs hosting

| Part | Needs | Free option |
| --- | --- | --- |
| Web UI (`web/`) | Next.js hosting | Vercel (Hobby plan) |
| API (`app/`) | A long-running Python process, or a container | Render (free web service) from the root `Dockerfile` |
| Database | PostgreSQL 16 | Neon (free plan) |

Vercel alone is not enough: the web UI fits it perfectly, but the API holds database transactions and row locks, which suits a normal server process better than short-lived functions.

Free tiers usually sleep when idle, so the first request after a pause can take a while. For a portfolio link that is acceptable; say so next to the link.

## Order of work

### 1. Database (Neon)

1. Create a project and a database named `bantay`.
2. Copy the connection string. It looks like `postgresql://user:password@host/bantay?sslmode=require`.
3. Keep it out of the repo. It goes into the API host's environment settings only.

### 2. API (Render)

1. New **Web Service** → connect the GitHub repo → runtime **Docker** (it uses the root `Dockerfile`).
2. Environment variables:
   - `DATABASE_URL` = the Neon connection string
   - `CORS_ORIGINS` = the Vercel URL from step 3, for example `https://bantay.vercel.app` (set it after step 3, then redeploy)
3. Deploy. On first start the container seeds the empty database, then serves on port 8000.
4. Check `https://<your-api>/health` returns `{"status":"ok"}`.

### 3. Web UI (Vercel)

1. New project → import the GitHub repo → **Root Directory** `web`.
2. Environment variable: `NEXT_PUBLIC_API_URL` = the API's public URL from step 2. It is baked in at build time, so redeploy after changing it.
3. Deploy, then go back and set `CORS_ORIGINS` on the API to this site's URL.

### 4. Check it end to end

- The case queue loads with the seeded cases.
- A ₱48,000 transfer from Send money is held and appears in the queue.
- Escalate as an analyst, release as a senior.

Then add the live link to the README's first screen and to the resume.

## Before making it public

- **Anyone with the link can act as any analyst**, because the demo tokens are public. That is fine for synthetic data, but say it on the page, and reset the data now and then: `python -m scripts.seed` with `DATABASE_URL` pointing at the hosted database.
- **Leave the language-model summary off** (`BANTAY_LLM_SUMMARY` unset) on a public deployment. With it on, every visitor's page view would spend from your API key.
- **Never commit a connection string or API key.** `.env` is already in `.gitignore`.

## If Azure later

The same two containers run on Azure Container Apps with Azure Database for PostgreSQL. That costs money, so it is a deliberate step, not the default.
