import io

from app.ai import AIServiceError
from app.ingest import ExtractedDocument
from app.models import KnowledgeSource

KNOWLEDGE_URL = "/api/v1/knowledge"


def create_doc(client, headers, **overrides):
    payload = {"title": "Refund policy", "content": "Refunds are allowed within 30 days."}
    payload.update(overrides)
    return client.post(KNOWLEDGE_URL, headers=headers, json=payload)


def approved_doc(client, admin_headers, **overrides):
    response = create_doc(client, admin_headers, **overrides)
    assert response.status_code == 201
    assert response.json()["status"] == "approved"
    return response.json()


def make_docx(text: str) -> bytes:
    from docx import Document

    document = Document()
    document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_admin_create_is_approved(client, admin_headers):
    response = create_doc(client, admin_headers)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "approved"
    assert body["source_type"] == "manual"
    assert body["source_url"] is None
    assert body["source_filename"] is None
    assert body["owner_email"] == "admin@example.com"


def test_member_create_is_pending(client, auth_headers):
    response = create_doc(client, auth_headers)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert body["owner_email"] == "owner@example.com"


def test_create_document_requires_auth(client):
    response = client.post(KNOWLEDGE_URL, json={"title": "A", "content": "B"})
    assert response.status_code == 401


def test_empty_title_is_rejected(client, auth_headers):
    response = create_doc(client, auth_headers, title="")
    assert response.status_code == 422


