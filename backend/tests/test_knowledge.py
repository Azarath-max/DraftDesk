from app.ai import AIServiceError

KNOWLEDGE_URL = "/api/v1/knowledge"


def create_doc(client, headers, **overrides):
    payload = {"title": "Refund policy", "content": "Refunds are allowed within 30 days."}
    payload.update(overrides)
    return client.post(KNOWLEDGE_URL, headers=headers, json=payload)


def test_create_document(client, auth_headers):
    response = create_doc(client, auth_headers)
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Refund policy"
    assert body["content"].startswith("Refunds")


def test_create_document_requires_auth(client):
    response = client.post(KNOWLEDGE_URL, json={"title": "A", "content": "B"})
    assert response.status_code == 401


def test_empty_title_is_rejected(client, auth_headers):
    response = create_doc(client, auth_headers, title="")
    assert response.status_code == 422


def test_list_and_search_documents(client, auth_headers):
    create_doc(client, auth_headers)
    create_doc(client, auth_headers, title="Shipping policy", content="Ships in 2 days.")

    listing = client.get(KNOWLEDGE_URL, headers=auth_headers)
    assert listing.json()["total"] == 2

    search = client.get(KNOWLEDGE_URL, params={"q": "shipping"}, headers=auth_headers)
    assert search.json()["total"] == 1
    assert search.json()["items"][0]["title"] == "Shipping policy"


def test_get_and_update_document(client, auth_headers):
    document = create_doc(client, auth_headers).json()
    assert client.get(f"{KNOWLEDGE_URL}/{document['id']}", headers=auth_headers).json() == document

    response = client.patch(
        f"{KNOWLEDGE_URL}/{document['id']}",
        headers=auth_headers,
        json={"content": "Refunds within 14 days."},
    )
    assert response.status_code == 200
    assert response.json()["content"] == "Refunds within 14 days."
    assert response.json()["title"] == "Refund policy"


def test_other_users_document_looks_missing(client, auth_headers, other_headers):
    document = create_doc(client, auth_headers).json()
    assert client.get(f"{KNOWLEDGE_URL}/{document['id']}", headers=other_headers).status_code == 404


def test_delete_document(client, auth_headers):
    document = create_doc(client, auth_headers).json()
    deleted = client.delete(f"{KNOWLEDGE_URL}/{document['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get(f"{KNOWLEDGE_URL}/{document['id']}", headers=auth_headers).status_code == 404


def test_title_only_update_keeps_content_and_reembeds(client, auth_headers, fake_ai):
    document = create_doc(client, auth_headers).json()
    before = len(fake_ai.embed_calls)

    response = client.patch(
        f"{KNOWLEDGE_URL}/{document['id']}",
        headers=auth_headers,
        json={"title": "Updated policy"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Updated policy"
    assert response.json()["content"] == document["content"]
    assert len(fake_ai.embed_calls) == before + 1


def test_create_document_embed_failure_is_502(client, auth_headers, fake_ai, monkeypatch):
    def boom(text, task_type):
        raise AIServiceError("embedding down")

    monkeypatch.setattr(fake_ai, "embed", boom)
    response = create_doc(client, auth_headers)
    assert response.status_code == 502
    assert "embedding down" in response.json()["detail"]


def test_update_embed_failure_leaves_document_unchanged(
    client, auth_headers, fake_ai, monkeypatch
):
    document = create_doc(client, auth_headers).json()

    def boom(text, task_type):
        raise AIServiceError("embedding down")

    monkeypatch.setattr(fake_ai, "embed", boom)
    response = client.patch(
        f"{KNOWLEDGE_URL}/{document['id']}",
        headers=auth_headers,
        json={"content": "Refunds within 14 days."},
    )
    assert response.status_code == 502
    assert (
        client.get(f"{KNOWLEDGE_URL}/{document['id']}", headers=auth_headers).json()
        == document
    )


def test_other_user_cannot_update_or_delete_document(
    client, auth_headers, other_headers
):
    document = create_doc(client, auth_headers).json()
    url = f"{KNOWLEDGE_URL}/{document['id']}"

    assert (
        client.patch(
            url, headers=other_headers, json={"title": "Stolen"}
        ).status_code
        == 404
    )
    assert client.delete(url, headers=other_headers).status_code == 404

