"""Extract plain text from uploaded files and public links.

Everything here is deliberately conservative: uploads are size-capped before
parsing, extracted text is capped before embedding, and link fetching rejects
private/local addresses so the API cannot be used as an SSRF proxy.
"""

from __future__ import annotations

import io
import ipaddress
import socket
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup
from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

from .models import KnowledgeSource

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_LINK_BYTES = 2 * 1024 * 1024
MAX_TEXT_CHARS = 50_000
MAX_REDIRECTS = 3
FETCH_TIMEOUT_SECONDS = 10.0
MAX_URL_LENGTH = 2048
USER_AGENT = "DraftDesk/0.1 (knowledge import)"

SUPPORTED_EXTENSIONS = {
    ".pdf": KnowledgeSource.PDF,
    ".docx": KnowledgeSource.DOCX,
    ".xlsx": KnowledgeSource.XLSX,
}
ALLOWED_LINK_TYPES = {"text/html", "application/xhtml+xml", "text/plain"}


class IngestError(ValueError):
    """Extraction failed with a message that is safe to show to the user."""


@dataclass(frozen=True)
class ExtractedDocument:
    """Normalised import result, ready to become a KnowledgeDocument."""

    title: str
    content: str
    source_type: KnowledgeSource
    source_url: str | None = None
    source_filename: str | None = None


