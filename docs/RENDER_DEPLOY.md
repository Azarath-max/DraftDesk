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

> **Format note:** `CORS_ORIGINS` must be a JSON array string (e.g. `["https://x.vercel.app"]`), not a plain comma-separated string — plain strings cause a pydantic-settings parse error at startup.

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
