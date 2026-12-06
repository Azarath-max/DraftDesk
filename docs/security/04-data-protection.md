# 04 — Data protection and privacy

> **Status:** Implemented (basic). KMS, field-level encryption, and DLP are **Planned**.
> **Code:** `backend/app/models.py`, `schemas.py`, `observability.py`, `security_log.py`,
> `security_headers.py`, `ai.py`
> **Tests:** `backend/tests/test_auth.py`, `test_security.py`, `test_hardening.py`

## The 60-second version

Data protection is about knowing what you store, who can read it, how it moves, and how it is
deleted. DraftDesk:

- never returns password hashes;
- keeps secrets in environment variables;
- relies on HTTPS at the platform edge;
- writes security logs without passwords, tokens, or message bodies;
- deletes tickets and knowledge when their owner is deleted (database cascade).

It does **not** encrypt individual database columns. Ticket and knowledge text must remain
searchable (including pgvector similarity), so field-level encryption is a deliberate future
project, not a switch to flip.

## Words you need

| Term | Plain English |
| --- | --- |
| PII | Personally Identifiable Information. Email, message text, names, etc. |
| Data at rest | Stored data (DB disk, backups). |
| Data in transit | Data moving over the network. |
| TLS | Encryption for network traffic (HTTPS). |
| Encryption at rest | Disk/volume encryption provided by the platform. |
| Field-level encryption | Encrypting specific columns inside the app. |
| KMS | Key Management Service. Stores and rotates encryption keys. |
| DLP | Data Loss Prevention. Detecting/blocking sensitive data. |
| Least exposure | Return and log only the fields needed. |
| Retention | How long data is kept before deletion. |

## PII map

| Data | Table / place | Who can read it | Notes |
| --- | --- | --- | --- |
| Account email | `users.email` | Owner, admins via performance endpoint | Needed for login |
| Password hash | `users.hashed_password` | Nobody through the API | bcrypt, never returned |
| Ticket customer email/body | `tickets` | Ticket owner | Personal inbox |
| AI draft / human edits | `tickets.draft_reply` | Ticket owner | Not written to audit detail |
| Knowledge content | `knowledge_documents.content` | All users if approved; owner/admin if not | Could contain internal policy |
| Audit actor email | `audit_events.actor_email` | Ticket owner | Snapshot so later profile edits do not rewrite history |
| Access logs | Process stdout / platform logs | Operators | Method, path, status, duration, request id |
| Security events | Process stdout / platform logs | Operators | Event name, IP, email on failed login, object ids |
| Secrets | Environment variables | Platform/operators | Never in git or API responses |

## How DraftDesk protects data

### In transit

- Render/Vercel terminate TLS for the public endpoints.
- `ENABLE_HSTS=true` adds `Strict-Transport-Security` **only** when the API is actually served
  over HTTPS (chapter 05). Enabling it on plain HTTP does nothing; enabling it too early can lock
  a misconfigured host into HTTPS.
- CORS restricts which browser origins may call the API.

### At rest

- Postgres runs on a platform volume; disk encryption is the provider's responsibility.
- Backups inherit the provider's encryption settings.
- There is no application-level column encryption today.

### Least exposure in responses

- `schemas.UserRead` has `id`, `email`, `is_admin` only. `hashed_password` is not in the schema,
  so it cannot accidentally serialize.
- `TicketRead` returns ticket fields, not the owner's password or internal counters.
- `KnowledgeRead` returns `owner_email`, not the full user object.
- Errors are generic for authentication (`Invalid email or password`). Import errors are safe
  messages produced by `IngestError`, not raw parser tracebacks.

### Least exposure in logs

- `observability.RequestContextMiddleware` logs method, path, status, duration, and request id.
  It does not log query strings or bodies.
- `security_log.log_event` writes one line per event and truncates values. Callers pass only
  event metadata.
- `auth.login` logs the attempted email on failure but never the password.
- `knowledge.import_link` deliberately does not log the URL, because query strings can carry
  tokens.
- `tickets.edit_draft` writes “Agent edited the AI draft” to the audit trail, not the draft text.

### Third-party data sharing

`tickets.triage_ticket` sends the ticket subject/body and the top-3 approved knowledge excerpts to
Gemini. That is necessary for the feature, but it is still data leaving your boundary. The API key
is server-side; the browser never sees it. Before using real customer data, review the AI
provider's data-use/training terms and retention settings.

### Deletion

- `users` has cascade relationships to tickets and knowledge. Deleting a user deletes their
  tickets and documents.
- Deleting a ticket cascades its audit events.
- Knowledge deletion is admin-only and logged as `knowledge.deleted`.
- There is no automated retention schedule yet; deletion is manual.

## Where the code is

| File | Responsibility |
| --- | --- |
| `models.py` | Tables, cascade rules, snapshot actor email |
| `schemas.py` | Response shapes that exclude secrets |
| `observability.py` | Access log with request id |
| `security_log.py` | Structured security events with bounded fields |
| `security_headers.py` | Browser hardening headers |
| `ai.py` | Third-party request construction and error messages |
| `knowledge.py` | Import rejection logging without URLs/bodies |

## How this came to be

- The first API returned ORM objects directly. Adding `UserRead` made “never return the hash” an
  explicit schema rule rather than a convention.
- Audit events were added for ticket approval. The draft text was intentionally excluded because
  it can contain customer PII.
- The knowledge import feature made data sharing with Gemini broader, so the prompt and the
  response contract were kept strict.
- The security pass added a dedicated security logger and headers, and documented the
  encryption/retention gaps instead of implying they were solved.

## Known gaps

| Gap | Consequence | Upgrade path |
| --- | --- | --- |
| No field-level encryption | DB/backup access exposes plaintext | KMS-backed envelope encryption for selected columns; blind indexes if lookup is needed |
| pgvector needs plaintext | Encrypting knowledge text breaks similarity search | Encrypt at the volume/DB layer; restrict DB access; document the tradeoff |
| No DLP | Sensitive text can be imported | Pattern detection with `off/warn/block` |
| No retention job | Old data stays forever | Scheduled deletion/anonymization policy |
| No data export | Users cannot take their data | Export endpoint with audit |
| Backups not tested here | Restore may fail when needed | Restore drill with RPO/RTO targets |

## Hands-on checks

Inspect a user response and confirm there is no hash:

```powershell
curl.exe -s http://localhost:8000/api/v1/auth/me -H "Authorization: Bearer <token>"
```

Search the codebase for accidental secret exposure:

```powershell
cd D:\DraftDesk
git grep -n "hashed_password" -- frontend
git grep -n "GEMINI_API_KEY" -- frontend
```

Both should be empty.

Read a request log line and a security event in the terminal running uvicorn. Confirm the
security line contains `event=...` and no password or message body.

## Senior-review questions

- “What PII do we store, where, and for how long?”
- “If the database backup leaked, what would be readable?”
- “Do logs contain message bodies, tokens, or full URLs?”
- “What data leaves the boundary to the AI provider?”
- “Can a user delete their data, and does deletion cover backups?”

## Next step

Write the retention policy and run a restore drill before adding encryption. Encryption protects
a stolen disk; retention protects a working system.
