# DraftDesk — a complete codebase tour

> **Audience:** you know some Python and JavaScript, but you have never seen this repo.
> **Goal:** after reading, you can name every file, explain what it does, trace a request from
> click to database and back, and describe how the project grew into its current shape.
>
> Security has its own handbook: [`docs/security/README.md`](security/README.md). This tour is the
> map; the handbook is the security deep-dive.

## 1. What DraftDesk is

DraftDesk is a support inbox with one product rule:

> **AI drafts. Human decides.**

A customer message arrives (created by hand or pushed by a webhook). Gemini classifies it,
picks a priority, retrieves relevant knowledge, and writes a draft reply. The draft always stops
at `awaiting_review`. A person edits, approves, or rejects it. Nothing is sent automatically.

There are five user-facing areas:

| Area | What you do there |
| --- | --- |
| Login / Register | Get a JWT |
| Overview (dashboard) | See queue health, SLA clocks, draft acceptance |
| Inbox (tickets) | List, open, triage, edit, approve/reject tickets |
| Knowledge | Add/import documents; admins approve, reject, delete |
| Team (admin) | Per-user performance metrics |
| Simulate inbound | Push a fake customer email through the webhook |

## 2. Repo map

```text
D:\DraftDesk
├── .github/
│   ├── workflows/ci.yml        # backend + frontend CI
│   └── dependabot.yml          # weekly dependency PRs
├── backend/
│   ├── app/                    # the FastAPI application (18 modules)
│   ├── migrations/
│   │   ├── env.py              # Alembic wiring
│   │   └── versions/           # 0001 … 0011
│   ├── tests/                  # 16 pytest modules + conftest
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── docs/
│   ├── CODEBASE_TOUR.md        # this file
│   ├── DEMO.md
│   ├── RENDER_DEPLOY.md
│   └── security/               # 11-chapter security handbook
├── frontend/
│   ├── src/
│   │   ├── api.js              # one fetch wrapper for the whole app
│   │   ├── App.jsx             # routes
│   │   ├── main.jsx            # React entry point
│   │   ├── index.css           # Tailwind + design tokens
│   │   ├── components/         # Layout, ui, Brand, AuthShell
│   │   └── pages/              # Login, Register, Dashboard, Tickets, …
│   ├── package.json
│   └── vercel.json
├── docker-compose.yml          # local Postgres + API
├── README.md
└── SECURITY.md
```

## 3. The request lifecycle

Every API call goes through the same onion. The order matters, so it is worth learning once.

```text
Browser
  │  Authorization: Bearer <jwt>
  ▼
SecurityHeadersMiddleware   ← outermost; appends hardening headers
  ▼
RequestContextMiddleware    ← assigns/echoes X-Request-ID, times the request
  ▼
CORSMiddleware             ← allowlist for browser origins
  ▼
FastAPI router
  ├── Pydantic validates the body
  ├── dependency: get_db           → one SQLAlchemy session
  ├── dependency: get_current_user → token → DB user
  └── handler                      → SQLAlchemy → Postgres
  ▲
  │  response passes back out through the same layers
  ▼
Browser (headers + JSON)
```

How to confirm the order yourself:

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -c "from app.main import app; print([m.cls.__name__ for m in app.user_middleware])"
# ['SecurityHeadersMiddleware', 'RequestContextMiddleware', 'CORSMiddleware']
```

Starlette treats the first item as outermost. `main.py` adds CORS first, then request context,
then security headers, which is why headers are outermost in the final stack.

## 4. Backend modules

The backend is intentionally small. Each module has one job.

### `app/main.py` — composition root

- Creates `FastAPI(title=..., version="0.1.0")`.
- Adds the three middleware layers above.
- Defines `GET /health` (liveness only; no DB call).
- Includes the auth, inbound, dashboard, tickets, and knowledge routers.

There is no business logic here. If you want to know what the app can do, start here and follow
the routers.

### `app/config.py` — typed settings

`Settings` (pydantic-settings) reads environment variables or `backend/.env`.

| Setting | Default | Notes |
| --- | --- | --- |
| `APP_NAME` | `DraftDesk` | Title in OpenAPI |
| `DATABASE_URL` | local `draftdesk` | psycopg + pgvector |
| `SECRET_KEY` | `change-me` | validator rejects it and anything <32 chars |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | JWT lifetime |
| `ALGORITHM` | `HS256` | symmetric signing |
| `GEMINI_API_KEY` | empty | server-side only |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | triage/draft model |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` | embeddings |
| `EMBEDDING_DIMENSIONS` | `768` | must match the pgvector column |
| `INBOUND_WEBHOOK_SECRET` | empty | empty disables inbound |
| `ALLOWED_EMAIL_DOMAINS` | empty | comma-separated company domains; empty allows all |
| `ENABLE_HSTS` | `false` | only turn on behind HTTPS |
| `CORS_ORIGINS` | four Vite origins | **must be a JSON array string** in env |

