# 05 — API and edge controls

> **Status:** Implemented (basic). Distributed rate limiting, WAF, and a full CSP are **Planned**.
> **Code:** `backend/app/main.py`, `security_headers.py`, `rate_limit.py`, `observability.py`,
> `auth.py`, `inbound.py`, `config.py`
> **Tests:** `backend/tests/test_hardening.py`, `test_observability.py`

## The 60-second version

Browser-facing APIs need edge rules so a bug elsewhere is harder to exploit:

- **CORS** says which origins may read responses.
- **Security headers** tell the browser to avoid sniffing, framing, and referrer leaks.
- **Rate limits** make guessing and flooding expensive.
- **CSRF** matters only if the browser sends credentials automatically. DraftDesk uses a Bearer
  header, so CSRF risk is low; it would rise with cookie auth.
- A **WAF** is an edge service, not app code. It is documented, not hand-built.

## Words you need

| Term | Plain English |
| --- | --- |
| Origin | Scheme + host + port (`https://app.example.com`). |
| CORS | Browser rule for cross-origin reads. Not a server-to-server firewall. |
| Preflight | Browser `OPTIONS` request before certain cross-origin calls. |
| CSRF | Another site makes the browser send an authenticated request. |
| Security header | A response header that constrains browser behavior. |
| HSTS | Forces HTTPS for future requests. |
| CSP | Restricts scripts/frames/resources a page may load. |
| Rate limit | Maximum attempts per key per time window. |
| Fixed window | Count resets at a fixed timestamp. Simple, allows bursts at boundaries. |
| Sliding window | Counts over a moving interval. Smoother, more state. |
| WAF | Web Application Firewall at the edge (managed rules, bot rules). |

## CORS

`main.py` configures `CORSMiddleware` with `settings.cors_origins`. In dev the allowlist is
`localhost:5173` and `127.0.0.1:5173` (plus 5174, because Vite moves when the port is busy). In
production set `CORS_ORIGINS` to the exact Vercel origin as a **JSON array**:

```text
CORS_ORIGINS=["https://your-app.vercel.app"]
```

Notes:

- `allow_credentials=True` is present, but authentication uses an `Authorization` header, not a
  cookie, so the browser does not attach credentials automatically. There is no CSRF token today
  because there is no cookie session.
- `allow_methods` and `allow_headers` are `*` for convenience. Tightening them to the actual
  methods/headers is a small future improvement.
- `expose_headers=["X-Request-ID"]` lets the frontend read the request id for support.

CORS is enforced by browsers, not by curl. A server-to-server request ignores it.

## Security headers

`SecurityHeadersMiddleware` is a small pure-ASGI middleware. It wraps the response-start message
and appends:

| Header | Value | Why |
| --- | --- | --- |
| `X-Content-Type-Options` | `nosniff` | Stop MIME sniffing that can turn text into script |
| `X-Frame-Options` | `DENY` | Block clickjacking via frames |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Do not leak paths to other sites |
| `Permissions-Policy` | `geolocation=(), microphone=(), camera=()` | Disable features the API does not need |
| `Content-Security-Policy` | `frame-ancestors 'none'` | Modern frame protection; safe for JSON and Swagger |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains` | Only when `ENABLE_HSTS=true` |

Why not a full script CSP? The backend serves JSON, plus Swagger UI at `/docs`. A restrictive
script CSP would break Swagger or need exceptions. The frontend is a separate origin (Vercel), so
its full CSP belongs in the frontend host configuration, not the API.

Why pure ASGI? It avoids buffering response bodies and works for streaming responses. It only
touches `http.response.start`.

HSTS is opt-in because sending it over HTTP is ignored, and sending it too early can lock a
misconfigured host into HTTPS. Set `ENABLE_HSTS=true` only after HTTPS is confirmed.

## Rate limiting

`rate_limit.RateLimiter` is a fixed-window counter:

```text
hit(key):
  now = monotonic()
  if key missing or window expired:
      count = 0; reset_at = now + window
  count += 1
  store (count, reset_at)
  allowed = count <= limit
  retry_after = ceil(reset_at - now)
