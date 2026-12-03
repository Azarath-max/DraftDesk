from sqlalchemy import select

from app.models import User

PERFORMANCE_URL = "/api/v1/tickets/performance"


def headers_for(client, email: str) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register", json={"email": email, "password": "password123"}
    )
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "password123"}
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def promote_to_admin(db_session, email: str) -> None:
    user = db_session.scalar(select(User).where(User.email == email))
    user.is_admin = True
    db_session.commit()


def test_new_account_is_not_admin(client, auth_headers):
    body = client.get("/api/v1/auth/me", headers=auth_headers).json()
    assert body["is_admin"] is False


def test_user_can_view_own_performance(client, auth_headers):
    client.post(
        "/api/v1/tickets",
        headers=auth_headers,
        json={
            "customer_email": "customer@example.com",
            "subject": "Billing question",
            "body": "I was charged twice this month.",
        },
    )
    me = client.get("/api/v1/auth/me", headers=auth_headers).json()

    response = client.get(f"{PERFORMANCE_URL}/{me['id']}", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == me["id"]
    assert body["total_tickets"] == 1
    assert body["by_status"] == {"new": 1}
    assert body["by_action"] == {"created": 1}


def test_user_cannot_view_another_account(client, auth_headers, other_headers):
    other = client.get("/api/v1/auth/me", headers=other_headers).json()

    response = client.get(f"{PERFORMANCE_URL}/{other['id']}", headers=auth_headers)

    assert response.status_code == 403


def test_admin_can_view_any_account_and_list_all(client, db_session):
    admin_headers = headers_for(client, "admin@example.com")
    promote_to_admin(db_session, "admin@example.com")
    member_headers = headers_for(client, "member@example.com")
    member = db_session.scalar(select(User).where(User.email == "member@example.com"))

    response = client.get(f"{PERFORMANCE_URL}/{member.id}", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["email"] == "member@example.com"

    listing = client.get(PERFORMANCE_URL, headers=admin_headers)
    assert listing.status_code == 200
    emails = {row["email"] for row in listing.json()}
    assert {"admin@example.com", "member@example.com"} <= emails

    forbidden = client.get(PERFORMANCE_URL, headers=member_headers)
    assert forbidden.status_code == 403


def test_unknown_account_is_404_for_admin(client, db_session):
    admin_headers = headers_for(client, "admin@example.com")
    promote_to_admin(db_session, "admin@example.com")

    response = client.get(f"{PERFORMANCE_URL}/999999", headers=admin_headers)

    assert response.status_code == 404
