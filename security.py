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
from functools import wraps

from flask import jsonify, request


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


def admin_only(view):
    """Require `Authorization: Bearer <ADMIN_TOKEN>`. Closed when no token is configured."""
    @wraps(view)
    def check(*args, **kwargs):
        expected = os.getenv("ADMIN_TOKEN", "")
        if not expected:
            return jsonify({"error": "Admin access is off. Set ADMIN_TOKEN to use this."}), 403
        given = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if not hmac.compare_digest(given.encode(), expected.encode()):
            return jsonify({"error": "Invalid admin token"}), 401
        return view(*args, **kwargs)
    return check
