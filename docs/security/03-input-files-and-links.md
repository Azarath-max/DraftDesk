# 03 — Input, files, and links

> **Status:** Implemented (basic). Malware scanning and DLP are **Planned**.
> **Code:** `backend/app/schemas.py`, `ingest.py`, `knowledge.py`, `tickets.py`, `ai.py`
> **Tests:** `backend/tests/test_ingest.py`, `test_knowledge.py`, `test_tickets.py`

## The 60-second version

Untrusted input reaches DraftDesk as JSON, uploaded files, and URLs. The defenses are:

1. **Validate shape and size** before doing work.
2. **Never build SQL or shell strings** from input; use the ORM.
3. **Render text as text**, not as HTML.
4. **Cap and parse uploads** with safe libraries.
5. **Treat link import as SSRF**: only public HTTP(S), no credentials, standard ports, redirects
   re-checked, response size capped.

The main residual risks are parser vulnerabilities and the lack of malware scanning.

## Words you need

| Term | Plain English |
| --- | --- |
| Validation | Rejecting input that does not match the expected shape. |
| Injection | Making input execute as code (SQL, shell, HTML/JS). |
| Parameterized query | SQL where data is passed separately from the query text. |
| ORM | Object–Relational Mapper; SQLAlchemy builds parameterized SQL. |
| XSS | Injecting script into a page another user views. |
| SSRF | Making the server fetch an internal URL on your behalf. |
| Zip bomb | A small compressed file that expands enormously. |
| MIME type | The declared file/media type (`text/html`, `application/pdf`). |
| Allowlist | Only named values are accepted (opposite of a denylist). |

## How DraftDesk handles input

### JSON and form fields

Pydantic schemas in `backend/app/schemas.py` define every request body:

- emails use `EmailStr`;
- subjects/body/drafts have min and max lengths;
- passwords are capped at 72 bytes;
- ticket status must be one of the `TicketStatus` enum values;
- knowledge link URLs use `HttpUrl`;
- unknown fields are ignored by default, and extra-large payloads fail validation.

FastAPI returns `422` with field-level errors before the handler runs. This is a cheap first
filter, not a substitute for business rules.

### SQL injection

There is no string-built SQL in request handlers. Queries use SQLAlchemy expressions such as
`select(models.Ticket).where(models.Ticket.owner_id == current_user.id)`. Values are bound as
parameters, so quotes in a search term cannot change the query structure.

Migrations contain literal SQL, but they run offline and do not take user input.

### XSS

- React escapes text by default. Knowledge content is rendered as text inside a
  `whitespace-pre-wrap` paragraph, not as HTML.
- The frontend source contains no `dangerouslySetInnerHTML`, `innerHTML`, `eval`, or
  `new Function`.
- Link-imported pages are converted to plain text with BeautifulSoup; scripts/styles are removed
  before text extraction.
- Source links use `target="_blank"` with `rel="noreferrer"`.

The remaining XSS risk is the JWT in `localStorage`: if an XSS bug ever appears, the token is
readable. That is why the session upgrade in chapter 01 matters.

### Uploaded files (`backend/app/ingest.py`)

`extract_file` runs these checks in order:

1. **Filename normalization:** replace backslashes, take `Path(...).name`, cap at 255 chars. This
   prevents directory traversal in the stored display name.
2. **Extension allowlist:** `.pdf`, `.docx`, `.xlsx` only.
3. **Empty check.**
4. **Size cap:** 10 MB (`MAX_UPLOAD_BYTES`), checked before parsing.
5. **Parser selection:** `pypdf`, `python-docx`, `openpyxl` (read-only, data-only for xlsx).
6. **Encrypted PDFs** are rejected unless the empty password works.
7. **Broad parser errors** become a generic `Could not read that <TYPE> file`, so library
   internals are not shown to the user.
8. **Text cap:** extracted text is line-trimmed and capped at 50,000 characters
   (`MAX_TEXT_CHARS`).
9. **Title cap:** 200 characters.

The upload endpoint reads the file then calls `extract_file`. Rejections become `400` and emit a
`knowledge.import_rejected` security event.

