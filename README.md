# DraftDesk

**AI drafts. Human decides.**
A support inbox where Gemini classifies and drafts replies from your knowledge base, but nothing is sent until an agent approves it.

## Status

- [x] Day 1 — backend foundation (FastAPI, SQLAlchemy, Alembic, JWT auth, pytest, Docker Compose)
- [x] Day 2 — tickets + knowledge base CRUD
- [x] Day 3 — Gemini triage + drafts with citations
- [x] Day 4 — React frontend
- [x] Day 5 — approval flow + audit trail
- [x] Day 6 — dashboard + review SLA
- [x] Day 7 — testing depth (98 tests; coverage gate ≥95%)
- [x] Day 8 — GitHub Actions CI (green on push to `master`)
- [ ] Day 9 — deploy (prep done; deploy pending Render + Vercel)
- [ ] Day 10 — polish + demo (prep done; demo pending)

## Layout

```
D:\DraftDesk
├── .github/workflows/ci.yml
├── backend/
│   ├── app/          # FastAPI application
│   ├── migrations/   # Alembic revisions
│   ├── tests/        # pytest suite
│   ├── Dockerfile
│   └── .env.example
├── frontend/         # React + Vite + Tailwind
│   └── src/
└── docker-compose.yml
```

## Frontend setup

```powershell
cd D:\DraftDesk\frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173`. If Vite reports that 5173 is busy, it moves to `http://localhost:5174`; the backend CORS allowlist includes both dev ports. On Windows PowerShell, `npm.cmd` avoids the `Activate.ps1`-style execution-policy error that affects `npm.ps1`.

Pages: `/login`, `/dashboard`, `/tickets`, `/tickets/:id`, `/knowledge`. `/dashboard` is the default authenticated page. The JWT is stored in `localStorage` under `draftdesk_token` and sent as a Bearer header by `src/api.js`.

The UI uses a small component layer in `src/index.css` (`ds-card`, `ds-input`, `ds-btn-*`, `ds-tag-*`) so pages stay compact and visually consistent. Palette: warm canvas, white surfaces, near-black ink, hairline borders, muted status colors — no gradients or decorative noise.

## Local database

Local dev uses Postgres with pgvector via Docker Compose (`draftdesk-db-1`, port 5432). Start it from the project root:

```powershell
docker compose up -d db
```
`backend/.env` points at `postgresql+psycopg://draftdesk:draftdesk@localhost:5432/draftdesk`. Apply schema changes with `alembic upgrade head` from `backend/`.

Tests use a separate `draftdesk_test` database on the same container. Create it once:
```powershell
docker exec draftdesk-db-1 createdb -U draftdesk draftdesk_test
```

SQLite cannot do pgvector search, so it is not a viable fallback from Day 3 onward.

## AI configuration

`backend/.env` needs `GEMINI_API_KEY` (Google AI Studio). Optional overrides: `GEMINI_MODEL`, `GEMINI_EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS`. Triage failures return **502** with a readable detail rather than crashing the request.

## Local setup

```powershell
cd D:\DraftDesk\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# replace SECRET_KEY with the output of:
python -c "import secrets; print(secrets.token_urlsafe(48))"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check app tests migrations
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Why `.\.venv\Scripts\python.exe -m ...` instead of activating? Windows PowerShell may block `Activate.ps1` via execution policy. Calling the venv's Python directly works everywhere, and `-m` runs the installed module without needing scripts on PATH.

If you *do* want activation in this session, run:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

To run the full stack in Docker instead:

```powershell
cd D:\DraftDesk
docker compose up --build
```

Open http://localhost:8000/docs and http://localhost:8000/health.

## Testing

The suite uses the real Postgres test database (`draftdesk_test`) because pgvector is required. Gemini is replaced by a deterministic fake; the Gemini REST client itself is tested with `httpx.MockTransport`, so no network or API key is needed.

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pytest -q --cov=app --cov-report=term-missing
.\.venv\Scripts\python.exe -m ruff check app tests migrations
```

Current result: **98 passed**, coverage gate passed (**99.82%** at last run, ≥95% required). Coverage is a signal, not the goal — the added tests target failure paths (bad JWTs, AI outages, ownership violations, failed embeddings) and exact SLA boundaries.

## CI

`.github/workflows/ci.yml` runs on pushes to `master`, pull requests, and manual dispatch.

- **Backend job** — starts a `pgvector/pgvector:pg17` service, creates separate test and migration databases, applies and reverses every Alembic revision, runs Ruff, then runs pytest with `--cov-fail-under=95`.
- **Frontend job** — uses `npm ci`, builds the Vite app, and audits production dependencies at `--audit-level=high`.

Latest run: **success** (run `46772892441`) — both jobs green. The workflow lives at `.github/workflows/ci.yml`; the repo is initialized and pushed to GitHub (`github.com/Azarath-max/DraftDesk`).

## Deploy (Day 9)

Targets: **Render** (backend) + **Vercel** (frontend).

### Backend on Render

- Create a **Web Service** from the repo, root directory `backend`, runtime **Python 3** (or Docker — `backend/Dockerfile` is provided).
- Build/start: `pip install -r requirements.txt` → `alembic upgrade head` → `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Environment variables: `DATABASE_URL` (your Render Postgres / external Postgres with pgvector), `SECRET_KEY` (32+ chars), `GEMINI_API_KEY`.
- Add the Vercel frontend origin to `CORS_ORIGINS` (comma-separated), e.g. `https://<your-app>.vercel.app`.

