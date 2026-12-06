import logging
from typing import Any

from fastapi import Request

logger = logging.getLogger("draftdesk.security")


def client_ip(request: Request) -> str:
    """Return the TCP peer address.

    We deliberately do not read ``X-Forwarded-For`` here: a client can send any
    value unless a trusted proxy rewrites the header. Behind Render, configure
    uvicorn's ``FORWARDED_ALLOW_IPS`` so the proxy middleware replaces
    ``request.client`` with the real peer; see ``docs/RENDER_DEPLOY.md``.
    """
    return request.client.host if request.client else "unknown"


def _safe(value: Any) -> str:
    """Keep one event on one line and bound its length."""
    text = str(value).replace("\r", " ").replace("\n", " ")
    return text[:200]


def log_event(
    event: str,
    request: Request | None = None,
    *,
    level: int = logging.INFO,
    **fields: Any,
) -> None:
    """Emit one structured security event.

    Callers must never pass passwords, tokens, document bodies, or secrets.
    Request metadata (client IP, request id) is added automatically.
    """
    if request is not None:
        fields.setdefault("ip", client_ip(request))
        fields.setdefault("request_id", getattr(request.state, "request_id", "-"))

    details = " ".join(f"{key}={_safe(value)}" for key, value in fields.items())
    logger.log(level, "event=%s %s", event, details)
