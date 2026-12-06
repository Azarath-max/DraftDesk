# DraftDesk security handbook

> **Audience:** you can read Python and JavaScript, but you have little or no security
> background. Every term is defined before it is used.
>
> **Goal:** explain every security control in DraftDesk — what it is, why it matters, where
> the code lives, how the request flows, how to test it, and what is deliberately not built.

## How to use this handbook

Read in order the first time. Each chapter builds on the previous one.

| # | Chapter | What you will understand |
| --- | --- | --- |
| 00 | [Threat model](00-threat-model.md) | What we are protecting and from whom |
| 01 | [Auth and sessions](01-auth-and-sessions.md) | Passwords, JWTs, expiry, storage, MFA/SSO gaps |
| 02 | [Authorization](02-authorization.md) | IDOR/BOLA, ownership, admin checks, state machines |
| 03 | [Input, files, and links](03-input-files-and-links.md) | Validation, injection, XSS, uploads, SSRF |
| 04 | [Data protection](04-data-protection.md) | PII, TLS, encryption, logs, third parties |
| 05 | [API and edge](05-api-and-edge.md) | CORS, CSRF, headers, rate limits, WAF |
| 06 | [Infra and secrets](06-infra-and-secrets.md) | Env config, secret rotation, containers, backups |
| 07 | [Supply chain](07-supply-chain.md) | Dependencies, audits, Dependabot, SBOM |
| 08 | [Observability and IR](08-observability-and-ir.md) | Logs, request IDs, alerts, incident response |
| 09 | [Testing and release](09-testing-and-release.md) | Security tests, CI gates, OWASP mapping |
| 10 | [Runbooks](10-runbooks.md) | Step-by-step operator procedures |

Also read [`../CODEBASE_TOUR.md`](../CODEBASE_TOUR.md) for a non-security walkthrough of every
backend module, migration, frontend page, and request flow.

## Status legend

Every chapter starts with a status badge. Badges mean:

| Badge | Meaning |
| --- | --- |
| **Implemented** | The code exists and is covered by tests |
| **Implemented (basic)** | The code exists, but a known limitation is documented |
| **Planned** | Not built; the chapter explains the target design |
| **Manual** | Done by an operator outside the app (SQL, cloud console, etc.) |

## Current snapshot

| Area | Status | Where the code lives | Chapter |
| --- | --- | --- | --- |
| Password hashing | **Implemented** | `backend/app/security.py` | 01 |
| JWT issue/verify | **Implemented (basic)** | `backend/app/security.py`, `deps.py` | 01 |
| Token storage in browser | **Implemented (known risk)** | `frontend/src/api.js` (`localStorage`) | 01 |
| Refresh tokens, revocation, MFA, SSO | **Planned** | — | 01 |
| Owner-scoped tickets | **Implemented** | `backend/app/tickets.py` | 02 |
| Shared/admin-governed knowledge | **Implemented** | `backend/app/knowledge.py` | 02 |
| Permission system (RBAC) | **Planned** | binary `is_admin` today | 02 |
| Input validation | **Implemented** | `backend/app/schemas.py` | 03 |
| Upload caps + SSRF guards | **Implemented** | `backend/app/ingest.py` | 03 |
| Malware scanning / DLP | **Planned** | — | 03, 04 |
| Security headers | **Implemented** | `backend/app/security_headers.py` | 05 |
| Rate limiting | **Implemented (basic)** | `backend/app/rate_limit.py` | 05 |
| Distributed rate limiting / WAF | **Planned** | — | 05 |
| Secret handling | **Implemented (basic)** | `backend/app/config.py`, `.env.example` | 06 |
| KMS / field-level encryption | **Planned** | — | 04, 06 |
| Dependency audits | **Implemented** | `.github/workflows/ci.yml`, `dependabot.yml` | 07 |
| SBOM / CodeQL / SAST | **Planned** | — | 07, 09 |
| Security-event logging | **Implemented** | `backend/app/security_log.py` | 08 |
| Alerts / SIEM / Sentry | **Planned** | — | 08 |

