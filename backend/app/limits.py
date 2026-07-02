"""Abuse protection for the public demo.

Compass runs as an unauthenticated public demo, so a single visitor or a
script can otherwise drive unbounded uploads, questions, and Groq calls.
We keep small in-memory sliding-window counters, the same shape and
lifetime as the session activity registry, since the demo is a single
uvicorn process. Two things are bounded: what any one session can do
(per-session upload and ask windows) and total question volume across all
sessions (a global ceiling that caps Groq usage no matter how many
sessions attack it).
"""

import time
from collections import defaultdict, deque
from threading import Lock

from app.config import settings

# Single key for the process-wide ceiling shared by every session.
_GLOBAL_KEY = "global"


class SlidingWindowLimiter:
    """Allow up to ``max_events`` per key within the trailing
    ``window_seconds``. Timestamps older than the window are pruned on each
    check, so memory stays bounded by recent activity. Safe under the
    threadpool FastAPI runs sync handlers in."""

    def __init__(self, max_events: int, window_seconds: float) -> None:
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str) -> float | None:
        """Record an event for ``key`` and return None when it is under the
        limit. When the limit is reached, record nothing and return the
        seconds until the oldest event leaves the window, for Retry-After."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= self.max_events:
                # events can be empty when the limit is configured to 0
                # (always blocked); fall back to the full window then.
                oldest = events[0] if events else now
                return max(self.window_seconds - (now - oldest), 1.0)
            events.append(now)
            return None

    def forget(self, key: str) -> None:
        """Drop a key's history so limiter state never outlives its
        session. Called when a session is cleared or swept."""
        with self._lock:
            self._events.pop(key, None)


_uploads = SlidingWindowLimiter(
    settings.upload_rate_max, settings.upload_rate_window_seconds
)
_asks = SlidingWindowLimiter(
    settings.ask_rate_max, settings.ask_rate_window_seconds
)
_global_asks = SlidingWindowLimiter(
    settings.global_ask_rate_max, settings.global_ask_window_seconds
)


def check_upload(session_id: str) -> float | None:
    """Per-session upload rate. Returns Retry-After seconds when over."""
    return _uploads.check(session_id)


def check_ask_session(session_id: str) -> float | None:
    """Per-session ask rate. Returns Retry-After seconds when over."""
    return _asks.check(session_id)


def check_global_ask() -> float | None:
    """Process-wide ask ceiling across all sessions, the hard cap on Groq
    usage. Returns Retry-After seconds when over."""
    return _global_asks.check(_GLOBAL_KEY)


def forget(session_id: str) -> None:
    """Forget a session's per-session limiter state. The global ceiling is
    shared and keeps its own window."""
    _uploads.forget(session_id)
    _asks.forget(session_id)
