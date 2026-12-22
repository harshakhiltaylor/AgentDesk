"""
security.py
-----------
Request limits and admin access for the API.
"""
import hmac
import os
import threading
import time
from collections import deque

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


class RateLimiter:
    """Sliding window, kept in memory. Correct for one server process, which is how we deploy."""

    def __init__(self, limit: int, window_seconds: float, clock=time.monotonic):
        self.limit, self.window, self._clock = limit, window_seconds, clock
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def allow(self, key: str = "all") -> bool:
        now = self._clock()
        with self._lock:
            if len(self._hits) > 10_000:
                self._hits = {k: h for k, h in self._hits.items() if h and h[-1] > now - self.window}
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_address(request: Request) -> str:
    """
    The visitor's address. Behind our proxy it is the last X-Forwarded-For entry:
    the proxy adds that one, while earlier entries can be faked by the visitor.
    """
    if os.getenv("BEHIND_PROXY") == "true":
        forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
        if last := forwarded.rsplit(",", 1)[-1].strip():
            return last
    return request.client.host if request.client else "unknown"


def require_admin(
        given: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))) -> None:
    """Require `Authorization: Bearer <ADMIN_TOKEN>`. Closed when no token is configured."""
    expected = os.getenv("ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(403, "Admin access is off. Set ADMIN_TOKEN to use this.")
    if not given or not hmac.compare_digest(given.credentials.encode(), expected.encode()):
        raise HTTPException(401, "Invalid admin token")


class BodySizeLimit:
    """Refuse large request bodies, and bodies that do not declare their size."""

    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            size = headers.get(b"content-length", b"")
            problem = None
            if b"transfer-encoding" in headers:
                problem = (411, "The request must declare its size")
            elif size and (not size.isdigit() or int(size) > self.max_bytes):
                problem = (413, "The request is too large")
            if problem:
                return await JSONResponse({"error": problem[1]}, problem[0])(scope, receive, send)
        await self.app(scope, receive, send)
