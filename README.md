# DraftDesk

**AI drafts. Human decides.**
A support inbox where Gemini classifies and drafts replies from your knowledge base, but nothing is sent until an agent approves it.


## Layout

```
D:\DraftDesk
├── .github/
│   ├── workflows/ci.yml
│   └── dependabot.yml
├── backend/
│   ├── app/          # FastAPI application
│   ├── migrations/   # Alembic revisions
│   ├── tests/        # pytest suite
│   ├── Dockerfile
│   └── .env.example
├── docs/             # deployment, demo, and security study notes
├── frontend/         # React + Vite + Tailwind
│   └── src/
└── docker-compose.yml
```

New to the codebase? Read [`docs/CODEBASE_TOUR.md`](docs/CODEBASE_TOUR.md) for a plain-English
walkthrough of every backend module, migration, frontend page, and request flow.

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

## Admin appointment (manual)

Admin access is granted manually in the database. There is no admin-management UI/API.

```sql
UPDATE users SET is_admin = true WHERE email = 'admin@example.com';
```

Run it against the DraftDesk database (psql, pgAdmin, Render SQL console, etc.). The app reloads the user record on each authenticated request, so the change takes effect on the next request without re-login.

## Company email restriction

A buyer can lock an instance to their own email domain without changing code. Set
`ALLOWED_EMAIL_DOMAINS` in `backend/.env` (and on the host):

```dotenv
ALLOWED_EMAIL_DOMAINS=acme.com,acme.co.uk
```

The allowlist is enforced on **both registration and login**; an empty value keeps the demo open
to any email. The login and register pages read the public `GET /api/v1/auth/config` and show the
first allowed domain as a hint. This is domain gating, not SSO or email verification — see
[`docs/security/01-auth-and-sessions.md`](docs/security/01-auth-and-sessions.md).

## Security

Start with the study handbook: [`docs/security/README.md`](docs/security/README.md). It explains
each control in plain English, how DraftDesk implements it, and what is intentionally deferred.

Implemented in this repo:

