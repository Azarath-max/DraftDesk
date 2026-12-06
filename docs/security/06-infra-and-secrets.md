# 06 — Infrastructure and secrets

> **Status:** Implemented (basic). Non-root containers, KMS, and IaC are **Planned**.
> **Code:** `backend/app/config.py`, `backend/.env.example`, `backend/Dockerfile`,
> `docker-compose.yml`, `docs/RENDER_DEPLOY.md`, `frontend/vercel.json`
> **Tests:** `backend/tests/test_security.py` (weak key refusal)

## The 60-second version

Most real breaches do not start with a clever exploit; they start with a leaked key, a debug
endpoint, or an over-privileged service. DraftDesk keeps configuration in environment variables,
refuses weak signing keys at startup, and never commits `.env`. The platform (Render/Vercel)
handles TLS and disk encryption.

The biggest infrastructure gaps are that the Docker container runs as root and that Python
dependencies are version-ranged rather than hash-pinned. Both are documented.

## Words you need

| Term | Plain English |
| --- | --- |
| Environment variable | A key/value passed to the process at runtime. |
| Secret | A value that grants access (key, password, token). |
| Config | Non-secret settings (model name, expiry minutes). |
| Rotation | Replacing a secret on a schedule or after a leak. |
| Least privilege | Give a service only the permissions it needs. |
| Non-root container | The process inside Docker is not UID 0. |
| Health check | A cheap endpoint the platform polls to decide if the app is alive. |
| IaC | Infrastructure as Code (Terraform, etc.). |
| RPO / RTO | Recovery Point/Time Objective. How much data and time you can lose. |

## How DraftDesk is configured

`backend/app/config.py` defines a Pydantic `Settings` class:

| Setting | Purpose | Safety behavior |
| --- | --- | --- |
| `SECRET_KEY` | JWT signing | Rejects `change-me` and anything under 32 chars |
| `DATABASE_URL` | Postgres connection | From env; not committed |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime | Default 60 |
| `ALGORITHM` | JWT algorithm | Default `HS256` |
| `INBOUND_WEBHOOK_SECRET` | Inbound shared secret | Empty disables the endpoint |
| `ENABLE_HSTS` | HSTS header | Off by default; enable only behind HTTPS |
| `CORS_ORIGINS` | Allowed browser origins | JSON array string |
| `GEMINI_*` | AI provider | Server-side only |

`get_settings()` is cached with `lru_cache`, so `.env` is parsed once. Tests set
`SECRET_KEY` before importing the app.

`backend/.env.example` is the template. Real `.env` files are not committed. Generate a key with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Local vs production

| Concern | Local | Production |
| --- | --- | --- |
| TLS | No (localhost HTTP) | Render/Vercel |
| HSTS | Off | `ENABLE_HSTS=true` after HTTPS is verified |
| Database | Docker Postgres with dev password | Render Postgres |
| Secrets | `.env` | Render/Vercel env vars |
| CORS | localhost ports | Exact Vercel origin |
| Admin | Manual SQL | Manual SQL |

The dev database password `draftdesk/draftdesk` is fine for a laptop and **not** fine for a
public service. Production credentials come from the platform.

## Docker

`backend/Dockerfile` currently:

```dockerfile
FROM python:3.14-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Good: slim base, no build cache, unbuffered logs.
Gap: it runs as root, and the base tag is not pinned by digest. A future improvement is:

```dockerfile
RUN useradd --create-home --uid 10001 appuser
COPY --chown=appuser:appuser . .
USER appuser
```

`docker-compose.yml` is for local development. It runs Postgres and the API, mounts no host
secrets, and applies migrations on start. The API service reads `backend/.env`.

## Health and deploy

- `/health` is a cheap JSON endpoint used by Docker/Render.
- Render runs `alembic upgrade head` before uvicorn (`docs/RENDER_DEPLOY.md`).
- Vercel rewrites all paths to `index.html` (`frontend/vercel.json`) for client-side routing.
- `frontend` reads `VITE_API_URL`; the browser calls the Render API directly, so CORS must
  include the Vercel domain.

## Secret rotation (summary)

Full steps are in [chapter 10](10-runbooks.md).

1. Generate a new value.
2. Update the platform env var.
3. Redeploy/restart.
4. Verify the app.
5. Revoke the old value at the provider.

Rotating `SECRET_KEY` logs every user out (old JWTs no longer verify). That is expected and is
the fastest way to invalidate stolen tokens. Rotating the inbound secret requires updating the
provider adapter in the same window.

## Where the code is

| File | Responsibility |
| --- | --- |
| `config.py` | Typed settings, secret validation, CORS parsing |
| `.env.example` | Documented variables with safe placeholders |
| `Dockerfile` | Runtime image |
| `docker-compose.yml` | Local Postgres + API |
| `RENDER_DEPLOY.md` | Production env and deploy steps |
| `vercel.json` | Frontend routing |

## How this came to be

- The project started locally with `.env` + Docker Compose, which kept secrets out of git from
  day one.
- The weak-key validator was added after a test showed a short key was accepted.
- Render deployment made environment variables the only production secret store.
- The security pass added `ENABLE_HSTS` and documented the platform responsibilities instead of
  inventing a KMS or IaC layer.

## Known gaps

| Gap | Consequence | Upgrade path |
| --- | --- | --- |
| Container runs as root | A process escape has more power | Add a non-root user |
| Base image tag not pinned | Upstream tag can move | Pin by digest |
| Ranged Python deps | Reproducibility is weaker | `pip-compile --generate-hashes` / lockfile |
| No KMS | App cannot rotate encryption keys | Cloud KMS + envelope encryption |
| No IaC | Drift and manual mistakes | Terraform/Pulumi for Render/Vercel |
| No restore drill | Backups may be unusable | Scheduled restore test with RPO/RTO |
| No WAF | Edge abuse reaches the app | Cloudflare/Vercel firewall |

## Hands-on checks

Confirm `.env` is ignored:

```powershell
cd D:\DraftDesk
git check-ignore -v backend/.env
git ls-files | Select-String "\.env$"
```

The second command should not list `backend/.env`.

Confirm weak keys fail:

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -c "from app.config import Settings; Settings(secret_key='short')"
```

Expect a validation error.

Inspect the container user (if built):

```powershell
docker run --rm draftdesk-api whoami
```

Today this prints `root`; after the planned change it should print `appuser`.

## Senior-review questions

- “Where do production secrets live, and who can read them?”
- “What happens to sessions when the signing key rotates?”
- “Does the service run with more OS/database privilege than it needs?”
- “Can we restore a backup, and how long would it take?”
- “Is infrastructure reproducible or hand-clicked?”

## Next step

Add a non-root container user and a restore drill first. Both are cheap and catch real failures.
KMS and IaC can wait until the deployment grows.
