# Security policy

DraftDesk is a learning/demo project, but security issues are still taken seriously.

## Reporting a vulnerability

Please **do not** open a public issue for a suspected vulnerability.

- Email the maintainer with a short reproduction (steps, request, expected vs actual).
- Include the commit SHA and whether the issue affects local dev, the Render API, or the
  Vercel frontend.
- Do not include real user data, API keys, or passwords in the report.

You should receive an acknowledgement within a few days. There is no bug bounty.

## Supported versions

Only the latest commit on `master` is supported. There are no maintained release branches.

## Scope and known limits

The current controls and their tradeoffs are documented in
[`docs/security/README.md`](docs/security/README.md). Known limits include:

- JWTs are stored in browser `localStorage`, so an XSS bug could steal a session.
- There is no MFA, SSO/OIDC, refresh-token rotation, or server-side token revocation.
- Rate limiting is in-process and resets on restart; it is not shared between replicas.
- Uploaded files are size-capped and parsed with conservative libraries but are **not**
  malware-scanned.
- Admin access is granted manually with SQL; there is no admin-management UI.

These are documented upgrade paths, not secret gaps.
