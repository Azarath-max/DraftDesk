# 10 — Runbooks

> **Status:** Manual procedures. Some steps assume Render/Vercel, but the logic is portable.
> **Read this when:** you need to change access, rotate a secret, or respond to an incident.

A runbook is a recipe. Follow it in order, write down what you did, and update it if a step was
wrong.

## 1. Appoint or remove an admin

There is no admin UI. Use SQL:

```sql
-- appoint
UPDATE users SET is_admin = true WHERE email = 'admin@example.com';

-- remove
UPDATE users SET is_admin = false WHERE email = 'admin@example.com';

-- verify
SELECT id, email, is_admin FROM users WHERE email = 'admin@example.com';
```

The app reloads the user on every authenticated request, so the change applies on the next
request. Removing admin does **not** invalidate existing JWTs, but the role is re-read from the DB,
so admin routes immediately return `403`.

Record who approved the change and why. This action is not audited by the app.

## 2. Rotate `SECRET_KEY` (JWT signing key)

Use when: the key leaked, a token theft is suspected, or on a schedule.

1. Generate a new key:
   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
2. Update `SECRET_KEY` in the Render environment.
3. Redeploy/restart.
4. Verify `/health` and a fresh login.
5. Confirm old tokens now return `401`.

**Effect:** every existing session is invalidated. That is the point.

## 3. Rotate the inbound webhook secret

1. Generate a new secret.
2. Update `INBOUND_WEBHOOK_SECRET` on the API.
3. Update the provider/adapter in the same maintenance window.
4. Send one test message; expect `201` or `200` (dedupe).
5. Confirm the old secret now returns `401`.

If the two sides are briefly out of sync, inbound messages fail. Plan the window.

## 4. Rotate the Gemini API key

1. Create a new key in Google AI Studio.
2. Update `GEMINI_API_KEY` on the API.
3. Redeploy.
4. Run one triage against a test ticket and confirm it returns a draft.
5. Delete/disable the old key at the provider.

A failed AI call returns `502`; it does not crash the request.

## 5. Rotate the database password

1. Create/update the DB user password in the provider.
2. Update `DATABASE_URL`.
3. Redeploy.
4. Verify `/health`, login, and one ticket read.

If migrations run on deploy, make sure the new credential can run them.

## 6. Suspected account compromise

1. Ask the user to change their password (no self-service reset exists yet).
2. Rotate `SECRET_KEY` to invalidate all sessions (heavy but effective).
3. If only one account is affected and you cannot rotate globally, disable the account:
   ```sql
   -- there is no disabled flag today; the safest current option is deleting or
   -- changing the password hash so old credentials stop working.
   ```
   A proper `is_active` flag is a planned improvement.
4. Review `draftdesk.security` logs for `auth.login_failed`, `rate_limit.exceeded`, and admin
   events.
5. Review the ticket audit trail for unexpected changes.
6. If admin was involved, remove admin with SQL and rotate the signing key.

## 7. Suspected secret leak

Treat any leaked secret as compromised; do not wait for proof.

| Secret | First action |
| --- | --- |
| `SECRET_KEY` | Rotate it (section 2) |
| `INBOUND_WEBHOOK_SECRET` | Rotate it (section 3) |
| `GEMINI_API_KEY` | Rotate it (section 4) |
| `DATABASE_URL` password | Rotate it (section 5) |
| GitHub token | Revoke in GitHub settings, review audit log |

Then search logs for use of the old credential and check for unexpected data changes. Write a
short incident note: what leaked, when, what it granted, what you rotated, and what remains.

## 8. Malicious or abusive knowledge document

1. As an admin, delete the document from the Knowledge page (or `DELETE /api/v1/knowledge/{id}`).
2. Search the logs for `knowledge.import_rejected` and the uploader's email.
3. If the user is abusive, remove their access (delete account or change password hash).
4. If a parser exploit is suspected, rotate secrets and check the host for unexpected processes.
5. Add a regression test for the abuse pattern.

Current limitation: uploads are not malware-scanned. Do not open a suspicious file outside the
app; delete it first.

## 9. Rate limits are blocking legitimate users

Limits live in `backend/app/rate_limit.py`:

```python
login_ip_limiter = RateLimiter(limit=20, window_seconds=60)
login_email_limiter = RateLimiter(limit=5, window_seconds=60)
register_ip_limiter = RateLimiter(limit=10, window_seconds=300)
inbound_ip_limiter = RateLimiter(limit=60, window_seconds=60)
```

Options, least risky first:

1. Wait for the window to expire (at most 5 minutes).
2. Raise the specific limit and redeploy.
3. Restart the process to clear all counters (also clears legitimate state).
4. If many users share one NAT IP, add a trusted-proxy-aware IP strategy before raising the IP
   limit. On Render, confirm `FORWARDED_ALLOW_IPS=*`; if `request.client` is the proxy for every
   request, the per-IP limit is effectively global.

Do not remove the login email limit; it is the main defense against distributed guessing.

## 10. Database backup and restore

Backups are provider-managed. The runbook is:

1. Confirm the provider's automated backup schedule and retention.
2. Restore into a **new** database, never over production.
3. Point a staging `DATABASE_URL` at the restored copy.
4. Run `alembic current` and compare with `alembic heads`.
5. Log in, open a ticket, and run one triage.
6. Record how long the restore took (RTO) and how much data was lost (RPO).

A backup that has never been restored is a hope, not a backup.

## 11. Breach notification checklist

If personal data may have been accessed:

- [ ] Contain: rotate secrets, disable accounts, block the path.
- [ ] Preserve evidence: export logs before they rotate.
- [ ] Determine scope: which users, which fields, what time window.
- [ ] Consult the legal/privacy owner for notification duties.
- [ ] Notify affected users clearly: what happened, what you did, what they should do.
- [ ] Write a post-incident review and add tests.

## 12. Emergency contacts and access

Keep this list outside the repository:

- who can change Render/Vercel env vars;
- who can access the database;
- who can rotate the Gemini key;
- who can force-push or revert `master`;
- who owns user communication.

## After every runbook use

1. Did every step work? If not, fix this file.
2. Did a control fail? Add a test or a new chapter note.
3. Did we learn a new abuse case? Add it to the threat model.
