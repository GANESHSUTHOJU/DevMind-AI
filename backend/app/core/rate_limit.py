from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter with per-key cleanup."""

    def __init__(self, max_requests: int = 20, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        async with self._lock:
            dq = self._hits[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please retry later.",
                )
            dq.append(now)

    def reset(self) -> None:
        self._hits.clear()


auth_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
api_rate_limiter = SlidingWindowRateLimiter(max_requests=300, window_seconds=60)


def client_key_from_request(request: Request, scope: str = "api") -> str:
    ip = request.client.host if request.client else "unknown"
    return f"{scope}:{ip}"
