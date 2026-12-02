import pytest

from app import inbound
from app.inbound import get_inbound_secret
from app.main import app

SECRET = "inbound-test-secret"
HEADERS = {"X-Inbound-Secret": SECRET}


def configure(secret: str = SECRET) -> None:
    app.dependency_overrides[get_inbound_secret] = lambda: secret


@pytest.fixture(autouse=True)
def _clear_inbound_override():
    yield
    app.dependency_overrides.pop(get_inbound_secret, None)


def message(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "owner_email": "owner@example.com",
        "external_id": "msg-001",
        "customer_email": "customer@example.com",
        "subject": "Where is my order?",
        "body": "My order has not arrived yet.",
    }
    payload.update(overrides)
    return payload


def test_inbound_creates_ticket_and_audit_event(client, auth_headers):
    configure()

    response = client.post("/api/v1/inbound", json=message(), headers=HEADERS)

    assert response.status_code == 201
    ticket = response.json()
    assert ticket["status"] == "new"
    assert ticket["external_id"] == "msg-001"
    assert ticket["customer_email"] == "customer@example.com"

    listed = client.get("/api/v1/tickets", headers=auth_headers).json()
    assert listed["total"] == 1

    events = client.get(
        f"/api/v1/tickets/{ticket['id']}/events", headers=auth_headers
    ).json()
    assert events[0]["action"] == "created"
    assert events[0]["actor_email"] == "owner@example.com"


def test_inbound_rejects_wrong_secret(client, auth_headers):
    configure()

    response = client.post(
        "/api/v1/inbound", json=message(), headers={"X-Inbound-Secret": "wrong"}
    )

    assert response.status_code == 401


def test_inbound_requires_a_secret(client, auth_headers):
    configure()

    response = client.post("/api/v1/inbound", json=message())

    assert response.status_code == 401


def test_inbound_unconfigured_returns_503(client):
    configure("")

    response = client.post("/api/v1/inbound", json=message(), headers=HEADERS)

    assert response.status_code == 503


def test_inbound_unknown_owner_returns_404(client):
    configure()

    response = client.post(
        "/api/v1/inbound",
        json=message(owner_email="ghost@example.com"),
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_inbound_is_idempotent(client, auth_headers):
    configure()

    first = client.post("/api/v1/inbound", json=message(), headers=HEADERS)
    second = client.post("/api/v1/inbound", json=message(), headers=HEADERS)

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]

    listed = client.get("/api/v1/tickets", headers=auth_headers).json()
    assert listed["total"] == 1


def test_inbound_survives_a_concurrent_retry(client, auth_headers, monkeypatch):
    """Two retries can race past the lookup; the unique index decides."""
    configure()

    first = client.post("/api/v1/inbound", json=message(), headers=HEADERS)
    assert first.status_code == 201

    real_find_existing = inbound.find_existing
    calls = {"count": 0}

    def miss_once(db, owner_id, external_id):
        calls["count"] += 1
        if calls["count"] == 1:
            return None  # Pretend the race winner had not committed yet.
        return real_find_existing(db, owner_id, external_id)

    monkeypatch.setattr(inbound, "find_existing", miss_once)

    second = client.post("/api/v1/inbound", json=message(), headers=HEADERS)

    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert calls["count"] == 2

    listed = client.get("/api/v1/tickets", headers=auth_headers).json()
    assert listed["total"] == 1
