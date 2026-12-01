# DraftDesk learning notes

Add 2–3 lines here each day. These are for you, not recruiters.

## Day 1 — foundation

- **Virtual environment (`.venv`)**: an isolated Python install per project so package versions don't clash. Activate it before running `pip`/`pytest`.
- **FastAPI**: Python web framework. You write normal functions; FastAPI turns them into HTTP endpoints and generates `/docs` automatically.
- **Pydantic schemas**: classes that validate incoming JSON and shape outgoing JSON. `UserRead` exists so we never leak `hashed_password`.
- **Dependency injection (`Depends`)**: FastAPI calls `get_db()` before your endpoint and injects the session. Clean teardown in `finally`.
- **SQLAlchemy ORM**: Python classes mapped to SQL tables. `Session` = your unit of work; `commit()` flushes changes.
- **Alembic**: version control for your database schema. `upgrade()`/`downgrade()` functions describe each change.
- **JWT**: three parts (header.payload.signature). Server signs with `SECRET_KEY`; clients send it in `Authorization: Bearer <token>`. Stateless, so no session table.
- **bcrypt**: one-way password hashing with a random salt. Never store or log plain passwords.
- **pytest fixtures**: reusable setup. `client` overrides the DB dependency so tests never touch the real database.
- **Docker Compose**: runs multiple containers (Postgres + API) from one YAML file. `depends_on` + healthcheck make the API wait for the DB.
- **PowerShell execution policy**: can block `Activate.ps1`. Fix for one session with `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, or skip activation and call `.venv\Scripts\python.exe -m ...` directly.
- **`-m` trick**: `python -m pytest` runs the module from the active interpreter, so no PATH problems. If `pip install` runs while the venv is *not* activated, packages go to global Python — always check `where python` / the venv path.
- **Swagger auth**: `HTTPBearer` gives one clean token field. The OAuth2 password form we saw earlier was a wrong-fit scheme, not a second login method.

## Day 2 — data relationships and lists

- **Foreign key**: `tickets.owner_id` points to `users.id` with `ON DELETE CASCADE`. Deleting a user removes their tickets.
- **Relationship**: `User.tickets` ↔ `Ticket.owner` via `back_populates`. SQLAlchemy manages the Python-side link; `cascade="all, delete-orphan"` mirrors the DB cascade.
- **Indexes**: added on columns we filter by (`owner_id`, `status`, `priority`, `customer_email`). Indexes speed reads but slow writes, so only add them where you query.
- **Enums**: `StrEnum` gives clean JSON values (`"high"`). `native_enum=False` stores VARCHAR + CHECK, so the same migration works on SQLite and Postgres.
- **Ownership as a filter**: put `owner_id == current_user.id` in the `WHERE` clause, not a separate permission check. Other users' records simply don't exist to you → 404 instead of 403 (no existence leak).
- **Pagination**: `skip`/`limit` + a separate `COUNT(*)` query gives `total`. Cap `limit` with `Query(le=100)` so one request can't pull the whole table.
- **Generic response model**: `Paginated[T](BaseModel)` lets `Paginated[TicketRead]` and `Paginated[KnowledgeRead]` share one shape.
- **Why no repository layer**: `Session` is already a Unit of Work + query builder. A second abstraction would just add indirection at this size — deliberately skipped.
- **Schemas vs models**: ORM models are DB state; Pydantic schemas are the API contract. Keep `from_attributes=True` so models serialize directly without manual dict-building.

## Day 3 — AI, embeddings, RAG

- **Embedding**: text → a 768-number vector. Similar meanings sit close together. Gemini's `embedContent` with `taskType=RETRIEVAL_DOCUMENT` for stored docs and `RETRIEVAL_QUERY` for searches — the two tasks are tuned differently.
- **pgvector**: a Postgres extension adding a `vector` column type and the `<=>` cosine-distance operator. We order by `embedding.cosine_distance(query_vector)` and take the top 3. No ANN index — exact search is fine at this size (no over-engineering).
- **RAG**: retrieve relevant docs → put excerpts in the prompt → generate an answer grounded in those excerpts → cite IDs. The model is not trusted to know your business.
- **Structured output**: `responseMimeType: application/json` asks Gemini for JSON only. We still parse and validate with Pydantic (`TriageOutput`) because model output is untrusted input.
- **Two-stage validation**: Pydantic checks the shape; `valid_citation_ids()` checks that every cited ID was actually retrieved. Invented citations → 502, not a silent bad answer.
- **Deterministic routing**: `routing.py` holds pure functions. Gemini suggests priority; code escalates on crisis keywords and always sets status to `awaiting_review`. This is the "model classifies, plain code decides" rule from the resume project.
- **Dependency injection for tests**: `get_gemini_client` is overridden with `FakeGeminiClient` in `conftest.py`, so tests never need network or a real API key.
- **Failure behavior**: Gemini errors become HTTP 502 with a readable detail. The rest of the API keeps working.
- **Prompt guardrails**: explicitly forbid past-tense claims ("I have forwarded") — models otherwise invent actions. Verified against the live API and tightened.

## Day 4 — React frontend

- **Vite**: dev server + bundler. `npm.cmd run dev` serves `localhost:5173`; `npm.cmd run build` writes production files to `dist/`.
- **JSX / components**: `Page` is just a function returning markup. Compose small components instead of one giant file.
- **State (`useState`)**: a component re-renders when state changes. Forms use *controlled inputs* — `value` comes from state, `onChange` updates it.
- **`useEffect`**: runs side effects (like fetching) after render. The dependency array `[id, reload]` re-runs it when those values change.
- **React Router**: `BrowserRouter` + `Routes` map URLs to components. `Route` renders the matched component. `useParams()` reads `:id`.
- **Fetch wrapper**: `src/api.js` adds the Bearer token to every request and turns a 401 into a redirect to `/login`. One place for all API calls.
- **Tailwind**: utility classes (`mt-6`, `text-sm`, `bg-white`) instead of a CSS file. Config scans `src/**/*.jsx` for class names.
- **CORS**: the browser blocks cross-origin requests unless the API sends `Access-Control-Allow-Origin`. FastAPI's `CORSMiddleware` allows only the Vite origin.
- **`npm.cmd`**: on Windows PowerShell, `npm.ps1` can be blocked by execution policy. Calling `.cmd` directly avoids it.
- **localStorage**: convenient for a demo JWT, but vulnerable to XSS. An httpOnly cookie is the stronger production choice (Day 9 note).

## Day 5 — approval flow + design system

- **Finite-state machine**: a map of allowed `from → to` status pairs in `routing.py`. It turns "workflow rules" into a pure function you can unit-test; endpoints ask `can_transition()` instead of trusting request JSON.
- **409 Conflict**: the right status code when the request is well-formed but the current state forbids it (e.g. approving a brand-new ticket). Contrast with 422 = bad shape, 404 = missing/foreign record.
- **Dedicated action endpoints**: `POST /approve` and `POST /reject` express intent. A generic `PATCH /status` still exists, but is guarded by the same state machine; clients cannot skip the human gate.
- **Audit trail**: `audit_events` stores who did what, when, and an optional detail. Writing it in the same transaction as the status change means you never get a state change without its history.
- **Snapshot the actor email**: audit rows keep `actor_email` as it was at event time. If a user later changes their email, history stays truthful.
- **Approved ≠ sent**: there is no email provider yet. `approved` means "a human accepted this draft"; `sent` is reserved for a future delivery integration. Claiming otherwise would make the product dishonest.
- **Design tokens**: colors live in `tailwind.config.js`, component classes in `src/index.css` (`@layer components`). Pages become short and readable; changing the palette does not mean editing every JSX file.
- **Premium = restraint**: warm off-white canvas, hairline borders, small type, tight spacing, near-black primary buttons, muted status tags. No gradients, oversized radii, emoji, or purple SaaS glow. Compactness is a feature: information density signals a real tool.
- **Inline reject note**: a small conditional textarea instead of `window.prompt()`. Same feature, but it stays inside the visual language of the app.

## Day 6 — dashboard + review SLA

- **Review SLA vs delivery SLA**: we measure time from ticket creation to human approval. That fits the product honestly: the app has no email provider, so it cannot promise delivery time.
- **Pure policy function**: `app/sla.py` takes timestamps/status and returns a state plus deadline. Keeping it free of DB/HTTP concerns makes edge cases easy to test and ensures the API and dashboard agree.
- **UTC normalization**: Postgres may return timezone-aware or naive datetimes depending on configuration. `as_utc()` normalizes before subtraction so comparisons never mix naive and aware values.
- **Clock stop**: `approved_at` is a separate timestamp. If a row is updated later, SLA reporting still uses the moment a human actually decided; tickets approved after the deadline are `breached`, not quietly reclassified as `met`.
- **At risk math**: "last 25% of the window" is `remaining <= sla_hours * 0.25`. It is a small, explainable heuristic — no background scheduler or background jobs needed.
- **Dashboard query shape**: one owner-scoped SELECT, then in-memory evaluation of a small list. That is simpler than several SQL aggregates and completely fine for this scale; add SQL aggregation only when the queue is genuinely large.
- **Frontend loading state**: `Dashboard.jsx` renders metrics only after data exists, so the page never flashes misleading zeros while a request is in flight.

## Day 7 — testing depth

- **Coverage as a map, not a score**: `pytest-cov` showed exactly which branches were untested (auth failures, Gemini error handling, naive timestamps). I added tests for those behaviors, then reached 100% statement coverage — but the value is the failure-path tests, not the number.
- **Test the client without the network**: `httpx.MockTransport` returns canned Gemini responses. This covers request shape, header auth, malformed JSON, HTTP errors, and wrong vector sizes without ever calling Google or spending API quota.
- **Auth negative cases**: a valid-looking JWT can still be expired, signed with the wrong secret, typed as a refresh token, carry a non-numeric subject, or point to a deleted user. Each fails at a different guard in `deps.py`.
- **Test isolation matters**: the DB dependency override now rolls back after every request. Without that, a failed embedding update left a dirty object in the shared test session and the "unchanged" assertion lied. Production sessions close (and roll back) on teardown; tests should too.
- **Observable behavior over implementation**: AI-failure tests assert the ticket is still `new`, has no draft, and has only a `created` audit event. That protects the product rule even if the code around it changes.
- **Boundary tests**: SLA states flip exactly at the deadline and at the 25% at-risk threshold. Off-by-one errors are easiest to catch with exact boundary cases, not "roughly 3 hours ago" cases.

## Day 8 — CI

- **Service containers**: GitHub Actions can spin up a real Postgres/pgvector container next to the job. That keeps CI close to production behavior, which matters because SQLite cannot stand in for pgvector or the migration path.
- **Separate databases for separate jobs**: CI creates `draftdesk_test` for pytest and `draftdesk_migrate` for Alembic. The migration DB proves `upgrade head → downgrade base → upgrade head` is reversible without touching test data.
- **`npm ci` vs `npm install`**: `npm ci` installs exactly from `package-lock.json` and fails on drift. In CI that makes builds reproducible; locally `npm install` is fine when you intentionally change dependencies.
- **Coverage threshold as a gate**: `--cov-fail-under=95` turns coverage into a minimum quality signal. The number is not the goal, but it catches accidental drops when new code is added without tests.
- **CI configured is not CI running**: the workflow file is ready, but this workspace is not a Git repository and has no GitHub remote. Until it is pushed to GitHub, checks only run locally.

## Day 9 — deploy prep

- **CORS via env**: `CORS_ORIGINS` (comma-separated) overrides the dev allowlist, so the production Vercel origin can be allow-listed at deploy time without code edits. Dev defaults stay in `app/config.py`.
- **Frontend API base via env**: `VITE_API_URL` (defaults to `http://localhost:8000`) — the deployed frontend needs it pointing at the Render backend.
- **Deploy targets**: Render (backend, Docker + Postgres w/ pgvector) and Vercel (frontend). Full steps are in the README's Deploy section.
- **Deploy order matters**: backend first (env vars + migrations), then frontend with `VITE_API_URL` set to the Render URL.
