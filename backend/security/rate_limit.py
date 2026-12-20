"""Lightweight thread-safe sliding-window rate limiter and upload size guard."""

from __future__ import annotations

import collections
import os
import threading
import time
from typing import Any, Deque, Dict, Optional, Tuple


DEFAULT_API_RPM = 240
DEFAULT_AI_RPM = 15
DEFAULT_AUTH_RPM = 30
DEFAULT_MAX_REQUEST_BYTES = 2 * 1024 * 1024  # 2 MiB


def _env_int(name: str, default: int, *, minimum: int = 1, maximum: int = 100_000) -> int:
    raw = os.environ.get(name, "").strip()
    if raw:
        try:
            return max(minimum, min(maximum, int(raw)))
        except ValueError:
            pass
    return default


def is_rate_limit_enabled() -> bool:
    explicit = os.environ.get("FOLIA_RATE_LIMIT_ENABLED", "").strip().lower()
    if explicit in ("1", "true", "yes", "on"):
        return True
    if explicit in ("0", "false", "no", "off"):
        return False
    return os.environ.get("FOLIA_ENV", "").strip().lower() == "production"


def max_request_bytes() -> int:
    return _env_int("FOLIA_MAX_REQUEST_BYTES", DEFAULT_MAX_REQUEST_BYTES, minimum=64 * 1024, maximum=25 * 1024 * 1024)


class SlidingWindowRateLimiter:
    """Bounded in-memory per-account and per-IP sliding-window rate limiter."""

    def __init__(
        self,
        *,
        enabled: Optional[bool] = None,
        api_rpm: Optional[int] = None,
        ai_rpm: Optional[int] = None,
        auth_rpm: Optional[int] = None,
        window_seconds: float = 60.0,
        max_buckets: int = 5000,
    ) -> None:
        self.enabled = is_rate_limit_enabled() if enabled is None else bool(enabled)
        self.api_rpm = api_rpm if api_rpm is not None else _env_int("FOLIA_RATE_LIMIT_API_RPM", DEFAULT_API_RPM)
        self.ai_rpm = ai_rpm if ai_rpm is not None else _env_int("FOLIA_RATE_LIMIT_AI_RPM", DEFAULT_AI_RPM)
        self.auth_rpm = auth_rpm if auth_rpm is not None else _env_int("FOLIA_RATE_LIMIT_AUTH_RPM", DEFAULT_AUTH_RPM)
        self.window_seconds = float(window_seconds)
        self.max_buckets = max_buckets
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = {}
        self._blocked_total = 0
        self._allowed_total = 0
        self._last_gc = time.monotonic()

    def limit_for_request(self, method: str, path: str) -> Tuple[str, int]:
        if path.startswith("/api/auth/") and method == "POST":
            return "auth", self.auth_rpm
        if method == "POST" and (
            path == "/api/articles"
            or path.endswith(("/run", "/recheck", "/revise", "/refresh", "/editor"))
            or path.startswith(("/api/visibility", "/api/research/search", "/api/research/fetch", "/api/research/answers", "/api/research/query-and-answer"))
        ):
            return "ai", self.ai_rpm
        return "api", self.api_rpm

    def check(self, key: str, category: str, limit: int, *, now_ts: Optional[float] = None) -> Tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        if not self.enabled or limit <= 0:
            return True, 0
        ts = now_ts if now_ts is not None else time.monotonic()
        cutoff = ts - self.window_seconds
        bucket_key = f"{category}:{key}"
        with self._lock:
            if (ts - self._last_gc) > self.window_seconds or len(self._buckets) > self.max_buckets:
                self._gc_locked(cutoff)
                self._last_gc = ts
            dq = self._buckets.get(bucket_key)
            if dq is None:
                dq = collections.deque()
                self._buckets[bucket_key] = dq
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                self._blocked_total += 1
                retry_after = max(1, int(self.window_seconds - (ts - dq[0])) + 1)
                return False, retry_after
            dq.append(ts)
            self._allowed_total += 1
            return True, 0

    def _gc_locked(self, cutoff: float) -> None:
        stale = []
        for k, dq in self._buckets.items():
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                stale.append(k)
        for k in stale:
            self._buckets.pop(k, None)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "enabled": self.enabled,
                "apiRpm": self.api_rpm,
                "aiRpm": self.ai_rpm,
                "authRpm": self.auth_rpm,
                "activeBuckets": len(self._buckets),
                "allowedTotal": self._allowed_total,
                "blockedTotal": self._blocked_total,
            }