### Link import and SSRF

`validate_public_url` rejects:

- URLs longer than 2048 characters;
- schemes other than `http`/`https`;
- embedded usernames/passwords (`https://user:pass@host`);
- missing hostnames;
- ports other than `80`, `443`, or the scheme default;
- hostnames that resolve to any non-global IP (`is_global` is false for loopback, RFC1918,
  link-local, metadata ranges, etc.).

`fetch_link_text` then:

- follows at most 3 redirects, validating **each** new URL;
- uses a 10-second timeout;
- allows only HTML/XHTML/plain text content types;
- streams the body and stops at 2 MB (`MAX_LINK_BYTES`);
- strips scripts/styles/noscript/svg/template before extracting text;
- caps extracted text at 50,000 characters.

The code comment is honest about the limit: DNS is resolved again by the HTTP client, so a
determined attacker could attempt DNS rebinding between the check and the fetch. The fixed
allowlist, size cap, and timeout keep the blast radius small, but a production system should
also restrict egress at the network layer.

## Where the code is

| File / function | Responsibility |
| --- | --- |
| `schemas.py` | Request validation and length caps |
| `ingest.extract_file` | Filename/size/extension checks and text extraction |
| `ingest.validate_public_url` | Scheme/credentials/port/private-IP checks |
| `ingest.fetch_link_text` | Redirect-safe fetch, content-type check, size cap |
| `knowledge.import_file` / `import_link` | HTTP errors + security logging |
| `tickets.triage_ticket` | Validates AI JSON and citation ids |
| `routing.valid_citation_ids` | Rejects invented knowledge citations |

## How this came to be

- Ticket and knowledge creation first relied on Pydantic plus the ORM, which already removed the
  common injection classes.
- The knowledge import feature (commit `899bf65`) added file/link input. The guiding rule was
  “cap before parse”: reject oversize input before handing it to a parser.
- SSRF guards were added because a link import is a server-side fetch. Without them, a user could
  ask the API to read internal services.
- The security pass added logging for rejected imports so abuse is visible without logging the
  file body or URL.

## Known gaps

| Gap | Consequence | Upgrade path |
| --- | --- | --- |
| No malware scan | A malicious document may be parsed and stored | ClamAV sidecar or managed scanning before parsing |
| No explicit zip-bomb budget | DOCX/XLSX are zip containers; parser memory could spike | Decompressed-size limit / sandboxed parser |
| File is fully read into memory | Very large uploads can consume memory before the 10 MB check | Streaming cap at the reverse proxy / ASGI layer |
| DNS rebinding possible | SSRF check can be bypassed in a narrow race | Pin resolved IP for the actual connection; egress allowlist |
| No per-user import rate limit | Auth user can burn AI quota | Add a per-user import limiter (same `RateLimiter` class) |
| No DLP | Sensitive text can be imported | Detect card/secret patterns; `off/warn/block` modes |

## Hands-on checks

Reject an unsupported file:

```powershell
curl.exe -i -X POST http://localhost:8000/api/v1/knowledge/import/file `
  -H "Authorization: Bearer <token>" `
  -F "file=@C:\path\to\notes.txt"
```

Reject a private link:

```powershell
curl.exe -i -X POST http://localhost:8000/api/v1/knowledge/import/link `
  -H "Authorization: Bearer <token>" `
  -H "Content-Type: application/json" `
  -d '{\"url\":\"http://127.0.0.1:5432\"}'
```

Expect `400` and a message about a private or local address.

```powershell
cd D:\DraftDesk\backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_ingest.py tests/test_knowledge.py
```

## Senior-review questions

- “What file types and sizes are accepted, and where is the check relative to parsing?”
- “Can the server be told to fetch localhost, cloud metadata, or an internal host?”
- “What happens with a malformed PDF/DOCX/XLSX, or a zip bomb?”
- “Is any user text ever rendered as HTML?”
- “Are rejected inputs logged without logging the sensitive content?”

## Next step

Add a per-user import limiter and a decompressed-size budget first; they are cheap. Malware
scanning and DLP are larger operational commitments and should wait until there is a real need.