def extract_file(
    filename: str, data: bytes, title: str | None = None
) -> ExtractedDocument:
    """Turn an uploaded PDF/DOCX/XLSX into text, or raise IngestError."""
    safe_name = Path((filename or "").replace("\\", "/")).name[:255]
    suffix = Path(safe_name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise IngestError("Only .pdf, .docx, and .xlsx files are supported")
    if not data:
        raise IngestError("The uploaded file is empty")
    if len(data) > MAX_UPLOAD_BYTES:
        raise IngestError(
            f"The file is too large (limit {MAX_UPLOAD_BYTES // (1024 * 1024)} MB)"
        )

    try:
        if suffix == ".pdf":
            raw_text = _pdf_text(data)
        elif suffix == ".docx":
            raw_text = _docx_text(data)
        else:
            raw_text = _xlsx_text(data)
    except IngestError:
        raise
    except Exception as exc:  # pypdf/docx/openpyxl raise many different errors.
        raise IngestError(f"Could not read that {suffix[1:].upper()} file") from exc

    content = _finalise(raw_text)
    fallback_title = Path(safe_name).stem.strip() or "Imported document"
    return ExtractedDocument(
        title=_clean_title(title, fallback_title),
        content=content,
        source_type=SUPPORTED_EXTENSIONS[suffix],
        source_filename=safe_name or None,
    )


def validate_public_url(url: str) -> str:
    """Reject non-HTTP schemes, credentials, odd ports, and private addresses."""
    candidate = (url or "").strip()
    if len(candidate) > MAX_URL_LENGTH:
        raise IngestError("That link is too long")
    parsed = urlsplit(candidate)
    if parsed.scheme not in {"http", "https"}:
        raise IngestError("Only http:// and https:// links are supported")
    if parsed.username or parsed.password:
        raise IngestError("Links with embedded credentials are not supported")
    if not parsed.hostname:
        raise IngestError("That link is missing a hostname")
    try:
        port = parsed.port
    except ValueError as exc:
        raise IngestError("That link has an invalid port") from exc
    if port not in {None, 80, 443}:
        raise IngestError("Only standard web ports (80 and 443) are supported")

    # Note: DNS is resolved again by the HTTP client. This closes the obvious
    # SSRF cases (localhost, metadata IPs, RFC1918 ranges) but not full DNS
    # rebinding. The small allowlist and size caps keep the blast radius low.
    _require_public_address(parsed.hostname)
    return candidate


def fetch_link_text(
    url: str,
    title: str | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
) -> ExtractedDocument:
    """Fetch a public HTML/text page, validating every redirect hop."""
    current = validate_public_url(url)
    raw = b""
    media_type = "text/html"
    charset = "utf-8"

    with httpx.Client(
        timeout=httpx.Timeout(FETCH_TIMEOUT_SECONDS),
        follow_redirects=False,
        transport=transport,
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            try:
                with client.stream(
                    "GET",
                    current,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "text/html,application/xhtml+xml,text/plain",
                    },
                ) as response:
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            raise IngestError("The link redirected without a destination")
                        current = validate_public_url(str(response.url.join(location)))
                        continue
                    if response.status_code >= 400:
                        raise IngestError(
                            f"The link returned HTTP {response.status_code}"
                        )

                    content_type = response.headers.get("content-type", "")
                    media_type = content_type.split(";", 1)[0].strip().lower()
                    if media_type and media_type not in ALLOWED_LINK_TYPES:
                        raise IngestError("Only HTML and plain-text links are supported")
                    charset = _charset(content_type)
                    raw = _read_capped(response)
                    break
            except httpx.HTTPError as exc:
                raise IngestError("Could not fetch that link") from exc
        else:
            raise IngestError("The link redirected too many times")

    if media_type in {"text/html", "application/xhtml+xml"}:
        soup = BeautifulSoup(_decode(raw, charset), "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "template"]):
            tag.decompose()
        page_title = soup.title.get_text(" ", strip=True) if soup.title else ""
        text = soup.get_text("\n", strip=True)
    else:
        page_title = ""
        text = _decode(raw, charset)

    content = _finalise(text)
    fallback_title = urlsplit(current).hostname or "Imported link"
    return ExtractedDocument(
        title=_clean_title(title or page_title, fallback_title),
        content=content,
        source_type=KnowledgeSource.LINK,
        source_url=current,
    )


def _pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and reader.decrypt("") == 0:
        raise IngestError("That PDF is password-protected")
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _docx_text(data: bytes) -> str:
    document = Document(io.BytesIO(data))
    parts = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _xlsx_text(data: bytes) -> str:
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        lines: list[str] = []
        size = 0
        for sheet in workbook.worksheets:
            lines.append(sheet.title)
            for row in sheet.iter_rows(values_only=True):
                cells = []
                for value in row:
                    if value is None:
                        continue
                    text = str(value).strip()
                    if text:
                        cells.append(text)
                if not cells:
                    continue
                line = " | ".join(cells)
                size += len(line) + 1
                if size > MAX_TEXT_CHARS:
                    raise IngestError(
                        f"Extracted text is too long (limit {MAX_TEXT_CHARS:,} characters)"
                    )
                lines.append(line)
        return "\n".join(lines)
    finally:
        workbook.close()


def _require_public_address(hostname: str) -> None:
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise IngestError("Could not resolve that link") from exc
    if not infos:
        raise IngestError("Could not resolve that link")
    for info in infos:
        try:
            address = ipaddress.ip_address(info[4][0])
        except ValueError as exc:
            raise IngestError("That link has an invalid address") from exc
        if not address.is_global:
            raise IngestError("That link points to a private or local address")


def _read_capped(response: httpx.Response) -> bytes:
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > MAX_LINK_BYTES:
            raise IngestError(
                f"The linked page is too large (limit {MAX_LINK_BYTES // (1024 * 1024)} MB)"
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _charset(content_type: str) -> str:
    for part in content_type.split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value:
            return value.strip().strip('"').strip("'")
    return "utf-8"


def _decode(raw: bytes, charset: str) -> str:
    try:
        return raw.decode(charset or "utf-8", errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def _finalise(raw_text: str) -> str:
    lines = []
    for line in raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        cleaned = line.strip()
        if cleaned:
            lines.append(cleaned)
    text = "\n".join(lines).strip()
    if not text:
        raise IngestError("No readable text was found in that source")
    if len(text) > MAX_TEXT_CHARS:
        raise IngestError(
            f"Extracted text is too long (limit {MAX_TEXT_CHARS:,} characters)"
        )
    return text


def _clean_title(title: str | None, fallback: str) -> str:
    cleaned = (title or "").strip() or fallback.strip() or "Untitled document"
    return cleaned[:200]
