"""Lightweight in-memory sliding-window rate limiter for upload & generation endpoints."""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """Thread-safe per-client sliding-window rate limiter."""

    def __init__(self, max_requests: int = 60, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait briefly before retrying.",
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


upload_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60.0)
bridge_job_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60.0)


def _trusted_proxy_hosts() -> set[str]:
    """Peers allowed to declare the real client IP through X-Forwarded-For."""
    return {
        host.strip()
        for host in os.getenv("TRUSTED_PROXY_HOSTS", "").split(",")
        if host.strip()
    }


def _client_key(request: Request) -> str:
    """Identify the caller by socket peer; only a configured proxy may set X-Forwarded-For."""
    peer = request.client.host if request.client else "unknown"
    if peer in _trusted_proxy_hosts():
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        if forwarded:
            return forwarded
    return peer


def rate_limit_uploads(request: Request) -> None:
    """FastAPI dependency enforcing upload rate limit per client IP."""
    upload_rate_limiter.check(_client_key(request))


def rate_limit_bridge_jobs(request: Request) -> None:
    """FastAPI dependency enforcing Bridge generation rate limit per client IP."""
    bridge_job_rate_limiter.check(_client_key(request))