### Frontend on Vercel

- Root directory: `frontend`.
- Build command: `npm run build`; output directory: `dist`.
- Environment variable: `VITE_API_URL=https://<your-render-app>.onrender.com` (no trailing `/api/v1` — the app appends `/api/v1`).

### Deploy order

1. Push to GitHub (already initialized locally — see Day 8 notes).
2. Deploy backend on Render, set env vars, deploy.
3. Deploy frontend on Vercel with `VITE_API_URL` pointing at the Render URL.
4. In the running app, register/login and triage a ticket to confirm the full loop against the live URLs.

## Demo (Day 10)

End-to-end flow to demo the core product rule: **AI drafts, human decides.**

1. Start the stack: `docker compose up -d db`, backend venv + `alembic upgrade head` + `uvicorn`, frontend `npm run dev`.
2. Register an account, add a knowledge document (e.g. refund policy).
3. Create a ticket, run triage → Gemini drafts with citations → status `awaiting_review`.
4. Approve or reject from the ticket detail; audit trail records the human action.
5. Watch the dashboard: SLA states, deadlines, at-risk flags.

Live demo once Render + Vercel are up: same steps against the deployed URLs (`VITE_API_URL` → Render API, backend `CORS_ORIGINS` → Vercel frontend).

No message is ever sent automatically — approval means a human accepted the draft; delivery is intentionally out of scope.

## API

### Auth
| Method | Path | Description |
| --- | --- | --- |
| GET | `/health` | Liveness check |
| POST | `/api/v1/auth/register` | Create account |
| POST | `/api/v1/auth/login` | Get bearer token |
| GET | `/api/v1/auth/me` | Current user (protected) |

### Dashboard (protected)
| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/v1/dashboard` | Queue counts, SLA states, and the five nearest deadlines |

### Tickets (all protected)
| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/tickets` | Create a ticket |
| GET | `/api/v1/tickets` | List with `skip`, `limit`, `status`, `priority`, `q` |
| GET | `/api/v1/tickets/{id}` | Ticket detail |
| PATCH | `/api/v1/tickets/{id}` | Change status through allowed transitions |
| DELETE | `/api/v1/tickets/{id}` | Delete ticket |
| POST | `/api/v1/tickets/{id}/triage` | Retrieve KB context, draft reply, set `awaiting_review` |
| POST | `/api/v1/tickets/{id}/approve` | Human approves a draft (`awaiting_review` → `approved`) |
| POST | `/api/v1/tickets/{id}/reject` | Human returns a draft for revision (`awaiting_review` → `rejected`) |
| GET | `/api/v1/tickets/{id}/events` | Audit trail for a ticket |

### Knowledge base (all protected)
| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/knowledge` | Add a document |
| GET | `/api/v1/knowledge` | List with `skip`, `limit`, `q` |
| GET | `/api/v1/knowledge/{id}` | Document detail |
| PATCH | `/api/v1/knowledge/{id}` | Edit title/content |
| DELETE | `/api/v1/knowledge/{id}` | Delete document |

## Design notes

- Passwords are bcrypt-hashed; the hash never leaves the API.
- JWT is stateless and short-lived (60 min by default); no refresh token yet.
- Every ticket/document query includes `owner_id`, so another user's record returns 404.
- Lists share one `Paginated[T]` response shape with a `total` count for pagination.
- Tests use a real Postgres test database because pgvector is required.
- AI output is validated twice: Pydantic checks the shape, then code checks that cited IDs came from retrieved documents.
- Gemini never sends anything: it drafts, and code sets status to `awaiting_review`. Explicit crisis language ("fraud", "lawsuit") forces `urgent` regardless of the model's suggestion.
- Cited knowledge IDs are stored on the ticket (`source_ids`) so the UI can show where a draft came from.
- CORS defaults to the Vite dev origins; set `CORS_ORIGINS` (comma-separated) in `backend/.env` for production.
- Status changes go through a tiny finite-state machine (`routing.py`). E.g. `new → sent` returns **409**, not a silent write.
- Every meaningful change appends an `audit_events` row in the same transaction, with an actor email snapshot and optional detail (e.g. rejection reason).
- Approval sets status to `approved`, not `sent`: no email provider is connected yet, so the app never claims a message left the building.
- The frontend shows only legal actions: Approve/Reject while awaiting review, Regenerate after rejection, and read-only state once approved/sent/resolved.
- AI actions are always drafts requiring human approval — this is the core product rule.
- The review SLA is pure policy in `app/sla.py`: targets are urgent 1h, high 4h, medium 24h, low 72h; untriaged tickets use 24h. At risk means the last 25% of the window.
- The SLA clock starts at ticket creation and stops at human approval. Approved/sent/resolved tickets do not appear in the open queue; a late approval is recorded as breached, not hidden.
- `approved_at` is stored on the ticket so SLA reporting uses the actual human decision time rather than a later row update.
- Daily counts (`approved_today`) use UTC; that is consistent with API timestamps and avoids daylight-saving ambiguity.
