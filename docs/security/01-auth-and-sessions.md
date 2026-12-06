# 01 — Authentication and sessions

> **Status:** Implemented (basic). Refresh tokens, revocation, MFA, and SSO are **Planned**.
> **Code:** `backend/app/security.py`, `auth.py`, `deps.py`, `schemas.py`, `config.py`,
> `frontend/src/api.js`, `pages/Login.jsx`, `pages/Register.jsx`
> **Tests:** `backend/tests/test_auth.py`, `test_security.py`, `test_hardening.py`

## The 60-second version

Authentication proves who you are. DraftDesk does it with an email, a bcrypt password hash, and
a signed JWT. The JWT is sent on every request as `Authorization: Bearer <token>`. Passwords are
never stored or returned. Tokens expire after 60 minutes. Login and registration are rate
limited. An optional `ALLOWED_EMAIL_DOMAINS` allowlist can lock the workspace to a company's
email domains — useful when a buyer wants a private instance.

The biggest current tradeoff: the browser keeps the JWT in `localStorage`, so any XSS bug could
steal it. A cookie-based refresh-token design is the documented upgrade path.

## Words you need

| Term | Plain English |
| --- | --- |
| Hashing | One-way scramble. You can check a guess, not recover the password. |
| Salt | Random data added before hashing so two equal passwords differ. |
| bcrypt | Slow, salted password hash designed for this job. |
| JWT | A signed JSON token. Signed is tamper-evident; it is **not** encrypted. |
| Claim | A field inside a JWT, e.g. `sub` (subject/user id), `exp` (expiry). |
| Bearer token | A token where possession equals access. |
| Access token | Short-lived credential used to call the API. |
| Refresh token | Longer-lived credential used to get a new access token. |
| Revocation | Invalidating a token before it expires. |
| MFA | Multi-factor authentication (password + a second proof). |
| OIDC | OpenID Connect, the standard “Sign in with Google/Microsoft” layer. |

## How DraftDesk authentication works

### Registration

1. `frontend/src/pages/Register.jsx` posts email + password to `/api/v1/auth/register`.
2. `schemas.UserCreate` validates the email format and password length (8–72 characters, and
   ≤72 **bytes**, because bcrypt only reads the first 72 bytes).
3. `auth.register` enforces the per-IP registration limit, lowercases the email, checks for an
   existing account, and calls `security.hash_password`.
4. `hash_password` uses `bcrypt.hashpw(password.encode(), bcrypt.gensalt())`. The salt is stored
   inside the resulting hash string, so no separate salt column is needed.
5. The user row is inserted. `schemas.UserRead` returns `id`, `email`, and `is_admin` — never
   `hashed_password`.

### Login

1. `pages/Login.jsx` posts email + password to `/api/v1/auth/login`.
2. `auth.login` enforces two limits: per client IP (20/minute) and per email (5/minute). The
   per-email limit is what stops a distributed botnet from guessing one account.
3. The user is looked up by lowercased email. `security.verify_password` calls
   `bcrypt.checkpw`, which compares in constant time (the comparison does not leak how many
   bytes matched).
4. On failure the API returns the same generic message for “no such user” and “wrong password”,
   so the endpoint does not reveal which emails exist. A `auth.login_failed` security event is
   logged **without** the password.
5. On success `security.create_access_token(user.id)` signs a JWT and returns it.

### Optional company-email allowlist

Set `ALLOWED_EMAIL_DOMAINS` to a comma-separated list (e.g. `acme.com,acme.co.uk`) to restrict the
workspace to a buyer's own domain. A JSON array also works. Leaving it empty keeps the demo open
to any email address.

1. `config.Settings.allowed_email_domain_set` normalizes the value to lower-case domains.
2. Both `auth.register` and `auth.login` call `_email_domain_allowed` after the rate limits run.
   A blocked attempt returns `403` with a message naming the allowed domain and is logged as
   `auth.register_domain_blocked` or `auth.login_domain_blocked`.
3. `GET /api/v1/auth/config` is public and returns only `email_domain_restriction` and
   `allowed_domains`, so `Login.jsx` and `Register.jsx` can show the domain hint before submit.
4. This is **domain gating, not SSO**. It does not prove the person owns the address; that still
   requires email verification, which is a documented gap.

### Every protected request

1. `frontend/src/api.js` reads `draftdesk_token` from `localStorage` and adds
   `Authorization: Bearer <token>`.
