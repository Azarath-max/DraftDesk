from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError

from app import schemas
from app.config import Settings, get_settings
from app.security import verify_password

ME_URL = "/api/v1/auth/me"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def make_token(**overrides):
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": "1",
        "typ": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    payload.update(overrides)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def test_me_rejects_malformed_token(client):
    assert client.get(ME_URL, headers=bearer("not-a-jwt")).status_code == 401


def test_me_rejects_token_signed_with_another_secret(client):
    token = jwt.encode(
        {"sub": "1", "typ": "access"},
        "a-completely-different-secret-value",
        algorithm=get_settings().algorithm,
    )
    assert client.get(ME_URL, headers=bearer(token)).status_code == 401


def test_me_rejects_expired_token(client):
    token = make_token(exp=datetime.now(UTC) - timedelta(minutes=1))
    assert client.get(ME_URL, headers=bearer(token)).status_code == 401


def test_me_rejects_wrong_token_type(client):
    assert (
        client.get(ME_URL, headers=bearer(make_token(typ="refresh"))).status_code
        == 401
    )


def test_me_rejects_non_numeric_subject(client):
    assert (
        client.get(ME_URL, headers=bearer(make_token(sub="not-an-id"))).status_code
        == 401
    )


def test_me_rejects_token_for_missing_user(client):
    assert (
        client.get(ME_URL, headers=bearer(make_token(sub="999999"))).status_code
        == 401
    )


def test_verify_password_handles_invalid_hash():
    assert verify_password("password123", "not-a-bcrypt-hash") is False


def test_password_byte_limit_is_enforced():
    with pytest.raises(ValidationError):
        schemas.UserCreate(email="x@example.com", password="é" * 37)  # 74 bytes


def test_weak_secret_key_is_refused():
    with pytest.raises(ValidationError):
        Settings(secret_key="too-short")
