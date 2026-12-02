import json
import socket
from collections.abc import Iterable
from functools import lru_cache

import httpcore
import httpx
from httpcore import SOCKET_OPTION

from .config import get_settings

# ✅ IPv4Backend is active (confirmed via pool _network_backend).
# Google's Gemini API enforces a geographic egress check (FAILED_PRECONDITION /
# "User location is not supported for the API use", HTTP 400). Datacenter / IPv6
# paths have been misclassified by Google's geolocation; forcing IPv4 sockets
# removes that variable from the path.
#
# If triage still returns 502 after this fix, check:
#   curl -4 ipinfo.io/country   vs   curl -6 ipinfo.io/country
# If IPv6 returns a non‑US/CA country while IPv4 is US/CA → fix is effective,
#   just re‑deploy. If both are US‑based → Google re‑classified the IPv4 range
#   and a Render region/host change is required (Batch A expansion).
BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class AIServiceError(Exception):
    """Gemini was unreachable, rejected the request, or returned unusable data."""


class IPv4Backend(httpcore.SyncBackend):
    """Sync connection backend that resolves Gemini hosts over IPv4 only.

    Google rejects calls whose egress address geolocation is not on its
    supported list (HTTP 400 "User location is not supported for the API
    use"). Datacenter ranges — e.g. the IPv6 paths some hosts use — have
    been observed to get misclassified, which breaks triage entirely. Forcing
    an IPv4 socket removes that variable from the path.
    """

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[SOCKET_OPTION] | None = None,
    ) -> httpcore.NetworkStream:
        source = None if local_address is None else (local_address, 0)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if timeout is not None:
                sock.settimeout(timeout)
            if source is not None:
                sock.bind(source)
            sock.connect((host, port))
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            for option in socket_options or []:
                sock.setsockopt(*option)
            return httpcore._backends.sync.SyncStream(sock)
        except TimeoutError:
            sock.close()
            raise httpcore.ConnectTimeout(f"Connection to {host}:{port} timed out")
        except OSError as exc:
            sock.close()
            raise httpcore.ConnectError(f"Connection to {host}:{port} failed: {exc}")
        except Exception:
            sock.close()
            raise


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
        limits = httpx.Limits(
            max_connections=10, max_keepalive_connections=5, keepalive_expiry=300.0
        )
        transport = httpx.HTTPTransport(limits=limits)
        transport._pool = httpcore.ConnectionPool(
            ssl_context=transport._pool._ssl_context,
            network_backend=IPv4Backend(),
        )
        self._http = httpx.Client(transport=transport, timeout=30.0)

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
