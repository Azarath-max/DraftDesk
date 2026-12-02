import json
from functools import lru_cache

import httpx

from .config import get_settings

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class AIServiceError(Exception):
    """Gemini was unreachable, rejected the request, or returned unusable data."""


class GeminiClient:
    """Thin REST client for the two Gemini features DraftDesk needs."""

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.gemini_api_key:
            raise AIServiceError("GEMINI_API_KEY is not set")
        self._key = settings.gemini_api_key
        self._model = settings.gemini_model
        self._embedding_model = settings.gemini_embedding_model
        self._dimensions = settings.embedding_dimensions
        self._http = httpx.Client(timeout=30.0)

    def generate_json(self, prompt: str) -> dict[str, object]:
        """Ask for structured JSON; responseMimeType keeps Gemini in JSON mode."""
        response = self._http.post(
            f"{BASE_URL}/{self._model}:generateContent",
            headers={"x-goog-api-key": self._key},
            json={
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "temperature": 0.1,
                },
            },
        )
        data = self._parse(response)
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)  # type: ignore[no-any-return]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise AIServiceError("Gemini returned invalid JSON") from exc

    def embed(self, text: str, task_type: str) -> list[float]:
        """Embed a document or a query with the matching task type."""
        response = self._http.post(
            f"{BASE_URL}/{self._embedding_model}:embedContent",
            headers={"x-goog-api-key": self._key},
            json={
                "model": f"models/{self._embedding_model}",
                "content": {"parts": [{"text": text}]},
                "taskType": task_type,
                "outputDimensionality": self._dimensions,
            },
        )
        data = self._parse(response)
        try:
            values = data["embedding"]["values"]
        except (KeyError, TypeError) as exc:
            raise AIServiceError("Gemini returned no embedding") from exc
        if len(values) != self._dimensions:
            raise AIServiceError("Gemini returned an unexpected embedding size")
        return values

    @staticmethod
    def _parse(response: httpx.Response) -> dict[str, object]:
        if response.is_error:
            # Surface the vendor's message (without the request key) so 502s
            # are actionable from logs instead of just a status code.
            detail = ""
            try:
                payload = response.json()
                if isinstance(payload, dict):
                    error = payload.get("error")
                    if isinstance(error, dict):
                        detail = str(error.get("message", ""))[:180]
            except ValueError:
                detail = ""
            suffix = f": {detail}" if detail else ""
            raise AIServiceError(
                f"Gemini request failed ({response.status_code}){suffix}"
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise AIServiceError("Gemini returned invalid JSON") from exc
        if not isinstance(body, dict):
            raise AIServiceError("Gemini returned an unexpected response")
        return body


def build_triage_prompt(message: str, excerpts: str) -> str:
    """Tell Gemini exactly what to return and what it may cite."""
    return (
        "You are a customer support triage assistant. "
        "Return ONLY a JSON object with these keys: "
        "priority (one of low, medium, high, urgent), category (short label), "
        "sentiment (short label), draft_reply (polite reply you would send), "
        "source_ids (list of integer knowledge-base IDs you actually used).\n"
        "Rules: cite only IDs listed in the excerpts; do not invent facts; "
        "never say you already did something (no 'I have forwarded' or "
        "'I have refunded'); describe what will happen next instead; "
        "keep the reply under 120 words.\n\n"
        f"Customer message:\n{message}\n\n"
        f"Knowledge-base excerpts:\n{excerpts or '(none available)'}\n"
    )


@lru_cache
def get_gemini_client() -> GeminiClient:
    """One client per process; tests replace this dependency with a fake."""
    return GeminiClient()
