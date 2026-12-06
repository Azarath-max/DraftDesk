# 08 — Observability and incident response

> **Status:** Implemented (basic). Alerts, Sentry, and SIEM are **Planned**.
> **Code:** `backend/app/observability.py`, `security_log.py`, `auth.py`, `inbound.py`,
> `knowledge.py`, `tickets.py`
> **Tests:** `backend/tests/test_observability.py`, `test_hardening.py`

## The 60-second version

You cannot respond to what you cannot see. DraftDesk has two log streams:

1. **Access logs** — one line per request with method, path, status, duration, and a request id.
2. **Security events** — one line per security-relevant action, with an event name and bounded
   metadata.

There is no alerting yet. Logs go to the process output, which the platform captures. The
incident runbook is in [chapter 10](10-runbooks.md).

## Words you need

| Term | Plain English |
| --- | --- |
| Log | Timestamped text about something that happened. |
| Metric | A number over time (request rate, error rate, latency). |
| Trace | The path of one request across services. |
| Request id | A unique id attached to one request so log lines can be joined. |
| Security event | A log line with a stable event name for security-relevant actions. |
| Alert | A rule that notifies a human when a metric/log crosses a threshold. |
| SIEM | A system that centralizes logs and runs detection rules. |
| Incident | A confirmed or suspected security problem. |
| Runbook | Step-by-step procedure for handling an incident. |
| PII | Personally Identifiable Information. |

## How DraftDesk logs

### Access log (`draftdesk.access`)

`RequestContextMiddleware` is pure ASGI. For each HTTP request it:

1. Reads `X-Request-ID` if it matches `^[A-Za-z0-9_-]{1,64}$`; otherwise generates a random id.
2. Stores the id in `scope["state"]["request_id"]`.
3. Adds `X-Request-ID` to the response.
4. Times the request.
5. Logs `METHOD PATH -> STATUS DURATIONms id=...`.
6. Logs an exception (with traceback) if the app raises.

The client can supply an id for support, but only a short safe value is echoed. A malicious value
cannot inject newlines or blow up the log.

### Security events (`draftdesk.security`)

`security_log.log_event` writes `event=<name> key=value ...`. It adds the client IP and request
id when a `Request` is available, replaces newlines, and truncates values to 200 characters.
Callers pass only metadata — never passwords, tokens, message bodies, or full link URLs.

Current event catalogue:

| Event | Level | When | Useful fields |
| --- | --- | --- | --- |
| `auth.login_failed` | WARNING | Bad email/password | `email`, `ip`, `request_id` |
| `rate_limit.exceeded` | WARNING | Any limiter blocks | `scope`, `key`, `retry_after` |
| `inbound.rejected` | WARNING | Bad shared secret | `reason`, `ip` |
| `knowledge.import_rejected` | WARNING | File/link rejected | `source`, `reason`, `filename` (file only) |
| `knowledge.delete_denied` | WARNING | Non-admin delete | `document_id`, `actor` |
| `knowledge.approved` | INFO | Admin approves | `document_id`, `actor` |
| `knowledge.rejected` | INFO | Admin rejects | `document_id`, `actor` |
| `knowledge.deleted` | INFO | Admin deletes | `document_id`, `actor` |

There is also the ticket audit trail in the database (`audit_events`), which records created,
triaged, draft edited, status changed, approved, and rejected per ticket. That is product audit,
not security logging; it is queryable through the API.

## Detection ideas (not built)

If this were production, add:

- alert when `auth.login_failed` for one email exceeds N in 5 minutes;
- alert when `rate_limit.exceeded` spikes (possible attack);
- alert when `knowledge.delete_denied` appears (member probing admin routes);
- alert when `knowledge.import_rejected` spikes (upload abuse);
- alert on inbound 401 rate;
- alert on 5xx rate and p95 latency;
- weekly review of admin actions.

These need a log drain (Better Stack, Datadog, CloudWatch) and a rule engine. Today they are
manual greps.

## Incident response phases

| Phase | Goal | DraftDesk-specific actions |
| --- | --- | --- |
| Preparation | Know the plan | Keep env access list short; test restore; know how to rotate keys |
| Detection | Notice | Search platform logs for security events and 5xx spikes |
| Containment | Stop the bleeding | Rotate `SECRET_KEY` (logs everyone out), rotate inbound/Gemini/DB secrets, scale down |
| Eradication | Remove the cause | Patch the bug, remove malicious docs, revoke admin SQL change |
| Recovery | Return to normal | Redeploy, verify `/health`, watch logs, restore data if needed |
| Lessons | Prevent repeat | Write what happened, add a test, update this handbook |

## Where the code is

| File | Responsibility |
| --- | --- |
| `observability.py` | Request id, access log, exception log |
| `security_log.py` | Event format, IP/request-id enrichment, safe truncation |
| `auth.py` | Login failure event |
| `inbound.py` | Invalid secret event |
| `knowledge.py` | Import/moderation events |
| `tickets.py` | DB-backed ticket audit events |

## How this came to be

- Request ids and access logs came first because debugging a user report without one is painful.
- Ticket audit events were added with the approval workflow so “who approved this?” has an
  answer.
- Knowledge moderation had no DB audit, so the security pass added security log events.
- Alerting/Sentry/SIEM were deliberately not added: they require accounts, keys, and ongoing
  operations. The event names are stable so a future drain can use them.

## Known gaps

| Gap | Consequence | Upgrade path |
| --- | --- | --- |
| Logs only on stdout | Lost on redeploy unless the platform retains | Enable platform log retention / drain |
| No alerts | Attacks are noticed manually | Add rules for the events above |
| No error tracking | 5xx debugging is manual | Sentry with PII scrubbing |
| No SIEM | No correlation across services | Log drain + detection rules |
| No log levels config | WARNING/INFO fixed by call | Add `LOG_LEVEL` setting |

## Hands-on checks

Run the log tests:

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_observability.py tests/test_hardening.py
```

Trigger a failed login against a running API and look at the terminal:

```powershell
curl.exe -s -o NUL -X POST http://localhost:8000/api/v1/auth/login `
  -H "Content-Type: application/json" `
  -d '{\"email\":\"study@example.com\",\"password\":\"wrongpass1\"}'
```

You should see a line like:

```text
event=auth.login_failed email=study@example.com ip=127.0.0.1 request_id=...
```

Confirm the password is absent.

## Senior-review questions

- “Where do logs go, how long are they kept, and who can read them?”
- “Can one request be followed across all log lines?”
- “Do logs contain PII or secrets?”
- “What would page a human at 2 a.m., and is that rule tested?”
- “What is the first containment step for a leaked signing key?”

## Next step

Add a log drain and three alerts: login failures, rate-limit spikes, and 5xx rate. That is enough
to turn the existing events into an early-warning system.
