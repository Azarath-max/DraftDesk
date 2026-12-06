# 07 — Supply chain

> **Status:** Implemented (basic). SBOM, CodeQL, and signed builds are **Planned**.
> **Code/config:** `backend/requirements.txt`, `frontend/package.json`,
> `frontend/package-lock.json`, `.github/workflows/ci.yml`, `.github/dependabot.yml`
> **Tests:** CI is the test; no runtime test.

## The 60-second version

You do not write most of the code that runs. A modern app pulls in hundreds of indirect
dependencies. Supply-chain security is about knowing what you ship, noticing known
vulnerabilities, and updating deliberately.

DraftDesk:

- installs Python packages from `requirements.txt` and audits them with `pip-audit` in CI;
- installs frontend packages with `npm ci` (lockfile-exact) and audits production deps with
  `npm audit --audit-level=high`;
- lets Dependabot open weekly update PRs for pip, npm, GitHub Actions, and Docker.

## Words you need

| Term | Plain English |
| --- | --- |
| Direct dependency | A package you list. |
| Transitive dependency | A package your dependencies need. |
| Lockfile | Exact resolved versions (and often hashes). |
| Semver range | `>=1.2,<2` means “any compatible version.” |
| Audit | Compare installed versions with a vulnerability database. |
| SBOM | Software Bill of Materials: a machine-readable inventory. |
| Dependabot | GitHub bot that opens update PRs. |
| SAST | Static analysis of your own code. |
| Typosquatting | A malicious package with a name close to a real one. |
| Postinstall script | Code a package runs during install. |

## How DraftDesk handles dependencies

### Python backend

`backend/requirements.txt` lists packages with minimum/maximum ranges, for example:

```text
fastapi>=0.115,<1
sqlalchemy>=2.0,<3
pypdf>=5
```

In CI, after `pip install -r requirements.txt`:

```yaml
- name: Audit dependencies
  run: |
    python -m pip install pip-audit
    python -m pip_audit -r requirements.txt
```

`pip-audit` resolves the installed versions, checks them against the Python Advisory Database /
OSV, and fails the job if it finds a known vulnerability.

Tradeoff: ranges make local installs easy but are not fully reproducible. The stricter future
state is a compiled lockfile with hashes (`pip-compile --generate-hashes` or `uv lock`).

### Frontend

- `package.json` lists React, React Router, Vite, Tailwind, and build tooling.
- `package-lock.json` is committed.
- CI uses `npm ci`, which installs exactly the lockfile versions and fails if the lockfile and
  manifest disagree.
- CI runs `npm audit --omit=dev --audit-level=high`. `--omit=dev` focuses on what ships;
  `--audit-level=high` fails only for high/critical issues, so the build is not blocked by every
  low-severity dev-tool advisory.

### Automated updates

`.github/dependabot.yml` requests weekly updates for:

- `pip` in `/backend`;
- `npm` in `/frontend`;
- `github-actions` at the repo root;
- `docker` for the backend image.

Dependabot PRs still go through CI. A green audit is the merge gate.

### CI least privilege

The workflow declares:

```yaml
permissions:
  contents: read
```

A compromised workflow step cannot push code or modify releases with the default token.

## Where the code is

| File | Responsibility |
| --- | --- |
| `backend/requirements.txt` | Python dependency ranges |
| `frontend/package-lock.json` | Exact frontend dependency tree |
| `.github/workflows/ci.yml` | `pip-audit`, `npm audit`, tests, build |
| `.github/dependabot.yml` | Weekly update PRs |

## How this came to be

- The Python list grew as features arrived: `pypdf`, `python-docx`, `openpyxl`,
  `beautifulsoup4`, and `python-multipart` were added for knowledge imports in commit `899bf65`.
  Each new parser is a new attack surface, which is why the audit was added.
- The frontend audit existed before the backend audit; the security pass closed that asymmetry.
- Dependabot was added at the same time so “we should update” becomes a PR, not a intention.

## Known gaps

| Gap | Consequence | Upgrade path |
| --- | --- | --- |
| Python ranges, no lockfile | Installs can drift | Add hashed lockfile |
| No SBOM | Cannot quickly answer “are we affected?” | Generate CycloneDX/SPDX in CI |
| No CodeQL/Semgrep | No static analysis of first-party code | Add a SAST workflow |
| No dependency review action | PRs can add risky deps silently | `dependency-review-action` on PRs |
| Docker tag not digest-pinned | Base image can change | Pin digest + Dependabot |
| No provenance/signing | Cannot verify artifact origin | Sigstore/cosign, SLSA later |

## Hands-on checks

Run the audits locally:

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pip install pip-audit
.\.venv\Scripts\python.exe -m pip_audit -r requirements.txt
```

```powershell
cd D:\DraftDesk\frontend
npm.cmd audit --omit=dev --audit-level=high
```

Inspect what would change:

```powershell
cd D:\DraftDesk
git diff -- .github/dependabot.yml .github/workflows/ci.yml
```

## Senior-review questions

- “What exactly ships to production, and can we list it?”
- “Do we fail the build on a known critical vulnerability?”
- “Who updates dependencies, and how quickly?”
- “Is the CI token least-privilege?”
- “Can a compromised package run install scripts in CI?”

## Next step

Generate an SBOM in CI and add `dependency-review-action` to pull requests. Both are cheap and
give immediate visibility. Full signed builds are a later step.
