import json
from types import SimpleNamespace

import httpx
import pytest

from app import ai


@pytest.fixture()
def gemini(monkeypatch):
    settings = SimpleNamespace(
        gemini_api_key="test-key",
        gemini_model="test-model",
        gemini_embedding_model="test-embed",
        embedding_dimensions=3,
    )
    monkeypatch.setattr(ai, "get_settings", lambda: settings)
    client = ai.GeminiClient()
    yield client
    client._http.close()


def with_transport(gemini, handler):
    gemini._http.close()
    gemini._http = httpx.Client(transport=httpx.MockTransport(handler))
    return gemini


def json_response(payload, status_code=200):
    return httpx.Response(status_code, json=payload)


def test_generate_json_sends_key_and_parses_text(monkeypatch):
    settings = SimpleNamespace(
        gemini_api_key="test-key",
        gemini_model="test-model",
        gemini_embedding_model="test-embed",
        embedding_dimensions=3,
    )
    monkeypatch.setattr(ai, "get_settings", lambda: settings)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        return json_response(
            {
                "candidates": [
                    {"content": {"parts": [{"text": '{"priority": "high"}'}]}}
                ]
            }
        )

    client = with_transport(ai.GeminiClient(), handler)
    assert client.generate_json("prompt") == {"priority": "high"}
    assert seen["url"].endswith("/v1beta/models/test-model:generateContent")
    assert seen["key"] == "test-key"
    client._http.close()


def test_generate_json_rejects_unparseable_model_text(gemini):
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            {"candidates": [{"content": {"parts": [{"text": "not json"}]}}]}
        )

    client = with_transport(gemini, handler)
    with pytest.raises(ai.AIServiceError, match="invalid JSON"):
        client.generate_json("prompt")


def test_generate_json_wraps_http_errors(gemini):
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            {"error": {"message": "API key not valid. Pass a valid API key."}},
            status_code=400,
        )

    client = with_transport(gemini, handler)
    with pytest.raises(ai.AIServiceError, match="400.*API key not valid"):
        client.generate_json("prompt")


def test_embed_sends_task_type_and_dimensions(gemini):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return json_response({"embedding": {"values": [0.1, 0.2, 0.3]}})

    client = with_transport(gemini, handler)
    assert client.embed("hello", "RETRIEVAL_QUERY") == [0.1, 0.2, 0.3]
    assert seen["body"]["taskType"] == "RETRIEVAL_QUERY"
    assert seen["body"]["outputDimensionality"] == 3


def test_embed_rejects_wrong_vector_size(gemini):
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response({"embedding": {"values": [0.1, 0.2]}})

    client = with_transport(gemini, handler)
    with pytest.raises(ai.AIServiceError, match="unexpected embedding size"):
        client.embed("hello", "RETRIEVAL_DOCUMENT")


def test_embed_rejects_missing_values(gemini):
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response({"embedding": {}})

    client = with_transport(gemini, handler)
    with pytest.raises(ai.AIServiceError, match="no embedding"):
        client.embed("hello", "RETRIEVAL_DOCUMENT")


def test_empty_api_key_is_reported(monkeypatch):
    settings = SimpleNamespace(gemini_api_key="")
    monkeypatch.setattr(ai, "get_settings", lambda: settings)
    ai.get_gemini_client.cache_clear()
    try:
        with pytest.raises(ai.AIServiceError, match="GEMINI_API_KEY"):
            ai.get_gemini_client()
    finally:
        ai.get_gemini_client.cache_clear()


def test_non_object_response_is_rejected(gemini):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=["unexpected"])

    client = with_transport(gemini, handler)
    with pytest.raises(ai.AIServiceError, match="unexpected response"):
        client.generate_json("prompt")


def test_unparseable_response_body_is_rejected(gemini):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not json")

    client = with_transport(gemini, handler)
    with pytest.raises(ai.AIServiceError, match="invalid JSON"):
        client.generate_json("prompt")