`get_settings()` is wrapped in `lru_cache`, so parsing happens once per process. That is why tests
set `SECRET_KEY` *before* importing the app.

How it came to be: the project started with `.env` + Docker Compose, so typed settings were free.
The weak-key validator was added after a test showed a short key was accepted. The CORS docstring
was corrected after a real startup failure: `CORS_ORIGINS=a,b` is **not** parsed; you need
`["https://a","https://b"]`.

### `app/db.py` — engine and session

- `Base` is the SQLAlchemy declarative base.
- `engine` is created once from `DATABASE_URL` with `pool_pre_ping=True` (avoids stale
  connections after a database restart).
- `SessionLocal` is the session factory (`expire_on_commit=False`, so handlers can return an
  object after commit without a surprise refresh).
- `get_db()` is a FastAPI dependency: yield a session, always close it in `finally`.

### `app/models.py` — the schema

Two enums describe workflow, one describes knowledge state, one describes audit actions.

```text
User 1──* Ticket 1──* AuditEvent
User 1──* KnowledgeDocument
```

| Model | Key fields | Why |
| --- | --- | --- |
| `User` | `email` (unique), `hashed_password`, `is_admin` | Identity; binary admin flag |
| `Ticket` | `owner_id`, `customer_email`, `subject`, `body`, `status`, `priority`, `category`, `sentiment`, `draft_reply`, `draft_edited`, `source_ids`, `external_id`, `approved_at` | One customer conversation |
| `AuditEvent` | `ticket_id`, `actor_id`, `actor_email`, `action`, `detail` | Who did what; actor email is a snapshot |
| `KnowledgeDocument` | `owner_id`, `title`, `content`, `embedding`, `status`, `source_type`, `source_url`, `source_filename` | Shared policy corpus |

Details that matter:

- `Ticket` has `UniqueConstraint(owner_id, external_id)`. That is what makes webhook retries
  idempotent: the provider's message id is unique *per inbox*.
- `Index(owner_id, status)` matches the inbox and dashboard queries.
- `owner_id` foreign keys use `ON DELETE CASCADE`; deleting a user removes their data.
- `AuditEvent.actor_id` uses `SET NULL`, but `actor_email` is copied, so history survives.
- `KnowledgeDocument.status` defaults to `pending`; migration `0011` backfilled existing rows to
  `approved`.
- `owner_email` is a Python property that reads `document.owner.email`; schemas expose that
  instead of nesting a whole user object.

### `app/schemas.py` — the API contract

Pydantic models define every request and response.