## The story so far

The repository is built like a learning journal: code comments say “Day 3” for AI triage and
“Day 10” for the inbound webhook, and Alembic migrations show the schema growing one concern at
a time.

1. **Tickets first.** Users own their tickets. Every ticket query includes `owner_id`, so one
   user's ticket looks missing to another user.
2. **AI triage with a human gate.** Gemini classifies and drafts, but plain code
   (`routing.py`) decides that every draft stops at `awaiting_review`. A person approves or
   rejects it.
3. **Knowledge base.** Documents started owner-scoped. Embeddings made semantic retrieval
   possible, but every user still had a private collection.
4. **Shared knowledge + approval (commit `899bf65`).** Approved documents became a team source
   of truth. Member submissions start `pending`; admins approve or reject them; only admins
   delete; imports accept PDF/DOCX/XLSX/public links with size and SSRF guards.
5. **Security hardening (this pass).** Added security headers, in-process rate limits for auth
   and inbound, a structured security-event log, Python dependency auditing, Dependabot, and
   focused authorization/abuse tests. The larger items (cookie refresh tokens, MFA, SSO, RBAC,
   ClamAV, DLP, KMS, Redis, WAF, SIEM) are documented as future work instead of half-built.

That history matters: the project deliberately prefers a small control that is tested and
explained over a large control that is only decorative.

## Glossary

- **Authentication (authn):** proving who you are (login).
- **Authorization (authz):** deciding what you may do (owner? admin?).
- **Hash:** a one-way fingerprint. Passwords are hashed, never encrypted, because you only need
  to compare them, not read them back.
- **Salt:** random bytes added to a password before hashing so identical passwords produce
  different hashes.
- **JWT:** a signed token containing claims (`sub`, `exp`, `typ`). Signed means tamper-evident,
  not secret — anyone can read the payload.
- **Bearer token:** whoever holds it is treated as the user. It must never leak.
- **IDOR / BOLA:** Insecure Direct Object Reference / Broken Object Level Authorization. User A
  changes an ID and reaches user B's record.
- **SSRF:** Server-Side Request Forgery. Tricking the server into fetching an internal URL.
- **XSS:** Cross-Site Scripting. Injecting script into a page another user views.
- **CSRF:** Cross-Site Request Forgery. Another site makes the browser send an authenticated
  request.
- **CORS:** Cross-Origin Resource Sharing. Browser rule for which origins may read API
  responses.
- **CSP:** Content-Security-Policy. Browser rule for which scripts/resources may load.
- **HSTS:** HTTP Strict Transport Security. Tells browsers to use HTTPS only.
- **PII:** Personally Identifiable Information (email, message content, etc.).
- **SIEM:** Security Information and Event Management. A system that collects and alerts on logs.
- **SAST / DAST:** Static / Dynamic Application Security Testing (scan code / scan a running app).
- **RBAC / ABAC:** Role- / Attribute-Based Access Control.

## Hands-on quick start

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_hardening.py tests/test_security.py
.\.venv\Scripts\python.exe -m ruff check app tests migrations
```

```powershell
cd D:\DraftDesk
curl.exe -i http://localhost:8000/health
```

Look for the security headers in the response and an `x-request-id` header. Then read the
chapter that matches the control you are curious about.

## Questions to keep asking

These are the same questions a senior reviewer asks. Each chapter ends with a tailored version.

1. What are the assets, and what is the worst realistic abuse?
2. Where are credentials stored, and how are they revoked?
3. Can user A reach user B's object by changing an ID?
4. Can untrusted input reach a shell, SQL string, HTML page, or outbound request?
5. What happens when the service is flooded or a dependency is compromised?
6. What do the logs contain, and who looks at them?
7. Which controls are tested, and which are only claimed?
8. What is the recovery plan if a secret leaks?

## Rules for this handbook

- A control is marked **Implemented** only when code and a test exist.
- A known gap is written down, not hidden.
- “Planned” means deliberately deferred to avoid over-engineering, not forgotten.
- File references point to the module and function, not a line number, so they stay valid as
  the code changes.