```

Properties:

- `threading.Lock` protects the dict because FastAPI sync handlers run in a thread pool.
- `time.monotonic` is used so wall-clock changes cannot extend or shorten a window.
- Expired keys are pruned when the table grows past 10,000 entries, so memory is bounded.
- `Retry-After` tells the client how long to wait.
- A blocked attempt emits `rate_limit.exceeded` with scope, key, and retry-after.

Limits applied today:

| Scope | Key | Limit | Source |
| --- | --- | --- | --- |
| Login | Client IP | 20 / minute | `auth.login` |
| Login | Email | 5 / minute | `auth.login` |
| Register | Client IP | 10 / 5 minutes | `auth.register` |
| Inbound webhook | Client IP | 60 / minute | `inbound.receive_message` |

The inbound limit runs **before** the shared-secret check, so secret guessing is expensive.

Two keys for login matter: the IP limit stops one host from spraying many accounts; the email
limit stops many hosts from spraying one account.

### What in-memory limits do not do

- They reset on restart/deploy.
- Each replica has its own counter; 3 replicas effectively multiply the limit.
- They are not a substitute for a WAF or bot management.
- They use the TCP peer address and deliberately do **not** trust `X-Forwarded-For` (spoofable
  unless a trusted proxy rewrites it). Behind Render, set `FORWARDED_ALLOW_IPS=*` so uvicorn
  rewrites `request.client` to the real client IP; otherwise every request looks like the proxy
  and the per-IP limits become one global limit. Never use `*` on a directly exposed host.

Upgrade path: keep the same `enforce(limiter, key, ...)` call shape, but back `RateLimiter` with
Redis (`INCR` + `EXPIRE`) or a managed limiter. The endpoint code should not change.

## CSRF

CSRF requires the browser to attach credentials automatically. DraftDesk uses
`Authorization: Bearer`, which a cross-site form cannot set, so CSRF is currently low risk. If
you move to an `HttpOnly` cookie refresh token, add:

- `SameSite=Lax` or `Strict`;
- a CSRF token or double-submit cookie for state-changing routes;
- an origin check on cookie-authenticated endpoints.

## Error handling

- Auth failures return a generic `401` (`Invalid email or password`), so account existence does
  not leak.
- Ownership failures return `404`, not `403`, so object existence does not leak.
- Admin actions return `403`.
- Rate limits return `429` + `Retry-After`.
- Import failures return safe `IngestError` messages, not parser tracebacks.
- AI failures return `502` with a short provider message.

FastAPI's validation errors (`422`) include field names but not the submitted secret values.

## Where the code is

| File | Responsibility |
| --- | --- |
| `main.py` | CORS, request id, security headers, router wiring |
| `security_headers.py` | Header middleware and HSTS flag |
| `rate_limit.py` | Fixed-window limiter and `enforce` helper |
| `auth.py` | Login/register limits |
| `inbound.py` | Inbound limit before secret check |
| `observability.py` | Request id and access log |
| `config.py` | `cors_origins`, `enable_hsts` |

## How this came to be

- CORS and request ids existed before the security pass.
- The security pass added headers and rate limiting because they are cheap, local, and directly
  answer “can we be framed, sniffed, or brute-forced?”
- Redis and a WAF were deliberately excluded: they add infrastructure and operational cost that
  this single-instance app does not yet need.
- The limiter was written in-house instead of adding a dependency, because the algorithm is small
  and easy to test.

## Hands-on checks

Inspect headers:

```powershell
curl.exe -i http://localhost:8000/health
```

Trigger the login limit:

```powershell
1..6 | ForEach-Object {
  curl.exe -s -o NUL -w "%{http_code}`n" -X POST http://localhost:8000/api/v1/auth/login `
    -H "Content-Type: application/json" `
    -d '{\"email\":\"limit@example.com\",\"password\":\"wrongpass1\"}'
}
```

The sixth request should be `429`. Check the `Retry-After` header with `-i` and look for
`event=rate_limit.exceeded` in the uvicorn log.

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_hardening.py tests/test_observability.py
```

## Senior-review questions

- “Which origins are allowed in production, and is the list exact?”
- “What happens when the service is flooded, and where does the limit live?”
- “Does the rate limiter trust a spoofable header?”
- “Is there a full CSP, and if not, where is it enforced?”
- “How would this change if auth moved to cookies?”

## Next step

Add Redis-backed limits only when there is more than one API instance. A WAF belongs in front of
the platform (Cloudflare/Vercel) and should be configured, not coded.
