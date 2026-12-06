# 09 — Security testing and release

> **Status:** Implemented (basic). DAST, SAST, and a formal pen test are **Planned**.
> **Code/config:** `backend/tests/`, `.github/workflows/ci.yml`, `backend/tests/conftest.py`
> **Read this if:** you want to know what the tests actually prove.

## The 60-second version

A security claim without a test is a hope. DraftDesk's tests target the failure paths:

- bad/expired/wrong-type JWTs;
- another user's ticket (IDOR);
- unapproved knowledge visibility;
- member attempts at admin actions;
- rate-limit 429s and security events;
- unsafe file/link imports and redirects;
- invalid AI output and invented citations.

CI runs those tests with a 95% coverage gate, plus lint, `pip-audit`, frontend build, and
`npm audit`.

## Words you need

| Term | Plain English |
| --- | --- |
| Unit test | Tests one function in isolation. |
| Integration test | Tests several pieces together (API + DB). |
| Regression test | A test that stops a fixed bug from returning. |
| Coverage | Percentage of lines executed by tests. High coverage ≠ secure. |
| Fixture | Reusable test setup (DB session, client, fake AI). |
| Mock/fake | A stand-in for an external dependency. |
| SAST | Static Application Security Testing (scan source). |
| DAST | Dynamic Application Security Testing (scan a running app). |
| Pen test | A human-driven attack simulation. |
| Release gate | A check that must pass before shipping. |

## The test suite

| File | What it proves |
| --- | --- |
| `test_auth.py` | Register/login/me, hash never returned, duplicate email, short password, missing token |
| `test_security.py` | Malformed/forged/expired/wrong-type tokens, bcrypt errors, 72-byte password limit, weak key refusal |
| `test_hardening.py` | Security headers, HSTS opt-in, login/register/inbound limits, security-event logs |
| `test_observability.py` | Request id echo/replacement, access log fields |
| `test_tickets.py` | Ownership (404 for others), status transitions, draft edit, approve/reject, triage guardrails |
| `test_knowledge.py` | Shared approved docs, private pending docs, member/admin edit rules, admin approve/reject/delete, imports |
| `test_ingest.py` | File caps, parser errors, link scheme/port/private-IP checks, redirects, size caps |
| `test_inbound.py` | Secret required/compared, dedupe retries, concurrent retry, unknown owner |
| `test_routing.py` | State machine, urgent escalation, citation validation |
| `test_sla.py` | SLA boundaries and timezone handling |
| `test_dashboard.py` | Dashboard aggregates and approval quality |

### Fixtures that matter

`backend/tests/conftest.py`:

- creates a separate `draftdesk_test` database with pgvector;
- replaces Gemini with `FakeGeminiClient`, so no network or API key is needed;
- overrides `get_db` with a session that rolls back after each test;
- **resets all rate limiters before and after every test** (`_reset_rate_limits`), so tests do
  not leak counters into each other;
- provides `auth_headers`, `other_headers`, and `admin_headers`; `promote_to_admin` mirrors the
  manual SQL appointment.

## What the security tests actually catch

- **Auth:** a token signed with another key, an expired token, a `refresh` token used as an access
  token, a non-numeric `sub`, and a token for a deleted user all return `401`.
- **IDOR:** user B gets `404` for user A's ticket. A member gets `404` for another member's
  pending knowledge. A non-owner gets `403` when editing a shared knowledge doc.
- **Privilege:** approve/reject/delete knowledge return `403` for members.
- **Abuse:** the sixth login for one email is `429`; register and inbound limits return `429`;
  the security logger records the event but not the password.
- **Imports:** `.doc` is rejected, empty files are rejected, `127.0.0.1` and `file://` are
  rejected, and an oversized linked page is rejected.
- **AI:** malformed JSON or invented citation ids become `502`, not a bad ticket.

Coverage is a signal, not proof. A line can execute without its behavior being asserted. Read a
test before trusting the percentage.

## CI gates