- **Security headers** (`backend/app/security_headers.py`): `X-Content-Type-Options`,
  `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, a minimal `frame-ancestors` CSP,
  and opt-in HSTS. Set `ENABLE_HSTS=true` **only** when the API is served over HTTPS.
- **In-memory rate limits** (`backend/app/rate_limit.py`): login per IP and per email,
  registration per IP, and the inbound webhook per IP. Exceeding a limit returns **429** with
  `Retry-After`. Counters reset on restart and are per process; a multi-instance deployment
  needs a shared store (documented, not implemented).
- **Security-event logs** (`draftdesk.security` logger): failed logins, rate-limit hits,
  rejected imports/fetches, inbound secret failures, blocked email domains, and admin knowledge
  moderation. Events never include passwords, tokens, or document bodies.
- **Optional company-email allowlist** (`ALLOWED_EMAIL_DOMAINS`): restricts registration and
  sign-in to a buyer's domains; empty keeps the demo open. This is not SSO or email verification.
- **Dependency checks**: `pip-audit` and `npm audit` in CI, plus `.github/dependabot.yml`
  for pip, npm, GitHub Actions, and Docker updates.
- **Access-control tests**: another user's ticket or unapproved knowledge behaves as missing
  (404), and admin-only actions return 403.

Known limits, written down rather than hidden: JWTs live in `localStorage`; there is no
MFA/SSO/refresh token; rate limits are per process; uploads are size-capped but not
malware-scanned. The handbook marks each of these as a future upgrade.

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

Current result: **175 passed**, coverage gate passed (**96.58%**, ≥95% required). The suite includes `tests/test_hardening.py` (security headers, HSTS opt-in, login/register/inbound rate limits, and security-event logging). Coverage is a signal, not the goal — the tests target failure paths (bad JWTs, AI outages, ownership violations, failed embeddings, abuse limits) and exact SLA boundaries.

## CI

`.github/workflows/ci.yml` runs on pushes to `master`, pull requests, and manual dispatch.

- **Backend job** — starts a `pgvector/pgvector:pg17` service, audits Python dependencies with `pip-audit`, creates separate test and migration databases, applies and reverses every Alembic revision, runs Ruff, then runs pytest with `--cov-fail-under=95`.
- **Frontend job** — uses `npm ci`, builds the Vite app, and audits production dependencies at `--audit-level=high`.

`.github/dependabot.yml` opens weekly update PRs for pip, npm, GitHub Actions, and the backend
Docker base image. The workflow lives at `.github/workflows/ci.yml`; the repo is pushed to
GitHub (`github.com/Azarath-max/DraftDesk`).

## Demo (Day 10)

End-to-end flow to demo the core product rule: **AI drafts, human decides.**

1. Start the stack: `docker compose up -d db`, backend venv + `alembic upgrade head` + `uvicorn`, frontend `npm run dev`.
2. Register an account, add a knowledge document (e.g. refund policy).
3. Open **Simulate inbound** on the Inbox page, paste `INBOUND_WEBHOOK_SECRET`, and deliver a fake customer email — it lands in the inbox as `new`. Then run triage → Gemini drafts with citations → status `awaiting_review`.
4. Optionally **Edit** the draft, then approve or reject from the ticket detail; audit trail records the human action (including `draft_edited`).
5. Watch the dashboard: SLA states, deadlines, at-risk flags.

Live demo once Render + Vercel are up: same steps against the deployed URLs (`VITE_API_URL` → Render API, backend `CORS_ORIGINS` → Vercel frontend).

Full walkthrough with production screenshots: [`docs/DEMO.md`](docs/DEMO.md).

Pre-recorded 30-second demos (1920×1080, captions burned in):

- Member flow: [`docs/demo/draftdesk-demo-30s.mp4`](docs/demo/draftdesk-demo-30s.mp4)
- Admin flow: [`docs/demo/draftdesk-admin-30s.mp4`](docs/demo/draftdesk-admin-30s.mp4)

No message is ever sent automatically — approval means a human accepted the draft; delivery is intentionally out of scope.

## API

### Auth
| Method | Path | Description |
| --- | --- | --- |
| GET | `/health` | Liveness check |
| POST | `/api/v1/auth/register` | Create account |
| POST | `/api/v1/auth/login` | Get bearer token |
| GET | `/api/v1/auth/config` | Public company-domain policy for the login/register hints |
| GET | `/api/v1/auth/me` | Current user (protected) |

### Inbound webhook (public, shared secret)
| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/inbound` | Accept a customer message from a trusted channel; header `X-Inbound-Secret` must match `INBOUND_WEBHOOK_SECRET`. `external_id` dedupes retries. |

### Dashboard (protected)
| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/v1/dashboard` | Queue counts, SLA states, draft acceptance, and the five nearest deadlines |

### Tickets (all protected)
| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/tickets` | Create a ticket |
| GET | `/api/v1/tickets` | List with `skip`, `limit`, `status`, `priority`, `q` |
| GET | `/api/v1/tickets/{id}` | Ticket detail |
| PATCH | `/api/v1/tickets/{id}` | Change status through allowed transitions |
| DELETE | `/api/v1/tickets/{id}` | Delete ticket |
| POST | `/api/v1/tickets/{id}/triage` | Retrieve KB context, draft reply, set `awaiting_review` |
| PATCH | `/api/v1/tickets/{id}/draft` | Human edits the draft before approval (audited as `draft_edited`) |
| POST | `/api/v1/tickets/{id}/approve` | Human approves a draft (`awaiting_review` → `approved`) |
| POST | `/api/v1/tickets/{id}/reject` | Human returns a draft for revision (`awaiting_review` → `rejected`) |
| GET | `/api/v1/tickets/{id}/events` | Audit trail for a ticket |

### Knowledge base (all protected)
| Method | Path | Description |
| --- | --- | --- |
| POST | `/api/v1/knowledge` | Add a manual document (admin: approved, member: pending) |
| POST | `/api/v1/knowledge/import/file` | Import `.pdf`, `.docx`, or `.xlsx` as a document |
| POST | `/api/v1/knowledge/import/link` | Import a public `http(s)` page as a document |
| GET | `/api/v1/knowledge` | List with `skip`, `limit`, `q`, `status` |
| GET | `/api/v1/knowledge/{id}` | Document detail |
| PATCH | `/api/v1/knowledge/{id}` | Edit title/content (member edit reopens for review) |
| POST | `/api/v1/knowledge/{id}/approve` | Admin approves a pending submission |
| POST | `/api/v1/knowledge/{id}/reject` | Admin rejects a pending submission |
| DELETE | `/api/v1/knowledge/{id}` | Admin-only delete from the shared source of truth |