- `UserCreate` (register **and** login): `EmailStr`, password 8–72 characters and ≤72 bytes
  (bcrypt's limit).
- `UserRead`: `id`, `email`, `is_admin` — deliberately no `hashed_password`.
- `Token`: `access_token`, `token_type`.
- `TicketCreate`, `TicketUpdate`, `TicketRead`, `DraftUpdate`, `RejectRequest`.
- `KnowledgeCreate`, `KnowledgeUpdate`, `KnowledgeRead`, `KnowledgeLinkCreate`.
- `Paginated[T]`: `{ items, total, skip, limit }` shared by ticket and knowledge lists.
- `DashboardRead`, `UserPerformance`, `SLAState`.
- `InboundMessage`: owner email, provider `external_id`, customer email, subject, body.

`KnowledgeRead` includes `status`, `source_type`, `source_url`, `source_filename`, `owner_email`.
Validation failures become `422` before the handler runs.

How it came to be: early handlers returned ORM objects directly. Adding `UserRead` turned “never
return the hash” into an explicit, testable rule instead of a convention.

### `app/security.py` — passwords and JWTs

- `hash_password` → `bcrypt.hashpw(password, bcrypt.gensalt())`. Salt is stored inside the hash.
- `verify_password` → `bcrypt.checkpw`, returns `False` instead of raising on a malformed hash.
- `create_access_token(subject)` → signed JWT with `sub`, `iat`, `exp`, `typ="access"`.
- `decode_access_token(token)` → `jwt.decode(...)`, verifying signature and expiry.

A JWT is **signed, not encrypted**. Anyone can read the payload; they cannot change it without the
key. The payload holds no email or role.

### `app/deps.py` — authentication dependencies

- `bearer_scheme = HTTPBearer(auto_error=False)` lets the code choose the `401` message.
- `get_current_user`:
  1. require credentials;
  2. decode the token (bad signature/expiry → `401`);
  3. require `typ == "access"` and an integer `sub`;
  4. load the user from the database (so a deleted user or a demoted admin is handled immediately);
  5. return the `User`.
- `get_current_admin` calls `get_current_user`, then requires `is_admin`, else `403`.

The DB read on every request is deliberate. It is one indexed lookup and it makes role changes
take effect without a new login.

### `app/auth.py` — register, login, me, config

- `POST /api/v1/auth/register`
  - enforces `register_ip_limiter` (10 / 5 min / IP);
  - lowercases the email;
  - rejects a domain outside `ALLOWED_EMAIL_DOMAINS` with `403` (logged, no row written);
  - `409` if it exists;
  - hashes and inserts;
  - returns `UserRead`.
- `POST /api/v1/auth/login`
  - enforces per-IP (20/min) and per-email (5/min) limits;
  - rejects a domain outside `ALLOWED_EMAIL_DOMAINS` with `403`;
  - looks up the user, verifies bcrypt;
  - on failure logs `auth.login_failed` (email, IP, request id — never the password) and returns a
    generic `401` so account existence does not leak;
  - on success returns `Token`.
- `GET /api/v1/auth/me` returns the current `UserRead`.
- `GET /api/v1/auth/config` is public and returns `email_domain_restriction` plus
  `allowed_domains`, so the login/register pages can hint the buyer's company domain without
  leaking anything sensitive.

### `app/inbound.py` — the trusted-channel webhook

`POST /api/v1/inbound` is public but gated by a shared secret.

1. Enforce `inbound_ip_limiter` (60/min/IP) **before** the secret check, so guessing is expensive.
2. If no secret is configured → `503` (feature disabled).
3. Compare `X-Inbound-Secret` with `hmac.compare_digest` (constant time). Failure → `401` +
   `inbound.rejected`.
4. Resolve the owner by email; unknown → `404`.
5. Deduplicate on `(owner_id, external_id)`: an existing ticket returns `200`.
6. Otherwise insert a `new` ticket and a `created` audit event; race-safe via the unique
   constraint + `IntegrityError` handling, returning the winner's row.

How it came to be: this was “Day 10”. The dedupe key came from real webhook behavior — providers
retry. The constant-time compare and rate limit came later in the security pass.

### `app/tickets.py` — the inbox

All routes are protected and owner-scoped through `get_owned_ticket`, which puts `owner_id` in the
`WHERE` clause. Another user's ticket is indistinguishable from a missing one (`404`).

| Route | Behavior |
| --- | --- |
| `POST /tickets` | Create; `new` status; `created` audit event |
| `GET /tickets` | Paginated list; `skip`, `limit`, `status`, `priority`, `q` (subject/customer email) |
| `GET /tickets/{id}` | Detail |
| `PATCH /tickets/{id}` | Status change through the state machine (`409` if invalid) |
| `DELETE /tickets/{id}` | Delete (cascades audit events) |
| `POST /tickets/{id}/triage` | Embed message → cosine-search approved docs → Gemini JSON → validate → `awaiting_review` |
| `PATCH /tickets/{id}/draft` | Human edits draft; sets `draft_edited`; `draft_edited` audit |
| `POST /tickets/{id}/approve` | `awaiting_review` → `approved`, sets `approved_at` |
| `POST /tickets/{id}/reject` | `awaiting_review` → `rejected`, stores reason in audit detail |
| `GET /tickets/{id}/events` | Audit trail |
| `GET /tickets/performance` | Admin-only metrics for every user |
| `GET /tickets/performance/{user_id}` | Self-or-admin metrics |

Triage is the heart of the product:

1. `ai.embed(message, "RETRIEVAL_QUERY")`.
2. SQL picks the 3 nearest **approved** documents with a non-null embedding, ordered by
   `embedding.cosine_distance(...)`.
3. `build_triage_prompt` includes the message and those excerpts.
4. `ai.generate_json` returns a validated `TriageResult`.
5. `valid_citation_ids` rejects any cited id that was not retrieved → `502`.
6. `escalate_priority` forces `urgent` for crisis words (`fraud`, `lawsuit`, `legal action`,
   `breach`, `urgent`, `immediately`).
7. `decide_status()` always returns `awaiting_review`.
8. The ticket is saved and a `triaged` audit event records the chosen source ids.

Note the rule: the LLM proposes, plain code disposes. The model cannot approve, send, or invent a
source.

### `app/routing.py` — workflow rules without an LLM

- `URGENT_MARKERS` + `escalate_priority`: crisis language wins over the model.
- `ALLOWED_TRANSITIONS`: the ticket state machine.
- `TRIAGE_ALLOWED_FROM`: which states may be (re)triaged.
- `can_approve`, `can_reject`, `can_edit_draft`, `can_triage`, `can_transition`.
- `decide_status()` always returns `awaiting_review`.
- `valid_citation_ids()` enforces “only retrieved ids”.

This file exists so the safety rules are readable in one screen and testable without a model.

### `app/sla.py` — review clocks

- `SLA_HOURS`: urgent 1h, high 4h, medium 24h, low 72h.
- `OPEN_STATUSES` / `DONE_STATUSES`.
- `as_utc()` normalizes naive vs aware timestamps (Postgres returns aware; tests sometimes use
  naive).
- `evaluate()` returns an `SLAState` (`on_track`, `at_risk`, `overdue`, `done`) and a deadline.
- `AT_RISK_FRACTION = 0.25`: the last quarter of the window is at risk.

This is a **review** SLA, not a delivery SLA. The clock stops when a human approves.

### `app/dashboard.py` — queue health

`GET /api/v1/dashboard` loads the user's tickets, counts each status, evaluates every open ticket
against the SLA, computes draft acceptance (approved vs rejected), and returns the five nearest
deadlines. It is one query plus in-Python aggregation — fine at this scale.

### `app/knowledge.py` — the shared corpus

Visibility is the central idea:

- `get_visible_document`: approved docs are shared; otherwise only the owner or an admin may see
  the row. Everyone else gets `404`.
- `list_documents`: non-admins get `status == approved OR owner_id == me`; admins get everything
  and may filter by status.

Creation and import:

- `_initial_status`: admin additions are `approved`; member submissions are `pending`.
- `_embed`: embeddings are computed **before** the row is written, so a Gemini failure returns
  `502` and leaves nothing half-created.
- `_store_extracted`: one path for manual, file, and link imports.

Editing:

- owner or admin only (`403` otherwise);
- the new embedding is computed before mutation (same failure guarantee);
- a member edit of an approved doc resets it to `pending`; an admin edit stays approved.

Moderation:

- `approve` / `reject` are admin-only and only valid from `pending` (`409` otherwise);
- `delete` is admin-only; non-admins get `403` plus `knowledge.delete_denied`;
- every moderation action emits a security event.

How it came to be: documents were originally private per user. That was safe but useless for a
“team source of truth”. Migration `0011` added `status`/`source`/owner metadata and backfilled
existing rows to `approved`. Member edits reopening review closed the obvious loophole (“get it
approved once, then change the text”).

### `app/ingest.py` — files and links

Conservative by design; caps come before parsing.

```text
MAX_UPLOAD_BYTES   10 MB
MAX_LINK_BYTES      2 MB
MAX_TEXT_CHARS     50,000
MAX_REDIRECTS       3
FETCH_TIMEOUT       10 s
MAX_URL_LENGTH      2048
```

`extract_file`:

1. normalize the filename (`\` → `/`, `Path(...).name`, 255-char cap);
2. allowlist `.pdf`, `.docx`, `.xlsx`;
3. reject empty;
4. reject over 10 MB;
5. parse with `pypdf`, `python-docx`, or `openpyxl` (read-only, data-only for xlsx);
6. reject encrypted PDFs unless the empty password works;
7. convert parser errors into a generic `IngestError`;
8. cap text at 50k chars and title at 200.

`validate_public_url` rejects long URLs, non-HTTP(S) schemes, embedded credentials, missing hosts,
non-standard ports, and any hostname resolving to a non-global IP (`is_global` is false for
loopback, private ranges, link-local, and cloud metadata).

`fetch_link_text`:

- follows ≤3 redirects and validates **each** new URL;
- uses a 10 s timeout;
- accepts only HTML/XHTML/plain text;
- streams and stops at 2 MB;
- strips scripts/styles/noscript/svg/template before extracting text;
- caps text at 50k chars.

The honest limit: DNS is resolved again by the HTTP client, so a narrow rebinding race exists. The
fix in production is an egress allowlist or pinning the resolved IP.

### `app/ai.py` — Gemini client

- `AIServiceError`: the only error type handlers need to catch.
- `IPv4Backend`: forces IPv4 sockets because Google's geolocation check misclassified some
  datacenter/IPv6 egress (documented in the file).
- `_get_client()` is cached and uses `httpx` with that backend.
- `embed(text, task_type)` → 768-float vector (`RETRIEVAL_DOCUMENT` for docs,
  `RETRIEVAL_QUERY` for search).
- `generate_json(prompt)` → JSON mode, parsed and validated into a Pydantic result; invalid shape
  or a provider error becomes `AIServiceError`.
- `build_triage_prompt(message, excerpts)` builds the strict prompt.

Tests replace `get_gemini_client` with a deterministic fake, and the REST client itself is tested
with `httpx.MockTransport`, so no network or API key is needed.

### `app/observability.py` — request ids and access logs

Pure-ASGI middleware. It:

1. trusts `X-Request-ID` only if it matches `^[A-Za-z0-9_-]{1,64}$`, else generates a UUID hex;
2. puts it in `scope["state"]["request_id"]`;
3. adds `X-Request-ID` to the response (CORS exposes it);
4. logs `METHOD PATH -> STATUS DURATIONms id=...`;
5. logs exceptions with tracebacks.

It logs no query strings and no bodies. A support ticket can quote one id and an operator can find
the exact request.

### `app/security_log.py` — structured security events

`log_event(event, request, level=..., **fields)` writes to the `draftdesk.security` logger:

```text
event=auth.login_failed email=... ip=... request_id=...
```

It adds `ip` (TCP peer, **not** `X-Forwarded-For`) and `request_id` from request state, replaces
newlines, and truncates values to 200 chars. Callers must never pass passwords, tokens, bodies, or
full link URLs.

### `app/rate_limit.py` — in-process fixed windows

- `RateLimiter(limit, window_seconds, clock=time.monotonic)`.
- `hit(key)` returns `(allowed, retry_after)`.
- A `threading.Lock` protects the dict (sync handlers run in a thread pool).
- `monotonic` means wall-clock changes cannot stretch a window.
- Expired entries are pruned once the dict passes 10,000 entries.
- `enforce(...)` raises `429` + `Retry-After` and logs `rate_limit.exceeded`.

Configured limits:

| Scope | Key | Limit |
| --- | --- | --- |
| Login | IP | 20 / 60 s |
| Login | email | 5 / 60 s |
| Register | IP | 10 / 300 s |
| Inbound | IP | 60 / 60 s |

Two login keys matter: IP stops one host spraying many accounts; email stops many hosts spraying
one account. Counters are per process and reset on deploy — documented, not hidden.

### `app/security_headers.py` — browser hardening

Pure-ASGI middleware that appends to `http.response.start`:

| Header | Value |
| --- | --- |
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | `geolocation=(), microphone=(), camera=()` |
| `Content-Security-Policy` | `frame-ancestors 'none'` |
| `Strict-Transport-Security` | only when `ENABLE_HSTS=true` |

No full script CSP: the backend serves JSON and Swagger UI; the frontend's full CSP belongs on the
frontend host.

### Module dependency sketch

```text
main
 ├── config ── (env)
 ├── db ── config
 ├── models ── db, config
 ├── schemas ── models
 ├── security ── config
 ├── deps ── db, models, security
 ├── rate_limit ── security_log
 ├── security_headers (standalone)
 ├── observability (standalone)
 ├── auth ── models, schemas, security, deps, rate_limit, security_log
 ├── inbound ── models, schemas, config, db, tickets(record_event), rate_limit, security_log
 ├── tickets ── models, schemas, ai, db, deps, routing
 ├── routing ── models
 ├── sla ── models, schemas
 ├── dashboard ── models, schemas, db, deps, sla
 ├── knowledge ── models, schemas, ai, db, deps, ingest, security_log
 └── ingest ── models
```

No cycles except `inbound → tickets` (for `record_event`), which is intentional: both create
tickets and share the audit helper.

## 5. Migrations (Alembic), in order

| Revision | What it adds | Why |
| --- | --- | --- |
| `0001` | `users` (+ unique email index) | Accounts before anything else |
| `0002` | `tickets`, `knowledge_documents` | The two core objects |
| `0003` | pgvector `embedding` on knowledge | Semantic retrieval |
| `0004` | `tickets.source_ids` (JSON) | Show which docs a draft cited |
| `0005` | `audit_events` + review statuses | Human approval trail |
| `0006` | `tickets.approved_at` | Measure approval latency |
| `0007` | `tickets.external_id` + unique `(owner_id, external_id)` | Idempotent webhook retries |
| `0008` | `tickets.draft_edited` | Distinguish AI draft from human edit |
| `0009` | index on `audit_events(actor_id, action)` | Per-user performance queries |
| `0010` | `users.is_admin` | Minimal admin capability |
| `0011` | knowledge `status`, `source_type`, `source_url`, `source_filename` | Shared approval workflow + imports |

Every revision implements `downgrade()`. CI runs `upgrade head → downgrade base → upgrade head`,
so reversibility is tested, not assumed.

Migration `0011` is a good example of a safe backfill: add `status` with
`server_default="approved"` (existing rows are trusted), then change the server default to
`pending` (new rows need review).

## 6. Frontend

### `src/main.jsx`

React entry point: mounts `<App />` inside `BrowserRouter`, imports `index.css`.

### `src/App.jsx`

Routes:

```text
/login, /register                 public
/dashboard, /tickets, /tickets/:id,
/knowledge, /performance, /simulate   inside <Protected><Layout/></Protected>
*                                 → /dashboard
```

`Protected` checks `getToken()`. This is a UX guard, not security: the server still validates every
request.

### `src/api.js`

The only place that talks to the API.

- `BASE = ${VITE_API_URL || http://localhost:8000}/api/v1`.
- `getToken/setToken/clearToken` use `localStorage["draftdesk_token"]`.
- `request()` adds `Authorization: Bearer`, sets JSON `Content-Type` except for `FormData`, and:
  - on `401` clears the token and redirects to `/login`;
  - on other errors surfaces `detail`;
  - on `204` returns `null`.
- `sendInbound()` is separate: it sends `X-Inbound-Secret` and deliberately does **not** redirect on
  `401` (a bad secret is not an expired session).
- `api` is a thin method map: auth (including `authConfig`), dashboard, performance, tickets,
  triage, draft, approve, reject, status, knowledge, imports, moderation.

`markReturning()` / `isReturning()` track a 30-day “welcome back” window used by the login
animation. They live here because `api.js` already owns `localStorage`.

### `src/components/Layout.jsx`

Authenticated shell: brand, nav (Overview, Inbox, Knowledge, and Team only for admins), current
email, admin badge, logout. It calls `api.me()` once to learn `is_admin`. Hiding the Team link is
cosmetic; the API enforces the role.

### `src/components/ui.jsx`

Shared primitives: `StatusTag`, `PriorityTag`, `SLATag`, `KeyValue`, `Empty`, `ErrorBanner`. Keeping
them here means status colors and labels stay consistent across pages.

### `src/components/Brand.jsx` and `AuthShell.jsx`

`Brand` renders the wordmark. `AuthShell` is the centered card used by Login and Register, including
the mock-draft animation and the generic vs returning welcome copy.

### Pages

| Page | Responsibility |
| --- | --- |
| `Login.jsx` | Email/password form; reads the public auth config to hint the company domain; on success stores the token, marks the user as returning, navigates to the dashboard. Includes the mock-draft animation and one-time draft fade. |
| `Register.jsx` | Creates an account (domain-restricted when configured), then signs in. Shows the company-domain hint. |
| `Dashboard.jsx` | Loads `/dashboard`; shows status counts, draft acceptance, SLA state, and nearest deadlines. |
| `Tickets.jsx` | Paginated/filterable inbox; opens the Simulate drawer; links to detail. |
| `TicketDetail.jsx` | Shows the ticket, AI fields, cited sources, draft editor, approve/reject, status controls, and the audit timeline. |
| `Knowledge.jsx` | Lists documents with status/source/owner badges; manual, file, and link import modes; admin approve/reject/delete. |
| `Performance.jsx` | Admin-only team table; members can see their own metrics. |
| `Simulate.jsx` | Fills an inbound payload, stores the secret in `sessionStorage`, and posts through `sendInbound`. |

The frontend contains no `dangerouslySetInnerHTML`, `innerHTML`, `eval`, or `new Function`. Dynamic
text is rendered as text, which is the main XSS defense on the client.

## 7. End-to-end flows

### A. Register → login → authenticated request

```text
Register.jsx → GET /auth/config (domain hint) → POST /auth/register → auth.register
  → register limit → lowercase → domain allowlist → duplicate check → bcrypt hash → INSERT
  → 201 UserRead

Login.jsx → GET /auth/config (domain hint) → POST /auth/login → auth.login
  → IP limit + email limit → domain allowlist → lookup → bcrypt.checkpw
  → create_access_token → 200 {access_token}
  → localStorage["draftdesk_token"]

Any page → api.request → Authorization: Bearer …
  → SecurityHeaders → RequestContext → CORS → router
  → HTTPBearer → decode (signature+exp) → typ/sub check → SELECT user
  → handler
```

### B. Create a ticket, triage, approve

```text
POST /tickets                      status=new, audit: created
POST /tickets/{id}/triage
  embed(message)
  SELECT approved docs with embeddings ORDER BY cosine_distance LIMIT 3
  Gemini JSON → validate → citations ⊆ retrieved
  escalate urgent markers
  priority/category/sentiment/draft/source_ids saved
  status = awaiting_review, audit: triaged
PATCH /tickets/{id}/draft          draft_reply updated, draft_edited=true, audit: draft_edited
POST /tickets/{id}/approve         allowed only from awaiting_review → approved, approved_at, audit: approved
```

The state machine makes “jump straight to sent” impossible (`409`).

### C. Knowledge submission → admin approval → shared retrieval

```text
Member  POST /knowledge            status=pending, embedding computed first
Member  POST /knowledge/import/file|link   same, with caps/SSRF checks
Admin   POST /knowledge/{id}/approve       pending → approved, security event
Triage  SELECT … status == approved AND embedding IS NOT NULL
Member  PATCH /knowledge/{id}      owner/admin only; member edit → pending again
Admin   DELETE /knowledge/{id}     admin-only, security event
```

This is why approved documents are visible to everyone but pending ones are not: the corpus is
shared, the review gate is not bypassable.

### D. Inbound webhook with retries

```text
Provider → POST /inbound (X-Inbound-Secret)
  IP limit → secret configured? → constant-time compare
  owner lookup by email → dedupe on (owner_id, external_id)
  new: INSERT ticket + created audit
  retry: return existing ticket (200)
  race: unique constraint → IntegrityError → return the winner
```

### E. Dashboard

```text
GET /dashboard
  SELECT my tickets
  count by status
  evaluate(now, ticket) → state + deadline
  acceptance = approved / (approved + rejected)
  five nearest open deadlines
```

## 8. Tests

`backend/tests/conftest.py` builds the harness:

- sets `SECRET_KEY` before importing the app;
- connects to `draftdesk_test` (real Postgres + pgvector);
- creates tables;
- overrides `get_db` with a session that rolls back after each test;
- replaces Gemini with `FakeGeminiClient`;
- resets every rate limiter before and after each test (`_reset_rate_limits`);
- provides `auth_headers`, `other_headers`, `admin_headers`, and `promote_to_admin`.

| Test file | What it proves |
| --- | --- |
| `test_auth.py` | Register/login/me, no hash in responses, duplicate email, short password, missing token |
| `test_security.py` | Malformed/forged/expired/wrong-type tokens, malformed bcrypt hash, 72-byte limit, weak key refusal |
| `test_hardening.py` | Headers on success and error, HSTS opt-in, login/register/inbound 429s, security events with no secrets |
| `test_observability.py` | Request id echoed when safe, replaced when unsafe; access log fields |
| `test_tickets.py` | Owner scoping (404), transitions, draft edit, approve/reject, delete |
| `test_triage.py` | Prompt/response handling, embeddings, AI failure → 502 |
| `test_approval.py` | Approval state rules and audit output |
| `test_routing.py` | State machine, urgent escalation, citation validation |
| `test_sla.py` | SLA boundaries and timezone normalization |
| `test_dashboard.py` | Counts, acceptance, nearest deadlines |
| `test_performance.py` | Admin-only metrics, self-or-admin rule |
| `test_knowledge.py` | Shared vs private visibility, edit rules, moderation, imports |
| `test_ingest.py` | File caps, parser errors, URL scheme/port/private-IP, redirects, size caps |
| `test_inbound.py` | Secret required/compared, dedupe, concurrent retry, unknown owner |
| `test_ai_client.py` | Gemini REST client via `httpx.MockTransport` |
| `test_db.py` | Session lifecycle |

Run them:

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pytest -q --cov=app --cov-report=term-missing --cov-fail-under=95
.\.venv\Scripts\python.exe -m ruff check app tests migrations
```

The suite needs a running Postgres with pgvector:

```powershell
cd D:\DraftDesk
docker compose up -d db
```

If Docker is unavailable, a local PostgreSQL 18 also works once it has a `draftdesk` role, a
`draftdesk_test` database, and the `vector` extension.

## 9. CI and deployment

### `.github/workflows/ci.yml`

Backend job:

1. `pgvector/pgvector:pg17` service with a health check.
2. Install Python dependencies.
3. `pip-audit -r requirements.txt`.
4. Create `draftdesk_migrate` and `draftdesk_test`.
5. `alembic upgrade head → downgrade base → upgrade head`.
6. `ruff check app tests migrations`.
7. `pytest --cov=app --cov-fail-under=95`.

Frontend job:

1. `npm ci`.
2. `npm run build`.
3. `npm audit --omit=dev --audit-level=high`.

The workflow token is `contents: read`. `.github/dependabot.yml` opens weekly PRs for pip, npm,
GitHub Actions, and the backend Docker image.

### Runtime

- `backend/Dockerfile`: `python:3.14-slim`, installs requirements, runs uvicorn. It currently runs
  as root (documented future hardening).
- `docker-compose.yml`: Postgres + API; the API waits for a healthy DB and runs
  `alembic upgrade head` before uvicorn.
- Render runs the backend; Vercel runs the frontend. `VITE_API_URL` points at Render, and
  `CORS_ORIGINS` must contain the Vercel origin as a JSON array.

## 10. Where to read next, by goal

| If you want to… | Read |
| --- | --- |
| Add an API endpoint | `schemas.py` → `models.py` → the router → `main.py` |
| Understand the AI safety rules | `ai.py`, `routing.py`, `tickets.triage_ticket`, `test_triage.py` |
| Change the database | `models.py`, then a new migration in `migrations/versions` |
| Work on the UI | `api.js` → `App.jsx` → the page → `components/ui.jsx` |
| Understand a security control | `docs/security/README.md` |
| Deploy | `docs/RENDER_DEPLOY.md` |
| Demo the product | `docs/DEMO.md` |

## 11. Architecture vocabulary

| Term | In this repo |
| --- | --- |
| Router | An `APIRouter` with a `/api/v1/...` prefix |
| Dependency | A function FastAPI calls before the handler (`get_db`, `get_current_user`) |
| Session | One SQLAlchemy unit of work per request |
| Migration | An Alembic revision that changes the schema |
| State machine | `ALLOWED_TRANSITIONS` in `routing.py` |
| Embedding | 768-float vector stored in pgvector |
| Retrieval | `ORDER BY embedding <=> query LIMIT 3` |
| Audit event | A row in `audit_events` describing a ticket action |
| Security event | A `draftdesk.security` log line describing a security-relevant action |
| Fixed window | Rate-limit counter that resets at a fixed time |
| IDOR | Changing an id to reach another user's row; prevented by owner filters |
| SSRF | Making the server fetch an internal URL; prevented by `validate_public_url` |

## 12. The story in one paragraph

DraftDesk grew one concern per migration: accounts, then tickets and knowledge, then embeddings,
citations, audit events and review states, approval timestamps, idempotent inbound, draft-edit
tracking, performance indexes, an admin flag, and finally shared knowledge approval with file/link
imports. Each step kept a human in the loop and preferred plain, testable code over clever
abstractions. The security pass added headers, in-process rate limits, structured security events,
dependency auditing, and focused authorization/abuse tests, while writing every larger control
(MFA, SSO, RBAC, Redis, WAF, malware scanning, KMS) down as a deliberate future step instead of
half-building it. That is the whole design philosophy: small, explained, tested, and honest about
what is not there yet.
