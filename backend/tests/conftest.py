import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

# Set before importing the app: config.py reads the environment at import time.
os.environ.setdefault("SECRET_KEY", "test-only-secret-key-32-bytes-minimum")

from app.ai import get_gemini_client  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.rate_limit import reset_all_limiters  # noqa: E402

# pgvector needs real Postgres; tests use a separate database from dev data.
TEST_DATABASE_URL = (
    "postgresql+psycopg://draftdesk:draftdesk@localhost:5432/draftdesk_test"
)


class FakeGeminiClient:
    """Deterministic stand-in for Gemini — no network, no API key needed."""

    def __init__(self) -> None:
        self.response: dict | None = None
        self.embed_calls: list[tuple[str, str]] = []

    def embed(self, text: str, task_type: str) -> list[float]:
        self.embed_calls.append((text, task_type))
        vector = [0.0] * 768
        lowered = text.lower()
        if "refund" in lowered:
            vector[0] = 1.0
        if "shipping" in lowered:
            vector[1] = 1.0
        return vector

    def generate_json(self, prompt: str) -> dict:
        if self.response is not None:
            return self.response
        return {
            "priority": "medium",
            "category": "billing",
            "sentiment": "neutral",
            "draft_reply": "Thanks for reaching out. We'll review this shortly.",
            "source_ids": [],
        }


@pytest.fixture(scope="session")
def engine():
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    return engine


@pytest.fixture()
def db_session(engine):
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Rate limits are process-wide; every test starts from a clean window."""
    reset_all_limiters()
    yield
    reset_all_limiters()


@pytest.fixture()
def fake_ai():
    return FakeGeminiClient()


@pytest.fixture()
def client(db_session, fake_ai):
    def override_get_db():
        try:
            yield db_session
        finally:
            # Match production behavior: an uncommitted request leaves no state.
            db_session.rollback()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_gemini_client] = lambda: fake_ai
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def token_headers(client, email: str) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register", json={"email": email, "password": "password123"}
    )
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "password123"}
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def auth_headers(client):
    return token_headers(client, "owner@example.com")


@pytest.fixture()
def other_headers(client):
    return token_headers(client, "other@example.com")


def promote_to_admin(db_session, email: str) -> None:
    """Mirror the documented manual SQL appointment, inside the test session."""
    user = db_session.scalar(select(User).where(User.email == email))
    assert user is not None
    user.is_admin = True
    db_session.commit()


@pytest.fixture()
def admin_headers(client, db_session):
    headers = token_headers(client, "admin@example.com")
    promote_to_admin(db_session, "admin@example.com")
    return headers