`.github/workflows/ci.yml` runs on push to `master`, pull requests, and manual dispatch.

Backend job:

1. Start `pgvector/pgvector:pg17`.
2. Install Python dependencies.
3. `pip-audit -r requirements.txt`.
4. Create test and migration databases.
5. `alembic upgrade head`, then `downgrade base`, then `upgrade head` (reversibility).
6. `ruff check app tests migrations`.
7. `pytest --cov=app --cov-fail-under=95`.

Frontend job:

1. `npm ci`.
2. `npm run build`.
3. `npm audit --omit=dev --audit-level=high`.

The workflow token is `contents: read`.

## Mapping to OWASP Top 10 (2021)

| OWASP category | DraftDesk control | Where |
| --- | --- | --- |
| A01 Broken Access Control | Owner-scoped queries, admin dependency, IDOR tests | `tickets.py`, `knowledge.py`, `deps.py` |
| A02 Cryptographic Failures | bcrypt, strong key validation, TLS at edge, HSTS opt-in | `security.py`, `config.py`, `security_headers.py` |
| A03 Injection | Pydantic validation, SQLAlchemy parameters, React escaping | `schemas.py`, `models` queries, frontend |
| A04 Insecure Design | Human approval gate, server-side state machine | `routing.py` |
| A05 Security Misconfiguration | Headers, CORS allowlist, env-based config | `main.py`, `config.py` |
| A06 Vulnerable Components | `pip-audit`, `npm audit`, Dependabot | CI, `dependabot.yml` |
| A07 Auth Failures | bcrypt, generic errors, rate limits, expiry | `auth.py`, `security.py`, `rate_limit.py` |
| A08 Data/Software Integrity | Lockfile, CI, least-privilege token | CI |
| A09 Logging/Monitoring Failures | Request ids, security events, ticket audit | `observability.py`, `security_log.py` |
| A10 SSRF | Scheme/port/private-IP/redirect checks | `ingest.py` |

## Release checklist

Before merging a security-relevant change:

- [ ] The change has a test for the failure path, not only the happy path.
- [ ] No secret, token, password, or real customer data appears in code/tests/logs.
- [ ] Authorization is checked on the server for every new route.
- [ ] New input has a length/type cap.
- [ ] New outbound request has an allowlist/timeout/size cap.
- [ ] `pytest`, `ruff`, `npm run build`, `pip-audit`, and `npm audit` pass.
- [ ] The relevant handbook chapter status is updated.
- [ ] Rollback is possible (migration is reversible or documented).

## Known gaps

| Gap | Consequence | Upgrade path |
| --- | --- | --- |
| No DAST | Running-app bugs can hide | OWASP ZAP baseline against a preview deploy |
| No SAST | First-party code is not scanned | CodeQL or Semgrep |
| No dependency-review action | Risky new deps can slip in | `dependency-review-action` on PRs |
| No fuzzing | Parser edge cases are under-tested | Fuzz PDF/DOCX/XLSX inputs |
| No load test | Rate limits and DoS behavior are untested at scale | k6/Locust baseline |
| No pen test | Unknown unknowns remain | Periodic external review |

## Hands-on checks

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pytest -q --cov=app --cov-report=term-missing --cov-fail-under=95
.\.venv\Scripts\python.exe -m ruff check app tests migrations
```

```powershell
cd D:\DraftDesk\frontend
npm.cmd run build
npm.cmd audit --omit=dev --audit-level=high
```

Pick one test from `test_hardening.py` and break the code on purpose (for example, remove the
`X-Frame-Options` header) to confirm the test fails. That is how you learn what a test protects.

## Senior-review questions

- “Which security properties are tested, and which are only assumed?”
- “Does coverage include the failure paths?”
- “What stops a vulnerable dependency from merging?”
- “Can a security regression ship without a failing test?”
- “What is the rollback plan if a release is bad?”

## Next step

Add `dependency-review-action` and an OWASP ZAP baseline against a preview deployment. Both
give new information without changing application code.
