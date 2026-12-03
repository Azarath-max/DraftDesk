KNOWLEDGE_URL = "/api/v1/knowledge"
TICKET_URL = "/api/v1/tickets"


def create_doc(client, headers, **overrides):
    payload = {"title": "Refund policy", "content": "Refunds are allowed within 30 days."}
    payload.update(overrides)
    return client.post(KNOWLEDGE_URL, headers=headers, json=payload)


def create_ticket(client, headers, **overrides):
    payload = {
        "customer_email": "cust@example.com",
        "subject": "Refund question",
        "body": "I was charged twice and would like a refund.",
    }
    payload.update(overrides)
    return client.post(TICKET_URL, headers=headers, json=payload)


def triage(client, headers, ticket_id):
    return client.post(f"{TICKET_URL}/{ticket_id}/triage", headers=headers)


def model_response(priority="high", source_ids=None):
    return {
        "priority": priority,
        "category": "billing",
        "sentiment": "negative",
        "draft_reply": "Sorry about the duplicate charge. We'll refund it shortly.",
        "source_ids": source_ids if source_ids is not None else [],
    }


def test_triage_drafts_reply_and_waits_for_human(
    client, auth_headers, admin_headers, fake_ai
):
    doc = create_doc(client, admin_headers).json()
    fake_ai.response = model_response(source_ids=[doc["id"]])
    ticket = create_ticket(client, auth_headers).json()

    response = triage(client, auth_headers, ticket["id"])
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "awaiting_review"
    assert body["priority"] == "high"
    assert body["category"] == "billing"
    assert body["sentiment"] == "negative"
    assert body["draft_reply"].startswith("Sorry")
    assert body["source_ids"] == [doc["id"]]


def test_invented_citations_are_rejected(client, auth_headers, admin_headers, fake_ai):
    create_doc(client, admin_headers)
    fake_ai.response = model_response(source_ids=[999])
    ticket = create_ticket(client, auth_headers).json()

    response = triage(client, auth_headers, ticket["id"])
    assert response.status_code == 502
    assert "unknown sources" in response.json()["detail"]


def test_citation_is_required_when_knowledge_exists(
    client, auth_headers, admin_headers, fake_ai
):
    create_doc(client, admin_headers)
    fake_ai.response = model_response(source_ids=[])
    ticket = create_ticket(client, auth_headers).json()

    assert triage(client, auth_headers, ticket["id"]).status_code == 502


def test_triage_without_knowledge_needs_no_citations(client, auth_headers, fake_ai):
    fake_ai.response = model_response(source_ids=[])
    ticket = create_ticket(client, auth_headers).json()

    assert triage(client, auth_headers, ticket["id"]).status_code == 200


def test_deterministic_escalation_wins(
    client, auth_headers, admin_headers, fake_ai
):
    create_doc(client, admin_headers)
    doc_id = client.get(KNOWLEDGE_URL, headers=auth_headers).json()["items"][0]["id"]
    fake_ai.response = model_response(priority="low", source_ids=[doc_id])
    ticket = create_ticket(client, auth_headers, body="This is fraud, urgent!").json()

    response = triage(client, auth_headers, ticket["id"])
    assert response.status_code == 200
    assert response.json()["priority"] == "urgent"


def test_invalid_model_shape_is_rejected(
    client, auth_headers, admin_headers, fake_ai
):
    create_doc(client, admin_headers)
    fake_ai.response = {"priority": "banana", "source_ids": []}
    ticket = create_ticket(client, auth_headers).json()

    assert triage(client, auth_headers, ticket["id"]).status_code == 502


def test_triage_uses_both_embedding_task_types(
    client, auth_headers, admin_headers, fake_ai
):
    doc = create_doc(client, admin_headers).json()
    fake_ai.response = model_response(source_ids=[doc["id"]])
    ticket = create_ticket(client, auth_headers).json()
    assert triage(client, auth_headers, ticket["id"]).status_code == 200

    task_types = {task for _, task in fake_ai.embed_calls}
    assert {"RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"}.issubset(task_types)


def test_other_users_ticket_cannot_be_triaged(client, auth_headers, other_headers, fake_ai):
    ticket = create_ticket(client, auth_headers).json()
    assert triage(client, other_headers, ticket["id"]).status_code == 404


def test_triage_requires_auth(client):
    assert client.post(f"{TICKET_URL}/1/triage").status_code == 401
