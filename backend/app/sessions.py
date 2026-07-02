"""Per-visitor session tracking.

Each visitor is keyed by an opaque, unguessable token in an HttpOnly
cookie that the backend sets on first contact. There is no login. The
token names that session's isolated document store (see app.rag.store).

We keep a small in-memory registry of last-activity times. A background
sweep clears any session idle past the configured TTL, dropping its
collection. On startup we reconcile the registry with the collections
already on disk so a restart does not orphan or wipe active visitors.
"""

import asyncio
import re
import time
import uuid

from fastapi import Request, Response

from app import limits
from app.config import settings
from app.rag import store

# A valid token is exactly what we mint: 32 lowercase hex characters. We
# validate before trusting a cookie so a hand-crafted value can never
# steer the collection name we build from it.
_TOKEN_RE = re.compile(r"\A[0-9a-f]{32}\Z")

# session_id -> last-activity timestamp (monotonic seconds).
_last_active: dict[str, float] = {}

# session_id -> recent chat exchanges, oldest first. Each exchange is the
# user's question and the answer we gave. Bounded per session and dropped
# whenever the session is, so history never outlives the documents it was
# grounded in.
_history: dict[str, list[dict[str, str]]] = {}


def _valid(token: str | None) -> bool:
    return bool(token) and bool(_TOKEN_RE.match(token))


def touch(session_id: str) -> None:
    _last_active[session_id] = time.monotonic()


def append_exchange(session_id: str, question: str, answer: str) -> None:
    """Record a completed question and answer, keeping only the most recent
    exchanges so the history stays small and the rewrite prompt cheap."""
    exchanges = _history.setdefault(session_id, [])
    exchanges.append({"user": question, "assistant": answer})
    excess = len(exchanges) - settings.history_max_exchanges
    if excess > 0:
        del exchanges[:excess]


def get_history(session_id: str) -> list[dict[str, str]]:
    """Return this session's recent exchanges, oldest first. A copy, so the
    caller cannot mutate the stored history."""
    return list(_history.get(session_id, []))


def clear_history(session_id: str) -> None:
    """Forget a session's conversation without touching its documents. Used
    by the demo reset, which clears the documents separately."""
    _history.pop(session_id, None)


def _drop(session_id: str) -> None:
    _last_active.pop(session_id, None)
    _history.pop(session_id, None)
    limits.forget(session_id)
    store.drop_session(session_id)


def _enforce_cap() -> None:
    """Keep the number of live sessions under the cap by evicting the
    least recently active. Bounds disk and memory on a public endpoint."""
    while len(_last_active) >= settings.max_sessions:
        oldest = min(_last_active, key=_last_active.__getitem__)
        _drop(oldest)


def _new_token() -> str:
    _enforce_cap()
    token = uuid.uuid4().hex
    touch(token)
    return token


def get_session(request: Request, response: Response) -> str:
    """FastAPI dependency. Resolve the caller's session from the cookie,
    minting and setting one when absent or malformed, and record activity.
    Returned to every route so it can scope the store to this visitor."""
    token = request.cookies.get(settings.cookie_name)
    if _valid(token):
        touch(token)
        return token
    token = _new_token()
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.cookie_max_age_seconds,
        httponly=True,
        samesite=settings.cookie_samesite,
        secure=settings.cookie_secure,
        path="/",
    )
    return token


def sweep_once() -> int:
    """Drop every session idle longer than the TTL. Returns how many were
    cleared."""
    cutoff = time.monotonic() - settings.session_ttl_seconds
    expired = [sid for sid, seen in _last_active.items() if seen < cutoff]
    for session_id in expired:
        _drop(session_id)
    return len(expired)


def reconcile() -> None:
    """Adopt collections already on disk into the registry with a fresh
    activity window, so a restart neither wipes nor permanently orphans an
    active visitor's documents."""
    now = time.monotonic()
    for session_id in store.list_sessions():
        _last_active.setdefault(session_id, now)


async def sweep_loop() -> None:
    """Run the inactivity sweep forever on a fixed interval."""
    while True:
        await asyncio.sleep(settings.session_sweep_seconds)
        sweep_once()
