from datetime import UTC, datetime, timedelta

from app import models

DASHBOARD_URL = "/api/v1/dashboard"
TICKET_URL = "/api/v1/tickets"


def create_ticket(client, headers, **overrides):
    payload = {
        "customer_email": "cust@example.com",
        "subject": "Refund question",
        "body": "I was charged twice and would like a refund.",
    }
    payload.update(overrides)
    return client.post(TICKET_URL, headers=headers, json=payload).json()


def set_age(db_session, ticket_id, hours):
    ticket = db_session.get(models.Ticket, ticket_id)
    ticket.created_at = datetime.now(UTC) - timedelta(hours=hours)
    db_session.commit()


def ready_ticket(client, headers, admin_headers, fake_ai):
    document = client.post(
        "/api/v1/knowledge",
        headers=admin_headers,
        json={"title": "Refund policy", "content": "Refunds within 30 days."},
    ).json()
    fake_ai.response = {
        "priority": "high",
        "category": "billing",
        "sentiment": "negative",
        "draft_reply": "Sorry about the duplicate charge. We'll review it shortly.",
        "source_ids": [document["id"]],
    }
    ticket = create_ticket(client, headers)
    assert client.post(
        f"{TICKET_URL}/{ticket['id']}/triage", headers=headers
    ).status_code == 200
    return ticket


def test_dashboard_is_empty_for_new_user(client, auth_headers):
    response = client.get(DASHBOARD_URL, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["total_tickets"] == 0
    assert body["awaiting_review"] == 0
    assert body["overdue"] == 0
    assert body["at_risk"] == 0
    assert body["queue"] == []
    assert body["approval_quality"] == {
        "approved": 0,
        "edited": 0,
        "unedited_percent": None,
    }


def test_dashboard_counts_statuses(client, auth_headers):
    first = create_ticket(client, auth_headers)
    second = create_ticket(client, auth_headers)
    create_ticket(client, auth_headers)

    assert client.patch(
        f"{TICKET_URL}/{first['id']}",
        headers=auth_headers,
        json={"status": "awaiting_review"},
    ).status_code == 200
    assert client.patch(
        f"{TICKET_URL}/{second['id']}",
        headers=auth_headers,
        json={"status": "resolved"},
    ).status_code == 200

    body = client.get(DASHBOARD_URL, headers=auth_headers).json()
    assert body["total_tickets"] == 3
    assert body["status_counts"]["new"] == 1
    assert body["status_counts"]["awaiting_review"] == 1
    assert body["status_counts"]["resolved"] == 1
    assert body["awaiting_review"] == 1


def test_overdue_open_ticket_is_flagged(client, auth_headers, db_session):
    ticket = create_ticket(client, auth_headers, subject="Old question")
    set_age(db_session, ticket["id"], 48)

    body = client.get(DASHBOARD_URL, headers=auth_headers).json()
    assert body["overdue"] == 1
    assert body["at_risk"] == 0
    assert body["queue"][0]["subject"] == "Old question"
    assert body["queue"][0]["state"] == "breached"
    assert body["queue"][0]["minutes_left"] < 0


def test_ticket_near_deadline_is_at_risk(client, auth_headers, db_session):
    ticket = create_ticket(client, auth_headers)
    set_age(db_session, ticket["id"], 19)  # Medium SLA: 5 hours left.

    body = client.get(DASHBOARD_URL, headers=auth_headers).json()
    assert body["overdue"] == 0
    assert body["at_risk"] == 1
    assert body["queue"][0]["state"] == "at_risk"


def test_approval_stops_the_clock(client, auth_headers, admin_headers, fake_ai, db_session):
    ticket = ready_ticket(client, auth_headers, admin_headers, fake_ai)
    assert client.post(
        f"{TICKET_URL}/{ticket['id']}/approve", headers=auth_headers
    ).status_code == 200

    row = db_session.get(models.Ticket, ticket["id"])
    row.created_at = datetime.now(UTC) - timedelta(hours=2)
    row.approved_at = datetime.now(UTC)
    db_session.commit()

    body = client.get(DASHBOARD_URL, headers=auth_headers).json()
    assert body["status_counts"]["approved"] == 1
    assert body["approved_today"] == 1
    assert body["overdue"] == 0
    assert body["queue"] == []


def test_dashboard_is_owner_scoped(
    client, auth_headers, other_headers, db_session
):
    own = create_ticket(client, auth_headers, subject="Mine")
    create_ticket(client, other_headers, subject="Theirs")
    set_age(db_session, own["id"], 48)

    mine = client.get(DASHBOARD_URL, headers=auth_headers).json()
    theirs = client.get(DASHBOARD_URL, headers=other_headers).json()

    assert mine["total_tickets"] == 1
    assert mine["overdue"] == 1
    assert theirs["total_tickets"] == 1
    assert theirs["overdue"] == 0
    assert theirs["queue"][0]["subject"] == "Theirs"


def test_dashboard_requires_auth(client):
    assert client.get(DASHBOARD_URL).status_code == 401


def test_dashboard_tracks_draft_acceptance(client, auth_headers, admin_headers, fake_ai):
    original = ready_ticket(client, auth_headers, admin_headers, fake_ai)
    edited = ready_ticket(client, auth_headers, admin_headers, fake_ai)

    assert client.patch(
        f"{TICKET_URL}/{edited['id']}/draft",
        headers=auth_headers,
        json={"draft_reply": "A human reworded this before approving."},
    ).status_code == 200

    assert client.post(
        f"{TICKET_URL}/{original['id']}/approve", headers=auth_headers
    ).status_code == 200
    assert client.post(
        f"{TICKET_URL}/{edited['id']}/approve", headers=auth_headers
    ).status_code == 200

    body = client.get(DASHBOARD_URL, headers=auth_headers).json()
    assert body["approval_quality"] == {
        "approved": 2,
        "edited": 1,
        "unedited_percent": 50,
    }
