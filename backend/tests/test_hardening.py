import logging

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app import rate_limit
from app.security_headers import SecurityHeadersMiddleware

LOGIN_URL = "/api/v1/auth/login"
REGISTER_URL = "/api/v1/auth/register"
KNOWLEDGE_URL = "/api/v1/knowledge"


def login_payload(email: str = "victim@example.com") -> dict[str, str]:
    return {"email": email, "password": "wrong-password"}


def test_security_headers_are_added_to_normal_and_error_responses(client):
    ok = client.get("/health")
    assert ok.headers["x-content-type-options"] == "nosniff"
    assert ok.headers["x-frame-options"] == "DENY"
    assert ok.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "geolocation=()" in ok.headers["permissions-policy"]
    assert ok.headers["content-security-policy"] == "frame-ancestors 'none'"
    assert "strict-transport-security" not in ok.headers

    unauthorized = client.get("/api/v1/auth/me")
    assert unauthorized.status_code == 401
    assert unauthorized.headers["x-content-type-options"] == "nosniff"
    assert unauthorized.headers["x-frame-options"] == "DENY"


def test_hsts_is_opt_in():
    async def endpoint(request):
        return PlainTextResponse("ok")

    app = Starlette(routes=[Route("/", endpoint)])
    app.add_middleware(SecurityHeadersMiddleware, hsts=True)

    with TestClient(app) as test_client:
        response = test_client.get("/")

    assert response.headers["strict-transport-security"].startswith("max-age=")


def test_login_is_rate_limited_per_email(client):
    for _ in range(5):
        assert client.post(LOGIN_URL, json=login_payload()).status_code == 401

    blocked = client.post(LOGIN_URL, json=login_payload())
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1


def test_register_is_rate_limited_per_ip(client, monkeypatch):
    monkeypatch.setattr(rate_limit.register_ip_limiter, "limit", 2)

    for index in range(2):
        response = client.post(
            REGISTER_URL,
            json={"email": f"new{index}@example.com", "password": "password123"},
        )
        assert response.status_code == 201

    blocked = client.post(
        REGISTER_URL,
        json={"email": "blocked@example.com", "password": "password123"},
    )
    assert blocked.status_code == 429


def test_inbound_is_rate_limited_before_secret_check(client, monkeypatch):
    monkeypatch.setattr(rate_limit.inbound_ip_limiter, "limit", 2)
    payload = {
        "owner_email": "owner@example.com",
        "external_id": "msg-001",
        "customer_email": "customer@example.com",
        "subject": "Where is my order?",
        "body": "My order has not arrived yet.",
    }

    assert client.post("/api/v1/inbound", json=payload).status_code == 503
    assert client.post("/api/v1/inbound", json=payload).status_code == 503
    assert client.post("/api/v1/inbound", json=payload).status_code == 429


def test_failed_login_is_logged_without_the_password(client, caplog):
    with caplog.at_level(logging.WARNING, logger="draftdesk.security"):
        client.post(
            LOGIN_URL,
            json={"email": "nobody@example.com", "password": "super-secret-1"},
        )

    messages = " ".join(record.getMessage() for record in caplog.records)
    assert "event=auth.login_failed" in messages
    assert "nobody@example.com" in messages
    assert "super-secret-1" not in messages


def test_rate_limit_hit_is_logged(client, caplog):
    for _ in range(5):
        client.post(LOGIN_URL, json=login_payload())

    with caplog.at_level(logging.WARNING, logger="draftdesk.security"):
        blocked = client.post(LOGIN_URL, json=login_payload())

    assert blocked.status_code == 429
    assert any(
        "event=rate_limit.exceeded" in record.getMessage()
        for record in caplog.records
    )


def test_rejected_file_import_is_logged(client, auth_headers, caplog):
    with caplog.at_level(logging.WARNING, logger="draftdesk.security"):
        response = client.post(
            f"{KNOWLEDGE_URL}/import/file",
            headers=auth_headers,
            files={"file": ("policy.doc", b"not a docx", "application/msword")},
        )

    assert response.status_code == 400
    assert any(
        "event=knowledge.import_rejected" in record.getMessage()
        for record in caplog.records
    )


def test_admin_moderation_is_logged(client, auth_headers, admin_headers, caplog):
    document = client.post(
        KNOWLEDGE_URL,
        headers=auth_headers,
        json={"title": "Refund policy", "content": "Refunds within 30 days."},
    ).json()

    with caplog.at_level(logging.INFO, logger="draftdesk.security"):
        approved = client.post(
            f"{KNOWLEDGE_URL}/{document['id']}/approve", headers=admin_headers
        )
        deleted = client.delete(
            f"{KNOWLEDGE_URL}/{document['id']}", headers=admin_headers
        )

    assert approved.status_code == 200
    assert deleted.status_code == 204
    messages = " ".join(record.getMessage() for record in caplog.records)
    assert "event=knowledge.approved" in messages
    assert "event=knowledge.deleted" in messages


def test_denied_delete_is_logged(client, auth_headers, caplog):
    document = client.post(
        KNOWLEDGE_URL,
        headers=auth_headers,
        json={"title": "Refund policy", "content": "Refunds within 30 days."},
    ).json()

    with caplog.at_level(logging.WARNING, logger="draftdesk.security"):
        response = client.delete(
            f"{KNOWLEDGE_URL}/{document['id']}", headers=auth_headers
        )

    assert response.status_code == 403
    assert any(
        "event=knowledge.delete_denied" in record.getMessage()
        for record in caplog.records
    )
