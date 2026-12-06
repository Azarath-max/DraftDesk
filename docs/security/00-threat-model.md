# 00 — Threat model

> **Status:** Implemented (this is a living document)
> **Code:** no runtime code; it guides every other chapter.

## The 60-second version

A threat model answers four questions:

1. What are we protecting?
2. Who might attack it?
3. How could they get in?
4. What are we doing about the realistic cases?

DraftDesk is a small multi-user support workspace. The most realistic bad day is not a nation
state; it is a curious user changing an ID, a bot guessing passwords, a malicious upload, or a
leaked token.

## Assets

| Asset | Why it matters | Where it lives |
| --- | --- | --- |
| User accounts | Identity and access | `users` table |
| Password hashes | Offline cracking if leaked | `users.hashed_password` |
| Session JWTs | Full account access while valid | Browser `localStorage` |
| Tickets and customer messages | Customer PII, business reputation | `tickets` table |
| Knowledge documents | Internal policy, may contain sensitive text | `knowledge_documents` table |
| AI provider key | Cost and data exposure | `GEMINI_API_KEY` env var |
| JWT signing key | Forge any session if leaked | `SECRET_KEY` env var |
| Inbound webhook secret | Inject tickets if leaked | `INBOUND_WEBHOOK_SECRET` env var |
| Database | Everything above | Postgres/pgvector |
| CI/CD and dependencies | Supply-chain path into production | GitHub, npm, PyPI |

## Actors

| Actor | Capability | Main risk |
| --- | --- | --- |
| Anonymous internet | Can reach public endpoints: register, login, inbound | Credential stuffing, floods |
| Normal member | Authenticated, owns their tickets | Curious ID swapping, abuse of imports |
| Malicious member | Same as above, willing to break rules | IDOR, spam, resource exhaustion |
| Compromised account | Valid token | Data theft until token expires |
| Admin | Can moderate/delete knowledge | Accidental or malicious deletion |
| Insider/operator | DB and env access | Bypasses app controls |
| Automated bot | High volume, low sophistication | Brute force, scraping, cost burn |
| Supply-chain attacker | Controls a dependency or action | Code execution in CI or runtime |

## Trust boundaries

A trust boundary is a place where data or control crosses from less trusted to more trusted.

```text
Browser ──HTTPS──► Edge/proxy ──► FastAPI ──► Postgres
                                   │
                                   ├──► Gemini API (outbound, third party)
                                   └──► Arbitrary public URLs (link import)

Inbound provider ──shared secret──► FastAPI
GitHub Actions ──packages──► build/runtime
```

Each boundary has a control:

- Browser → API: HTTPS, CORS, JWT validation, rate limits, validation.
- API → Postgres: parameterized ORM queries, owner filters in the query.
- API → Gemini: server-side key, strict response schema, citation allowlist.
- API → arbitrary URL: SSRF guards, scheme/port/private-IP checks, redirect re-checks, size caps.
- Provider → inbound: shared secret compared in constant time, rate limit, dedupe.
- CI → runtime: dependency audit, Dependabot, review before merge.

## STRIDE in DraftDesk terms

STRIDE is a checklist of threat categories.

| Category | Meaning | DraftDesk example | Control |
| --- | --- | --- | --- |
| **S**poofing | Pretending to be someone | Forged/expired JWT | Signature + expiry + `typ` check |
| **T**ampering | Changing data | Editing another user's ticket | Owner filter in every query |
| **R**epudiation | Denying an action | “I never approved that draft” | `audit_events` rows |
| **I**nformation disclosure | Leaking data | Reading a pending knowledge doc | Visibility rules return 404 |
| **D**enial of service | Making it unusable | Login flood, webhook flood | In-memory rate limits |
| **E**levation of privilege | Gaining rights | Member calling admin route | `get_current_admin` dependency |

## Top abuse cases and current controls

| Abuse case | Current control | Residual risk |
| --- | --- | --- |
| Password guessing | Per-IP and per-email login limits (5/min/email, 20/min/IP), bcrypt | Distributed botnets; no account lockout/MFA |
| Token theft via XSS | React escapes by default; no `dangerouslySetInnerHTML`; short 60-minute token | `localStorage` is readable by any injected script |
| ID swapping on tickets | `owner_id` is part of the lookup; 404 for others | Admin performance endpoint is intentionally broader |
| Reading unapproved knowledge | Non-admin sees only approved docs or their own rows | Admin sees all by design |
| Non-admin moderation | `get_current_admin` on approve/reject/delete | Manual SQL appointment is unaudited |
| Malicious upload | Extension allowlist, 10 MB cap, safe parsers, 50k-char text cap | No malware scan; parser bugs; zip bombs not explicitly measured |
| SSRF via link import | HTTP(S) only, no credentials, ports 80/443, `is_global` check, redirect re-validation | DNS rebinding between check and fetch |
| Flooding imports/AI | Size caps; auth required | No per-user import rate limit yet |
| Dependency compromise | `pip-audit`, `npm audit`, Dependabot, lockfile | No SBOM, CodeQL, or pinned hashes |
| Log leakage | Security events exclude secrets/bodies; request IDs only | Access logs include paths (IDs, not bodies) |

## Assumptions

- TLS is terminated by Render/Vercel. The app trusts the platform for transport security.
- The database is reachable only by the app (private network / local Docker).
- `SECRET_KEY` is strong and stored only in the platform environment.
- Admins are appointed deliberately via SQL.
- No regulated data (health, payment cards) should be stored.

If an assumption stops being true, revisit this page first.

## Exercises

1. Draw the trust boundaries again with the frontend on Vercel and the API on Render. Which
   hop is now over the public internet?
2. Add one abuse case for the admin account. What control would you add first?
3. Which asset would hurt most if leaked for 60 minutes, and why is token expiry relevant?

## Senior-review questions

- “What is the single most damaging realistic attack, and what stops it?”
- “Which control depends on an assumption we do not verify?”
- “What is intentionally out of scope, and who accepted that risk?”
