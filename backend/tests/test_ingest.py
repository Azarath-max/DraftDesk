import io
import ipaddress
import socket

import httpx
import pytest
from docx import Document
from openpyxl import Workbook

from app.ingest import (
    MAX_LINK_BYTES,
    MAX_TEXT_CHARS,
    MAX_UPLOAD_BYTES,
    IngestError,
    extract_file,
    fetch_link_text,
    validate_public_url,
)

PUBLIC_IP = "93.184.216.34"


def fake_dns(host, *args, **kwargs):
    if host.endswith(".invalid"):
        raise socket.gaierror("host not found")
    try:
        address = str(ipaddress.ip_address(host))
    except ValueError:
        address = "127.0.0.1" if host == "localhost" else PUBLIC_IP
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 0))]


def make_docx(text: str) -> bytes:
    document = Document()
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def make_xlsx(rows: list[list[object]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Policies"
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def make_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>"
        ),
        b"<< /Length "
        + str(len(stream)).encode()
        + b" >>\nstream\n"
        + stream
        + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_offset = len(output)
    output += f"xref\n0 {len(objects) + 1}\n".encode()
    output += b"0000000000 65535 f \n"
    for offset in offsets:
        output += f"{offset:010d} 00000 n \n".encode()
    output += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode()
    return bytes(output)


def test_extract_pdf_text():
    document = extract_file("Refund Policy.pdf", make_pdf("Refunds within 30 days."))
    assert document.source_type == "pdf"
    assert document.source_filename == "Refund Policy.pdf"
    assert document.title == "Refund Policy"
    assert "Refunds within 30 days." in document.content


def test_extract_docx_text_and_table():
    document = Document()
    document.add_paragraph("Refund policy")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Window"
    table.cell(0, 1).text = "30 days"
    buffer = io.BytesIO()
    document.save(buffer)

    extracted = extract_file("policy.docx", buffer.getvalue(), title="Custom title")
    assert extracted.source_type == "docx"
    assert extracted.title == "Custom title"
    assert "Refund policy" in extracted.content
    assert "Window | 30 days" in extracted.content


def test_extract_xlsx_text():
    extracted = extract_file(
        "matrix.xlsx",
        make_xlsx([["Refund policy", "30 days"], [None, "No cash refunds"]]),
    )
    assert extracted.source_type == "xlsx"
    assert extracted.title == "matrix"
    assert "Policies" in extracted.content
    assert "Refund policy | 30 days" in extracted.content
    assert "No cash refunds" in extracted.content


def test_extract_strips_directories_and_caps_title():
    extracted = extract_file(
        "C:\\uploads\\policy.docx",
        make_docx("Body"),
        title="x" * 500,
    )
    assert extracted.source_filename == "policy.docx"
    assert len(extracted.title) == 200


def test_extract_rejects_bad_inputs():
    with pytest.raises(IngestError, match="Only .pdf"):
        extract_file("policy.doc", b"content")
    with pytest.raises(IngestError, match="empty"):
        extract_file("policy.docx", b"")
    with pytest.raises(IngestError, match="too large"):
        extract_file("policy.docx", b"x" * (MAX_UPLOAD_BYTES + 1))
    with pytest.raises(IngestError, match="Could not read"):
        extract_file("policy.docx", b"not a zip file")
    with pytest.raises(IngestError, match="Could not read"):
        extract_file("policy.pdf", b"not a pdf")
    with pytest.raises(IngestError, match="No readable text"):
        extract_file("policy.pdf", make_pdf(""))


def test_extract_rejects_too_much_text():
    with pytest.raises(IngestError, match="too long"):
        extract_file("policy.docx", make_docx("x" * (MAX_TEXT_CHARS + 1)))


def test_validate_public_url_accepts_public_http(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)
    assert (
        validate_public_url("https://example.com/policy")
        == "https://example.com/policy"
    )
    assert validate_public_url("http://example.com") == "http://example.com"


def test_validate_public_url_rejects_unsafe_inputs(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    with pytest.raises(IngestError, match="http://"):
        validate_public_url("file:///etc/passwd")
    with pytest.raises(IngestError, match="credentials"):
        validate_public_url("https://user:pass@example.com/")
    with pytest.raises(IngestError, match="missing a hostname"):
        validate_public_url("https:///path")
    with pytest.raises(IngestError, match="invalid port"):
        validate_public_url("https://example.com:abc/")
    with pytest.raises(IngestError, match="standard web ports"):
        validate_public_url("https://example.com:8080/")
    with pytest.raises(IngestError, match="too long"):
        validate_public_url("https://example.com/" + "x" * 3000)
    with pytest.raises(IngestError, match="private or local"):
        validate_public_url("http://127.0.0.1/")
    with pytest.raises(IngestError, match="private or local"):
        validate_public_url("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(IngestError, match="private or local"):
        validate_public_url("http://[::1]/")
    with pytest.raises(IngestError, match="Could not resolve"):
        validate_public_url("https://does-not-exist.invalid/")


def html_response(request, body: str, status_code: int = 200, headers=None):
    return httpx.Response(
        status_code,
        headers=headers or {"content-type": "text/html; charset=utf-8"},
        text=body,
        request=request,
    )


def test_fetch_link_extracts_readable_html(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        return html_response(
            request,
            "<html><head><title>Refund policy</title><style>.x{}</style>"
            "</head><body><script>alert(1)</script><h1>Refunds</h1>"
            "<p>Within 30 days.</p></body></html>",
        )

    extracted = fetch_link_text(
        "https://example.com/policy", transport=httpx.MockTransport(handler)
    )
    assert extracted.source_type == "link"
    assert extracted.source_url == "https://example.com/policy"
    assert extracted.title == "Refund policy"
    assert "Refunds" in extracted.content
    assert "Within 30 days." in extracted.content
    assert "alert" not in extracted.content


def test_fetch_link_follows_public_redirect(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        if request.url.path == "/start":
            return httpx.Response(
                302,
                headers={"location": "/final"},
                request=request,
            )
        return html_response(
            request,
            "<html><head><title>Final</title></head><body>Policy text.</body></html>",
        )

    extracted = fetch_link_text(
        "https://example.com/start", transport=httpx.MockTransport(handler)
    )
    assert extracted.source_url == "https://example.com/final"
    assert extracted.title == "Final"
    assert "Policy text." in extracted.content


def test_fetch_link_rejects_private_redirect(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        return httpx.Response(
            302, headers={"location": "http://127.0.0.1/secret"}, request=request
        )

    with pytest.raises(IngestError, match="private or local"):
        fetch_link_text(
            "https://example.com/start", transport=httpx.MockTransport(handler)
        )


def test_fetch_link_rejects_too_many_redirects(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        return httpx.Response(302, headers={"location": "/again"}, request=request)

    with pytest.raises(IngestError, match="too many times"):
        fetch_link_text(
            "https://example.com/start", transport=httpx.MockTransport(handler)
        )


def test_fetch_link_rejects_redirect_without_location(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        return httpx.Response(302, request=request)

    with pytest.raises(IngestError, match="without a destination"):
        fetch_link_text(
            "https://example.com/start", transport=httpx.MockTransport(handler)
        )


def test_fetch_link_rejects_http_errors(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        return html_response(request, "gone", status_code=404)

    with pytest.raises(IngestError, match="HTTP 404"):
        fetch_link_text(
            "https://example.com/start", transport=httpx.MockTransport(handler)
        )


def test_fetch_link_rejects_non_text_content(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "application/pdf"},
            content=b"%PDF",
            request=request,
        )

    with pytest.raises(IngestError, match="HTML and plain-text"):
        fetch_link_text(
            "https://example.com/start", transport=httpx.MockTransport(handler)
        )


def test_fetch_link_enforces_size_limit(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "text/plain"},
            content=b"a" * (MAX_LINK_BYTES + 1),
            request=request,
        )

    with pytest.raises(IngestError, match="too large"):
        fetch_link_text(
            "https://example.com/start", transport=httpx.MockTransport(handler)
        )


def test_fetch_link_supports_plain_text_and_title_fallback(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "text/plain; charset=utf-8"},
            content=b"Refunds within 30 days.",
            request=request,
        )

    extracted = fetch_link_text(
        "https://docs.example.com/policy.txt",
        transport=httpx.MockTransport(handler),
    )
    assert extracted.title == "docs.example.com"
    assert extracted.content == "Refunds within 30 days."


def test_fetch_link_rejects_empty_pages(monkeypatch):
    monkeypatch.setattr("app.ingest.socket.getaddrinfo", fake_dns)

    def handler(request):
        return html_response(request, "<html><body> </body></html>")

    with pytest.raises(IngestError, match="No readable text"):
        fetch_link_text(
            "https://example.com/start", transport=httpx.MockTransport(handler)
        )