2. `deps.get_current_user` extracts the credentials with FastAPI's `HTTPBearer`.
3. `security.decode_access_token` calls `jwt.decode` with the server's `SECRET_KEY` and
   algorithm. This verifies the signature and expiry.
4. `deps.get_current_user` also checks `typ == "access"` and that `sub` parses as an integer,
   then loads the user from the database. A valid token for a deleted user is rejected.
5. If anything fails, the response is `401` with `WWW-Authenticate: Bearer`.

### The JWT payload

```json
{
  "sub": "42",
  "iat": "2026-01-01T12:00:00Z",
  "exp": "2026-01-01T13:00:00Z",
  "typ": "access"
}
```

- `sub` is the user id as a string.
- `iat` / `exp` are issued-at and expiry. PyJWT rejects expired tokens by default.
- `typ` prevents a token minted for another purpose from being accepted later.

The token contains no password, email, or role. Role is re-read from the database on every
request, so demoting an admin takes effect immediately.

## Where the code is

| File | Responsibility |
| --- | --- |
| `backend/app/security.py` | `hash_password`, `verify_password`, `create_access_token`, `decode_access_token` |
| `backend/app/auth.py` | `/register`, `/login`, `/me`, `/config`; rate limits; domain allowlist; failure logging |
| `backend/app/deps.py` | `get_current_user`, `get_current_admin` |
| `backend/app/schemas.py` | Email/password validation, `UserRead` (no hash), public `AuthConfig` |
| `backend/app/config.py` | `SECRET_KEY` strength check, token lifetime, algorithm, `ALLOWED_EMAIL_DOMAINS` |
| `frontend/src/api.js` | Token storage and `Authorization` header |
| `frontend/src/App.jsx` | Redirects to `/login` when no token exists |

## How this came to be

- The first version needed a login before any ticket feature, so it used the smallest standard
  stack: bcrypt + PyJWT + a Bearer header.
- `schemas.UserCreate` originally accepted any password. A test for bcrypt's 72-byte limit added
  the explicit byte check.
- `config.Settings` refuses `change-me` and keys shorter than 32 characters, because a weak
  signing key lets anyone forge a token.
- `is_admin` arrived later (migration `0010`) as a single boolean. It is deliberately not a full
  role system yet.
- The security hardening pass added login/register rate limits and failure logging without
  changing the session model.
- `ALLOWED_EMAIL_DOMAINS` was added when a buyer asked to lock a deployment to their company
  email. It is deliberately a simple deny/allow check, not an identity provider.

## Known gaps (documented, not hidden)

| Gap | Consequence | Upgrade path |
| --- | --- | --- |
| JWT in `localStorage` | XSS can steal a session | Short-lived access token in memory + refresh token in `HttpOnly`, `Secure`, `SameSite` cookie |
| No refresh/rotation | User must log in again after 60 min | Add refresh endpoint + rotation + reuse detection |
| No revocation | Logout only deletes the local token; a stolen token works until expiry | Token version/denylist or server-side sessions |
| No MFA | A stolen password is enough | TOTP with recovery codes, enforced for admins first |
| No SSO/OIDC | Manual accounts only | Generic OIDC with state/nonce/PKCE |
| No email verification | The domain allowlist is a filter, not proof the person owns the address | Send a signed verification link on registration |
| No password reset | Users cannot recover accounts | Single-use, short-lived reset tokens |
| No account lockout | Rate limits slow but do not stop a slow botnet | Risk-based lockout or CAPTCHA at the edge |

## Hands-on checks

Register and log in:

```powershell
curl.exe -i -X POST http://localhost:8000/api/v1/auth/register `
  -H "Content-Type: application/json" `
  -d '{\"email\":\"study@example.com\",\"password\":\"password123\"}'

curl.exe -i -X POST http://localhost:8000/api/v1/auth/login `
  -H "Content-Type: application/json" `
  -d '{\"email\":\"study@example.com\",\"password\":\"password123\"}'
```

Try a tampered token (replace one character) and an expired token. Both should return `401`.

Run the focused tests:

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_auth.py tests/test_security.py tests/test_hardening.py
```

## Senior-review questions

- “Where is the token stored, and what happens if an XSS bug exists?”
- “How is a session revoked when a password changes or an account is disabled?”
- “Does a failed login reveal whether the email exists?”
- “What stops a distributed password-guessing campaign?”
- “Are admin accounts held to a higher authentication bar?”

## Next step

The highest-value upgrade is the cookie refresh-token model, followed by MFA for admins. Do
not build MFA before revocation exists: a second factor helps at login, but a stolen access
token still works until it expires.
