TICKET_URL = "/api/v1/tickets"


def create_doc(client, headers):
    response = client.post(
        "/api/v1/knowledge",
        headers=headers,
        json={"title": "Refund policy", "content": "Refunds within 30 days."},
    )
    return response.json()


def create_ticket(client, headers):
    response = client.post(
        TICKET_URL,
        headers=headers,
        json={
            "customer_email": "cust@example.com",
            "subject": "Refund question",
            "body": "I was charged twice and would like a refund.",
        },
    )
    return response.json()


def triage(client, headers, ticket_id):
    return client.post(f"{TICKET_URL}/{ticket_id}/triage", headers=headers)


def draft_response(source_id):
    return {
        "priority": "high",
        "category": "billing",
        "sentiment": "negative",
        "draft_reply": "Sorry about the duplicate charge. We'll review it shortly.",
        "source_ids": [source_id],
    }


def ready_ticket(client, headers, admin_headers, fake_ai):
    doc = create_doc(client, admin_headers)
    fake_ai.response = draft_response(doc["id"])
    ticket = create_ticket(client, headers)
    assert triage(client, headers, ticket["id"]).status_code == 200
    return ticket


def test_approve_moves_draft_to_approved(client, auth_headers, admin_headers, fake_ai):
    ticket = ready_ticket(client, auth_headers, admin_headers, fake_ai)

    response = client.post(
        f"{TICKET_URL}/{ticket['id']}/approve", headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert response.json()["approved_at"] is not None

    events = client.get(
        f"{TICKET_URL}/{ticket['id']}/events", headers=auth_headers
    ).json()
    actions = [event["action"] for event in events]
    assert actions == ["approved", "triaged", "created"]
    assert events[0]["actor_email"] == "owner@example.com"


def test_approve_requires_review_state(client, auth_headers, fake_ai):
    ticket = create_ticket(client, auth_headers)
    response = client.post(
        f"{TICKET_URL}/{ticket['id']}/approve", headers=auth_headers
    )
    assert response.status_code == 409
    assert "awaiting review" in response.json()["detail"]


def test_approve_requires_an_actual_draft(client, auth_headers):
    ticket = create_ticket(client, auth_headers)
    patched = client.patch(
        f"{TICKET_URL}/{ticket['id']}",
        headers=auth_headers,
        json={"status": "awaiting_review"},
    )
    assert patched.status_code == 200

    response = client.post(
        f"{TICKET_URL}/{ticket['id']}/approve", headers=auth_headers
    )
    assert response.status_code == 409


def test_reject_records_reason_and_allows_retry(
    client, auth_headers, admin_headers, fake_ai
):
    ticket = ready_ticket(client, auth_headers, admin_headers, fake_ai)

    rejected = client.post(
        f"{TICKET_URL}/{ticket['id']}/reject",
        headers=auth_headers,
        json={"reason": "Tone is too casual"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    events = client.get(
        f"{TICKET_URL}/{ticket['id']}/events", headers=auth_headers
    ).json()
    assert events[0]["action"] == "rejected"
    assert events[0]["detail"] == "Tone is too casual"

    assert triage(client, auth_headers, ticket["id"]).status_code == 200
    assert client.get(f"{TICKET_URL}/{ticket['id']}", headers=auth_headers).json()[
        "status"
    ] == "awaiting_review"


def test_approved_ticket_cannot_be_retriaged(
    client, auth_headers, admin_headers, fake_ai
):
    ticket = ready_ticket(client, auth_headers, admin_headers, fake_ai)
    assert client.post(
        f"{TICKET_URL}/{ticket['id']}/approve", headers=auth_headers
    ).status_code == 200

    response = triage(client, auth_headers, ticket["id"])
    assert response.status_code == 409
    assert "approved" in response.json()["detail"]


def test_status_patch_cannot_skip_the_workflow(client, auth_headers):
    ticket = create_ticket(client, auth_headers)
    response = client.patch(
        f"{TICKET_URL}/{ticket['id']}",
        headers=auth_headers,
        json={"status": "sent"},
    )
    assert response.status_code == 409


def test_status_patch_is_audited(client, auth_headers):
    ticket = create_ticket(client, auth_headers)
    response = client.patch(
        f"{TICKET_URL}/{ticket['id']}",
        headers=auth_headers,
        json={"status": "resolved"},
    )
    assert response.status_code == 200

    events = client.get(
        f"{TICKET_URL}/{ticket['id']}/events", headers=auth_headers
    ).json()
    assert events[0]["action"] == "status_changed"
    assert events[0]["detail"] == "new -> resolved"


def test_other_user_cannot_approve_reject_or_read_events(
    client, auth_headers, admin_headers, other_headers, fake_ai
):
    ticket = ready_ticket(client, auth_headers, admin_headers, fake_ai)

    assert client.post(
        f"{TICKET_URL}/{ticket['id']}/approve", headers=other_headers
    ).status_code == 404
    assert client.post(
        f"{TICKET_URL}/{ticket['id']}/reject",
        headers=other_headers,
        json={"reason": "nope"},
    ).status_code == 404
    assert client.get(
        f"{TICKET_URL}/{ticket['id']}/events", headers=other_headers
    ).status_code == 404


def test_reject_without_reason_uses_default_audit_detail(
    client, auth_headers, admin_headers, fake_ai
):
    ticket = ready_ticket(client, auth_headers, admin_headers, fake_ai)
    response = client.post(
        f"{TICKET_URL}/{ticket['id']}/reject", headers=auth_headers, json={}
    )
    assert response.status_code == 200

    events = client.get(
        f"{TICKET_URL}/{ticket['id']}/events", headers=auth_headers
    ).json()
    assert events[0]["detail"] == "Draft returned for revision"


def test_double_approval_is_rejected_without_extra_audit(
    client, auth_headers, admin_headers, fake_ai
):
    ticket = ready_ticket(client, auth_headers, admin_headers, fake_ai)
    assert (
        client.post(
            f"{TICKET_URL}/{ticket['id']}/approve", headers=auth_headers
        ).status_code
        == 200
    )

    second = client.post(
        f"{TICKET_URL}/{ticket['id']}/approve", headers=auth_headers
    )
    assert second.status_code == 409

    events = client.get(
        f"{TICKET_URL}/{ticket['id']}/events", headers=auth_headers
    ).json()
    assert [event["action"] for event in events] == ["approved", "triaged", "created"]


def test_approved_draft_cannot_be_rejected(
    client, auth_headers, admin_headers, fake_ai
):
    ticket = ready_ticket(client, auth_headers, admin_headers, fake_ai)
    assert (
        client.post(
            f"{TICKET_URL}/{ticket['id']}/approve", headers=auth_headers
        ).status_code
        == 200
    )

    response = client.post(
        f"{TICKET_URL}/{ticket['id']}/reject",
        headers=auth_headers,
        json={"reason": "changed my mind"},
    )
    assert response.status_code == 409