## Design notes

- Passwords are bcrypt-hashed; the hash never leaves the API.
- JWT is stateless and short-lived (60 min by default); no refresh token yet.
- Ticket queries include `owner_id`, so another user's ticket returns 404. Knowledge documents are a shared team source of truth: approved docs are visible to all authenticated users, member submissions start `pending` until an admin approves them, member edits to approved docs reopen them for review, and only admins can delete knowledge documents.
- Lists share one `Paginated[T]` response shape with a `total` count for pagination.
- Tests use a real Postgres test database because pgvector is required.
- AI output is validated twice: Pydantic checks the shape, then code checks that cited IDs came from retrieved documents.
- Gemini never sends anything: it drafts, and code sets status to `awaiting_review`. Explicit crisis language ("fraud", "lawsuit") forces `urgent` regardless of the model's suggestion.
- Cited knowledge IDs are stored on the ticket (`source_ids`) so the UI can show where a draft came from.
- Knowledge imports accept `.pdf`, `.docx`, `.xlsx`, and public `http(s)` links. Uploads are capped at 10 MB, link downloads at 2 MB, and extracted text at 50k characters. Link import rejects non-HTTP schemes, credentials, non-standard ports, private/local addresses, and unsafe redirects before fetching.
- CORS defaults to the Vite dev origins; set `CORS_ORIGINS` (JSON array string, e.g. `["https://x.vercel.app"]`) in `backend/.env` for production. Plain strings cause a pydantic-settings parse error at startup.
- Status changes go through a tiny finite-state machine (`routing.py`). E.g. `new → sent` returns **409**, not a silent write.
- Every meaningful change appends an `audit_events` row in the same transaction, with an actor email snapshot and optional detail (e.g. rejection reason).
- Approval sets status to `approved`, not `sent`: no email provider is connected yet, so the app never claims a message left the building.
- Inbound messages are not trusted by default: `/api/v1/inbound` requires the shared secret, and the unique `(owner_id, external_id)` pair makes provider retries idempotent (the second POST returns the existing ticket with **200** instead of creating a duplicate).
- The frontend shows only legal actions: Approve/Reject while awaiting review, Regenerate after rejection, and read-only state once approved/sent/resolved.
- A human can fix the AI draft (`PATCH /tickets/{id}/draft`) only while it is `awaiting_review`. The edit sets `draft_edited`, appends a `draft_edited` audit row, and is cleared by the next triage/regeneration. The audit detail deliberately omits the draft text because it can contain customer PII.
- The dashboard's `approval_quality` block reports how many approved drafts shipped unedited (`unedited_percent`). That is the honest measure of whether the AI is actually useful, not raw draft counts.
- Every request gets an `X-Request-ID` (client-supplied only if it matches `[A-Za-z0-9_-]{1,64}`, otherwise generated) and one access-log line with method, path, status, duration, and id. Unhandled errors log with the same id, so a user-reported failure is findable without a tracing stack.
- AI actions are always drafts requiring human approval — this is the core product rule.
- ⚠️ Gemini API egress is subject to a geographic prerequisite (FAILED_PRECONDITION / "User location is not supported for the API use", HTTP 400). The backend currently forces IPv4-only sockets (`IPv4Backend` in `app/ai.py`) to remove the egress-IP geolocation variable. If triage returns 502, check `curl -4 ipinfo.io/country` vs `curl -6 ipinfo.io/country`; if IPv6 returns a non‑US/CA country the fix is effective after redeploy; if both are US‑based Google has re‑classified the IPv4 range and a Render region/host change is required.
- The review SLA is pure policy in `app/sla.py`: targets are urgent 1h, high 4h, medium 24h, low 72h; untriaged tickets use 24h. At risk means the last 25% of the window.
- The SLA clock starts at ticket creation and stops at human approval. Approved/sent/resolved tickets do not appear in the open queue; a late approval is recorded as breached, not hidden.
- `approved_at` is stored on the ticket so SLA reporting uses the actual human decision time rather than a later row update.
- Daily counts (`approved_today`) use UTC; that is consistent with API timestamps and avoids daylight-saving ambiguity.
