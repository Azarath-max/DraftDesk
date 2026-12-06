# Render deployment guide (backend)

Step-by-step for deploying the DraftDesk backend to Render.

## 1. Create the web service

- Dashboard → **New** → **Web Service** → connect repo `Azarath-max/DraftDesk`.
- **Root directory:** `backend`
- **Runtime:** Docker (builds from `backend/Dockerfile`).

## 2. Build and start

- Docker build uses `backend/Dockerfile` (installs requirements, runs uvicorn).
- **Start command** (override the Dockerfile CMD):

```sh
sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT"
```

- Render injects `$PORT` automatically.

## 3. Environment variables

| Key | Value |
| --- | --- |
| `DATABASE_URL` | Postgres connection string with pgvector (internal) |
| `SECRET_KEY` | 32+ char random string |
| `GEMINI_API_KEY` | Google AI Studio key |
| `CORS_ORIGINS` | JSON array string with the Vercel frontend origin, e.g. `["https://<your-app>.vercel.app"]` |
| `INBOUND_WEBHOOK_SECRET` | Shared secret for `POST /api/v1/inbound`; empty disables the endpoint |
| `ALLOWED_EMAIL_DOMAINS` | Optional company domains allowed to register/sign in, e.g. `acme.com,acme.co.uk`; empty allows any email |
| `FORWARDED_ALLOW_IPS` | `*` so uvicorn trusts Render's proxy and rate limits key on the real client IP |

> **Format note:** `CORS_ORIGINS` must be a JSON array string (e.g. `["https://x.vercel.app"]`), not a plain comma-separated string — plain strings cause a pydantic-settings parse error at startup.

> **Company email note:** `ALLOWED_EMAIL_DOMAINS` also accepts a JSON array. The allowlist is
> enforced on both registration and login, and the login page shows the first allowed domain as
> a hint via the public `GET /api/v1/auth/config`. Existing accounts outside the list are locked
> out until you add their domain, so set it before opening the workspace to a buyer.

> **Client IP note:** the app reads the TCP peer (`request.client`) and never trusts
> `X-Forwarded-For` itself. On Render the container is reachable only through Render's proxy,
> so set `FORWARDED_ALLOW_IPS=*`; uvicorn then rewrites `request.client` to the real client IP.
> Without it, every request looks like it came from the proxy and the per-IP rate limits act as a
> single global limit. Never set `*` on a host whose port is directly exposed to the internet.

## 4. Postgres

- Add a Render Postgres (or use an external Postgres with pgvector).
- Put its connection string into `DATABASE_URL`.

## 5. Deploy and verify

- Create the service, deploy, wait for the health check at `https://<service>.onrender.com/health`.
- If you change env vars after deploy, redeploy.

## 6. Wire up the frontend

- Vercel: set `VITE_API_URL` to the Render public URL (no trailing `/api/v1` — the app appends `/api/v1`).
- Backend `CORS_ORIGINS` must include the Vercel domain.

## Notes

- The review-SLA clock and audit trail are DB-backed; migrations run on deploy.
- No email is sent automatically — `approved` means a human accepted the draft.