def test_approved_documents_are_shared_with_every_member(
    client, admin_headers, other_headers
):
    document = approved_doc(client, admin_headers)

    listing = client.get(KNOWLEDGE_URL, headers=other_headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["id"] == document["id"]

    direct = client.get(f"{KNOWLEDGE_URL}/{document['id']}", headers=other_headers)
    assert direct.status_code == 200


def test_pending_submission_is_private_until_approved(
    client, auth_headers, admin_headers, other_headers
):
    document = create_doc(client, auth_headers).json()

    mine = client.get(KNOWLEDGE_URL, headers=auth_headers).json()
    assert mine["total"] == 1
    assert mine["items"][0]["status"] == "pending"

    theirs = client.get(KNOWLEDGE_URL, headers=other_headers).json()
    assert theirs["total"] == 0
    assert (
        client.get(f"{KNOWLEDGE_URL}/{document['id']}", headers=other_headers).status_code
        == 404
    )

    queue = client.get(
        KNOWLEDGE_URL, params={"status": "pending"}, headers=admin_headers
    ).json()
    assert queue["total"] == 1
    assert queue["items"][0]["id"] == document["id"]


def test_list_and_search_shared_documents(client, admin_headers, other_headers):
    approved_doc(client, admin_headers)
    approved_doc(client, admin_headers, title="Shipping policy", content="Ships in 2 days.")

    listing = client.get(KNOWLEDGE_URL, headers=other_headers)
    assert listing.json()["total"] == 2

    search = client.get(KNOWLEDGE_URL, params={"q": "shipping"}, headers=other_headers)
    assert search.json()["total"] == 1
    assert search.json()["items"][0]["title"] == "Shipping policy"


def test_owner_can_get_and_update_own_pending_document(client, auth_headers):
    document = create_doc(client, auth_headers).json()
    fetched = client.get(f"{KNOWLEDGE_URL}/{document['id']}", headers=auth_headers)
    assert fetched.status_code == 200

    response = client.patch(
        f"{KNOWLEDGE_URL}/{document['id']}",
        headers=auth_headers,
        json={"content": "Refunds within 14 days."},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["content"] == "Refunds within 14 days."
    assert body["title"] == "Refund policy"
    assert body["status"] == "pending"


def test_editing_an_approved_document_sends_it_back_for_review(
    client, auth_headers, admin_headers, other_headers
):
    document = create_doc(client, auth_headers).json()
    assert (
        client.post(
            f"{KNOWLEDGE_URL}/{document['id']}/approve", headers=admin_headers
        ).json()["status"]
        == "approved"
    )

    response = client.patch(
        f"{KNOWLEDGE_URL}/{document['id']}",
        headers=auth_headers,
        json={"title": "Updated refund policy"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "pending"
    assert (
        client.get(f"{KNOWLEDGE_URL}/{document['id']}", headers=other_headers).status_code
        == 404
    )


def test_admin_edit_keeps_approved_status(client, admin_headers):
    document = approved_doc(client, admin_headers)
    response = client.patch(
        f"{KNOWLEDGE_URL}/{document['id']}",
        headers=admin_headers,
        json={"title": "Admin-updated policy"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Admin-updated policy"
    assert response.json()["status"] == "approved"


def test_non_owner_cannot_edit_a_shared_document(
    client, admin_headers, other_headers
):
    document = approved_doc(client, admin_headers)
    response = client.patch(
        f"{KNOWLEDGE_URL}/{document['id']}",
        headers=other_headers,
        json={"title": "Stolen"},
    )
    assert response.status_code == 403


def test_admin_approves_and_rejects_submissions(
    client, auth_headers, admin_headers, other_headers
):
    approved = create_doc(client, auth_headers).json()
    rejected = create_doc(client, auth_headers, title="Old policy").json()

    response = client.post(
        f"{KNOWLEDGE_URL}/{approved['id']}/approve", headers=admin_headers
    )
    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    assert (
        client.get(f"{KNOWLEDGE_URL}/{approved['id']}", headers=other_headers).status_code
        == 200
    )

    response = client.post(
        f"{KNOWLEDGE_URL}/{rejected['id']}/reject", headers=admin_headers
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert (
        client.get(f"{KNOWLEDGE_URL}/{rejected['id']}", headers=other_headers).status_code
        == 404
    )
    assert (
        client.get(f"{KNOWLEDGE_URL}/{rejected['id']}", headers=auth_headers)
        .json()["status"]
        == "rejected"
    )


def test_only_admins_can_approve_or_reject(client, auth_headers):
    document = create_doc(client, auth_headers).json()

    assert (
        client.post(
            f"{KNOWLEDGE_URL}/{document['id']}/approve", headers=auth_headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{KNOWLEDGE_URL}/{document['id']}/reject", headers=auth_headers
        ).status_code
        == 403
    )


def test_approval_workflow_guards_status(
    client, auth_headers, admin_headers
):
    document = approved_doc(client, admin_headers)

    assert (
        client.post(
            f"{KNOWLEDGE_URL}/{document['id']}/approve", headers=admin_headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"{KNOWLEDGE_URL}/{document['id']}/reject", headers=admin_headers
        ).status_code
        == 409
    )

    pending = create_doc(client, auth_headers).json()
    assert (
        client.post(
            f"{KNOWLEDGE_URL}/{pending['id']}/reject", headers=admin_headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"{KNOWLEDGE_URL}/{pending['id']}/approve", headers=admin_headers
        ).status_code
        == 409
    )


def test_only_admins_can_delete_documents(
    client, auth_headers, admin_headers, other_headers
):
    pending = create_doc(client, auth_headers).json()
    approved = approved_doc(client, admin_headers)

    assert (
        client.delete(f"{KNOWLEDGE_URL}/{pending['id']}", headers=auth_headers).status_code
        == 403
    )
    assert (
        client.delete(f"{KNOWLEDGE_URL}/{approved['id']}", headers=auth_headers).status_code
        == 403
    )
    assert (
        client.delete(f"{KNOWLEDGE_URL}/{pending['id']}", headers=other_headers).status_code
        == 404
    )

    assert (
        client.delete(f"{KNOWLEDGE_URL}/{pending['id']}", headers=admin_headers).status_code
        == 204
    )
    assert (
        client.delete(f"{KNOWLEDGE_URL}/{approved['id']}", headers=admin_headers).status_code
        == 204
    )
    assert (
        client.get(f"{KNOWLEDGE_URL}/{approved['id']}", headers=admin_headers).status_code
        == 404
    )


def test_title_only_update_keeps_content_and_reembeds(
    client, admin_headers, fake_ai
):
    document = approved_doc(client, admin_headers)
    before = len(fake_ai.embed_calls)

    response = client.patch(
        f"{KNOWLEDGE_URL}/{document['id']}",
        headers=admin_headers,
        json={"title": "Updated policy"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Updated policy"
    assert response.json()["content"] == document["content"]
    assert len(fake_ai.embed_calls) == before + 1


def test_create_document_embed_failure_is_502(
    client, auth_headers, fake_ai, monkeypatch
):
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


def test_member_docx_upload_is_pending_and_parseable(client, auth_headers):
    response = client.post(
        f"{KNOWLEDGE_URL}/import/file",
        headers=auth_headers,
        files={
            "file": (
                "refund-policy.docx",
                make_docx("Refunds are allowed within 30 days."),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert body["source_type"] == "docx"
    assert body["source_filename"] == "refund-policy.docx"
    assert body["title"] == "refund-policy"
    assert "Refunds are allowed" in body["content"]


def test_admin_upload_with_custom_title_is_approved(client, admin_headers):
    response = client.post(
        f"{KNOWLEDGE_URL}/import/file",
        headers=admin_headers,
        data={"title": "Refund policy"},
        files={
            "file": (
                "policy.docx",
                make_docx("Refunds are allowed within 30 days."),
                "application/octet-stream",
            )
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "approved"
    assert body["title"] == "Refund policy"


def test_upload_rejects_unsupported_and_empty_files(client, auth_headers):
    unsupported = client.post(
        f"{KNOWLEDGE_URL}/import/file",
        headers=auth_headers,
        files={"file": ("policy.doc", b"not really a doc", "application/msword")},
    )
    assert unsupported.status_code == 400

    empty = client.post(
        f"{KNOWLEDGE_URL}/import/file",
        headers=auth_headers,
        files={"file": ("policy.docx", b"", "application/octet-stream")},
    )
    assert empty.status_code == 400


def test_upload_embed_failure_is_502(client, auth_headers, fake_ai, monkeypatch):
    def boom(text, task_type):
        raise AIServiceError("embedding down")

    monkeypatch.setattr(fake_ai, "embed", boom)
    response = client.post(
        f"{KNOWLEDGE_URL}/import/file",
        headers=auth_headers,
        files={"file": ("policy.docx", make_docx("Refund policy text."), "text/plain")},
    )
    assert response.status_code == 502


def test_member_link_import_is_pending(
    client, auth_headers, monkeypatch
):
    extracted = ExtractedDocument(
        title="Refund policy",
        content="Refunds are allowed within 30 days.",
        source_type=KnowledgeSource.LINK,
        source_url="https://example.com/policy",
    )
    monkeypatch.setattr("app.knowledge.fetch_link_text", lambda url, title: extracted)

    response = client.post(
        f"{KNOWLEDGE_URL}/import/link",
        headers=auth_headers,
        json={"url": "https://example.com/policy"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert body["source_type"] == "link"
    assert body["source_url"] == "https://example.com/policy"
    assert body["title"] == "Refund policy"


def test_link_import_rejects_private_addresses(client, auth_headers):
    response = client.post(
        f"{KNOWLEDGE_URL}/import/link",
        headers=auth_headers,
        json={"url": "http://127.0.0.1/secret"},
    )
    assert response.status_code == 400
    assert "private or local" in response.json()["detail"]


def test_link_import_requires_http_url(client, auth_headers):
    response = client.post(
        f"{KNOWLEDGE_URL}/import/link",
        headers=auth_headers,
        json={"url": "file:///etc/passwd"},
    )
    assert response.status_code == 422
