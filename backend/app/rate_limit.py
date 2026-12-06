import logging
import math
import threading
import time
from collections.abc import Callable

from fastapi import HTTPException, Request, status

from .security_log import log_event

# Do not let a hostile client grow the counter dict without bound. Once the
# table passes this size we drop expired windows during the next hit.
_PRUNE_THRESHOLD = 10_000


class RateLimiter:
    """Tiny fixed-window counter held in process memory.

    This is intentionally small: it stops bursts (password guessing, webhook
    floods) on a single instance without adding Redis. Counters reset on
    deploy and are not shared across replicas; see docs/security/05.
    """

    def __init__(
        self,
        limit: int,
        window_seconds: int,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._counters: dict[str, tuple[int, float]] = {}

    def hit(self, key: str) -> tuple[bool, int]:
        """Count one attempt and return ``(allowed, retry_after_seconds)``."""
        now = self._clock()
        with self._lock:
            if len(self._counters) > _PRUNE_THRESHOLD:
                self._counters = {
                    item: (count, reset_at)
                    for item, (count, reset_at) in self._counters.items()
                    if reset_at > now
                }

            count, reset_at = self._counters.get(
                key, (0, now + self.window_seconds)
            )
            if reset_at <= now:
                count, reset_at = 0, now + self.window_seconds

            count += 1
            self._counters[key] = (count, reset_at)
            retry_after = max(1, math.ceil(reset_at - now))

        return count <= self.limit, retry_after

    def reset(self) -> None:
        """Drop all counters (tests and emergency operator use)."""
        with self._lock:
            self._counters.clear()


# Limits are constants on purpose: they are a safety baseline, not per-tenant
# policy. Tune them here if traffic patterns change.
login_ip_limiter = RateLimiter(limit=20, window_seconds=60)
login_email_limiter = RateLimiter(limit=5, window_seconds=60)
register_ip_limiter = RateLimiter(limit=10, window_seconds=300)
inbound_ip_limiter = RateLimiter(limit=60, window_seconds=60)

_LIMITERS = (
    login_ip_limiter,
    login_email_limiter,
    register_ip_limiter,
    inbound_ip_limiter,
)


def reset_all_limiters() -> None:
    """Test helper: start each test with empty counters."""
    for limiter in _LIMITERS:
        limiter.reset()


def enforce(
    limiter: RateLimiter,
    key: str,
    *,
    scope: str,
    request: Request | None = None,
) -> None:
    """Raise 429 (with Retry-After) when ``key`` exceeds ``limiter``."""
    allowed, retry_after = limiter.hit(key)
    if allowed:
        return

    log_event(
        "rate_limit.exceeded",
        request,
        level=logging.WARNING,
        scope=scope,
        key=key,
        retry_after=retry_after,
    )
    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many requests. Please try again later.",
        headers={"Retry-After": str(retry_after)},
    )
