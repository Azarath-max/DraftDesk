from app import models
from app.ai import AIServiceError

TICKET_URL = "/api/v1/tickets"


def create_ticket(client, headers, **overrides):
    payload = {
        "customer_email": "customer@example.com",
        "subject": "Billing question",
        "body": "I was charged twice this month.",
    }
    payload.update(overrides)
    return client.post(TICKET_URL, headers=headers, json=payload)


def test_create_ticket_starts_new_and_untriaged(client, auth_headers):
    response = create_ticket(client, auth_headers)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "new"
    assert body["priority"] is None
    assert body["draft_reply"] is None
    assert body["customer_email"] == "customer@example.com"


def test_create_ticket_requires_auth(client):
    response = client.post(
        TICKET_URL,
        json={
            "customer_email": "customer@example.com",
            "subject": "Hi",
            "body": "Help",
        },
    )
    assert response.status_code == 401


def test_create_ticket_rejects_bad_email(client, auth_headers):
    response = create_ticket(client, auth_headers, customer_email="not-an-email")
    assert response.status_code == 422


def test_list_tickets_is_paginated(client, auth_headers):
    for i in range(3):
        assert create_ticket(client, auth_headers, subject=f"Ticket {i}").status_code == 201

    response = client.get(TICKET_URL, params={"skip": 0, "limit": 2}, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert body["skip"] == 0 and body["limit"] == 2


def test_limit_is_capped(client, auth_headers):
    assert client.get(TICKET_URL, params={"limit": 1000}, headers=auth_headers).status_code == 422


def test_filter_by_status(client, auth_headers):
    first = create_ticket(client, auth_headers).json()
    create_ticket(client, auth_headers)
    patched = client.patch(
        f"{TICKET_URL}/{first['id']}",
        headers=auth_headers,
        json={"status": "resolved"},
    )
    assert patched.status_code == 200

    response = client.get(TICKET_URL, params={"status": "resolved"}, headers=auth_headers)
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == first["id"]


def test_search_matches_subject_or_email(client, auth_headers):
    create_ticket(client, auth_headers, subject="Refund request")
    create_ticket(client, auth_headers, customer_email="other@example.com", subject="Hello")

    response = client.get(TICKET_URL, params={"q": "refund"}, headers=auth_headers)
    assert response.json()["total"] == 1


def test_other_users_ticket_looks_missing(client, auth_headers, other_headers):
    ticket = create_ticket(client, auth_headers).json()
    assert client.get(f"{TICKET_URL}/{ticket['id']}", headers=other_headers).status_code == 404


def test_update_status(client, auth_headers):
    ticket = create_ticket(client, auth_headers).json()
    response = client.patch(
        f"{TICKET_URL}/{ticket['id']}",
        headers=auth_headers,
        json={"status": "awaiting_review"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "awaiting_review"


def test_invalid_status_is_rejected(client, auth_headers):
    ticket = create_ticket(client, auth_headers).json()
    response = client.patch(
        f"{TICKET_URL}/{ticket['id']}", headers=auth_headers, json={"status": "banana"}
    )
    assert response.status_code == 422


def test_delete_ticket(client, auth_headers):
    ticket = create_ticket(client, auth_headers).json()
    assert client.delete(f"{TICKET_URL}/{ticket['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"{TICKET_URL}/{ticket['id']}", headers=auth_headers).status_code == 404


def test_filter_by_priority(client, auth_headers, fake_ai):
    document = client.post(
        "/api/v1/knowledge",
        headers=auth_headers,
        json={"title": "Refund policy", "content": "Refunds within 30 days."},
    ).json()
    fake_ai.response = {
        "priority": "high",
        "category": "billing",
        "sentiment": "negative",
        "draft_reply": "We'll review the charge.",
        "source_ids": [document["id"]],
    }
    ticket = create_ticket(client, auth_headers).json()
    create_ticket(client, auth_headers, subject="Untriaged")
    assert client.post(
        f"{TICKET_URL}/{ticket['id']}/triage", headers=auth_headers
    ).status_code == 200

    response = client.get(
        TICKET_URL, params={"priority": "high"}, headers=auth_headers
    )
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["id"] == ticket["id"]


def test_same_status_patch_is_a_noop(client, auth_headers):
    ticket = create_ticket(client, auth_headers).json()
    response = client.patch(
        f"{TICKET_URL}/{ticket['id']}",
        headers=auth_headers,
        json={"status": "new"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "new"

    events = client.get(
        f"{TICKET_URL}/{ticket['id']}/events", headers=auth_headers
    ).json()
    assert [event["action"] for event in events] == ["created"]


def test_ai_failure_leaves_ticket_untouched(client, auth_headers, fake_ai, monkeypatch):
    ticket = create_ticket(client, auth_headers).json()

    def boom(prompt):
        raise AIServiceError("Gemini is down")

    monkeypatch.setattr(fake_ai, "generate_json", boom)
    response = client.post(
        f"{TICKET_URL}/{ticket['id']}/triage", headers=auth_headers
    )
    assert response.status_code == 502
    assert "Gemini is down" in response.json()["detail"]

    current = client.get(f"{TICKET_URL}/{ticket['id']}", headers=auth_headers).json()
    assert current["status"] == "new"
    assert current["priority"] is None
    assert current["draft_reply"] is None
    events = client.get(
        f"{TICKET_URL}/{ticket['id']}/events", headers=auth_headers
    ).json()
    assert [event["action"] for event in events] == ["created"]


def test_deleting_ticket_cascades_audit_events(client, auth_headers, db_session):
    ticket = create_ticket(client, auth_headers).json()
    assert db_session.query(models.AuditEvent).count() == 1

    assert (
        client.delete(f"{TICKET_URL}/{ticket['id']}", headers=auth_headers).status_code
        == 204
    )
    assert db_session.query(models.AuditEvent).count() == 0

