import logging
import re
import time
import uuid

logger = logging.getLogger("draftdesk.access")

# Echo a client-provided id only if it is short and safe for logs.
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class RequestContextMiddleware:
    """Pure-ASGI middleware: one request id per request, echoed and logged.

    The id makes a user-reported failure findable in the logs without shipping
    a tracing stack. Invalid or oversized ids are replaced, never trusted.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        request_id = incoming if REQUEST_ID_PATTERN.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id

        started = time.perf_counter()
        status_code = 500

        async def send_with_id(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                message = {
                    **message,
                    "headers": [
                        *message.get("headers", []),
                        (b"x-request-id", request_id.encode()),
                    ],
                }
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            logger.exception(
                "request failed method=%s path=%s id=%s",
                scope["method"],
                scope["path"],
                request_id,
            )
            raise
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 1)
            logger.info(
                "%s %s -> %s %sms id=%s",
                scope["method"],
                scope["path"],
                status_code,
                duration_ms,
                request_id,
            )
