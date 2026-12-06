from types import SimpleNamespace

from app import auth as auth_module
from app.config import Settings


def _restrict_to(monkeypatch, domains: set[str]) -> None:
    """Swap the settings lookup for an explicit allowlist."""
    monkeypatch.setattr(
        auth_module,
        "get_settings",
        lambda: SimpleNamespace(allowed_email_domain_set=domains),
    )


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_allowed_email_domains_parsing():
    settings = Settings(
        secret_key="test-only-secret-key-32-bytes-minimum",
        allowed_email_domains='ACME.com, "@Acme.co.uk"',
    )
    assert settings.allowed_email_domain_set == {"acme.com", "acme.co.uk"}


def test_allowed_email_domains_json_array_and_empty():
    settings = Settings(
        secret_key="test-only-secret-key-32-bytes-minimum",
        allowed_email_domains='["acme.com", "acme.co.uk"]',
    )
    assert settings.allowed_email_domain_set == {"acme.com", "acme.co.uk"}
    assert Settings(
        secret_key="test-only-secret-key-32-bytes-minimum"
    ).allowed_email_domain_set == set()


def test_auth_config_is_public_and_open_by_default(client):
    response = client.get("/api/v1/auth/config")
    assert response.status_code == 200
    assert response.json() == {
        "email_domain_restriction": False,
        "allowed_domains": [],
    }


def test_auth_config_reports_company_domains(client, monkeypatch):
    _restrict_to(monkeypatch, {"acme.co.uk", "acme.com"})
    response = client.get("/api/v1/auth/config")
    assert response.status_code == 200
    assert response.json() == {
        "email_domain_restriction": True,
        "allowed_domains": ["acme.co.uk", "acme.com"],
    }


def test_register_rejects_unlisted_domain(client, monkeypatch):
    _restrict_to(monkeypatch, {"acme.com"})
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@outside.com", "password": "password123"},
    )
    assert response.status_code == 403
    assert "@acme.com" in response.json()["detail"]


def test_register_allows_listed_domain(client, monkeypatch):
    _restrict_to(monkeypatch, {"acme.com"})
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@acme.com", "password": "password123"},
    )
    assert response.status_code == 201
    assert response.json()["email"] == "alice@acme.com"


def test_login_rejects_unlisted_domain(client, monkeypatch):
    client.post(
        "/api/v1/auth/register",
        json={"email": "alice@outside.com", "password": "password123"},
    )
    _restrict_to(monkeypatch, {"acme.com"})
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@outside.com", "password": "password123"},
    )
    assert response.status_code == 403


def test_login_allows_listed_domain(client, monkeypatch):
    _restrict_to(monkeypatch, {"acme.com"})
    client.post(
        "/api/v1/auth/register",
        json={"email": "alice@acme.com", "password": "password123"},
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@acme.com", "password": "password123"},
    )
    assert response.status_code == 200


def test_register_returns_user_without_password_hash(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "Alice@Example.com", "password": "password123"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "alice@example.com"
    assert "hashed_password" not in body


def test_register_duplicate_email(client):
    payload = {"email": "alice@example.com", "password": "password123"}
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 409


def test_register_rejects_short_password(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "a@example.com", "password": "short"},
    )
    assert response.status_code == 422


def test_login_returns_token_and_me_works(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "password123"},
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "password123"},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]

    me = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_login_wrong_password(client):
    client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "password123"},
    )
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "wrongpass"},
    )
    assert response.status_code == 401


def test_me_without_token_is_unauthorized(client):
    assert client.get("/api/v1/auth/me").status_code == 401
