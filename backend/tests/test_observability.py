import logging
import re

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from app.observability import REQUEST_ID_PATTERN, RequestContextMiddleware


def test_valid_request_id_is_echoed(client):
    response = client.get("/health", headers={"X-Request-ID": "trace-abc_123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-abc_123"


def test_invalid_request_id_is_replaced(client):
    response = client.get("/health", headers={"X-Request-ID": "not a valid id!"})

    request_id = response.headers["X-Request-ID"]
    assert request_id != "not a valid id!"
    assert REQUEST_ID_PATTERN.match(request_id)
    assert len(request_id) == 32


def test_missing_request_id_is_generated(client):
    response = client.get("/health")

    assert REQUEST_ID_PATTERN.match(response.headers["X-Request-ID"])


def test_access_log_records_method_path_status_and_id(client, caplog):
    with caplog.at_level(logging.INFO, logger="draftdesk.access"):
        client.get("/health", headers={"X-Request-ID": "log-me"})

    messages = [record.getMessage() for record in caplog.records]
    assert any(
        "GET /health -> 200" in message and "id=log-me" in message
        for message in messages
    )


def test_oversized_request_id_is_replaced(client):
    response = client.get("/health", headers={"X-Request-ID": "a" * 65})

    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])


def test_unhandled_error_is_logged_with_the_request_id(caplog):
    broken = FastAPI()

    @broken.get("/boom")
    def boom():
        raise RuntimeError("kaboom")

    broken.add_middleware(RequestContextMiddleware)

    with caplog.at_level(logging.ERROR, logger="draftdesk.access"):
        with pytest.raises(RuntimeError):
            with TestClient(broken) as test_client:
                test_client.get("/boom", headers={"X-Request-ID": "boom-id"})

    assert any(
        "request failed" in record.getMessage()
        and "id=boom-id" in record.getMessage()
        for record in caplog.records
    )
