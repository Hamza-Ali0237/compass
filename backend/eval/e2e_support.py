"""Pacing and resume logic for run_e2e.py, kept free of app imports so it can
be tested with fake responses (backend/tests/test_e2e_support.py).

Pacing reads the rate-limit headers Groq sends on every response:

    x-ratelimit-remaining-tokens    tokens left in the current minute
    x-ratelimit-reset-tokens        time until that minute budget refills
    x-ratelimit-remaining-requests  requests left today
    x-ratelimit-reset-requests      time until the daily budget refills

The names are from Groq's documentation. If a response carries none of them,
we say so once and fall back to a conservative sliding window, so a header
change cannot silently turn pacing off.
"""

import json
import re
import time
from collections import deque
from collections.abc import Callable, Mapping
from pathlib import Path

# A 429 asking us to wait longer than this is a daily quota, not a per-minute
# one: stop and resume later instead of sleeping for hours.
DAILY_WAIT_LIMIT_SECONDS = 600
FALLBACK_TPM = 6000
FALLBACK_RPM = 20


class QuotaExhausted(Exception):
    """The daily Groq quota is spent. The run should save and stop."""


_UNIT = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)")
_SECONDS = {"h": 3600.0, "m": 60.0, "s": 1.0, "ms": 0.001}


def parse_duration(text: str | None) -> float | None:
    """Parse Groq's reset values such as '7.66s', '2m59.56s', '1h2m3s'. A bare
    number is read as seconds. Returns None when it cannot be read."""
    if not text:
        return None
    text = text.strip()
    try:
        return float(text)
    except ValueError:
        pass
    parts = _UNIT.findall(text)
    if not parts or "".join(n + u for n, u in parts) != text:
        return None
    return sum(float(n) * _SECONDS[u] for n, u in parts)


class RatePacer:
    def __init__(
        self,
        tpm: int | None = None,
        rpm: int | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        say: Callable[[str], None] = print,
    ) -> None:
        self.manual = tpm is not None or rpm is not None
        self.tpm = tpm if tpm is not None else FALLBACK_TPM
        self.rpm = rpm if rpm is not None else FALLBACK_RPM
        self.say = say
        self.clock = clock
        self._sleep = sleep
        self.slept = 0.0  # total seconds this pacer has spent waiting
        self.estimate = 3000  # tokens one call is expected to need
        self.remaining_tokens: int | None = None
        self.tokens_reset_at = 0.0
        self.remaining_requests: int | None = None
        self.headers_seen = False
        self._warned = False
        self._window: deque[tuple[float, int]] = deque()

    def sleep(self, seconds: float) -> None:
        self.slept += seconds
        self._sleep(seconds)

    # -- reading responses ----------------------------------------------
    def update(self, headers: Mapping[str, str] | None) -> None:
        h = {k.lower(): v for k, v in (headers or {}).items()}
        tokens = h.get("x-ratelimit-remaining-tokens")
        requests = h.get("x-ratelimit-remaining-requests")
        if tokens is None and requests is None:
            return
        self.headers_seen = True
        now = self.clock()
        if tokens is not None and tokens.isdigit():
            self.remaining_tokens = int(tokens)
            wait = parse_duration(h.get("x-ratelimit-reset-tokens"))
            self.tokens_reset_at = now + (wait if wait is not None else 60.0)
        if requests is not None and requests.isdigit():
            self.remaining_requests = int(requests)

    def record(self, tokens: int) -> None:
        """Note the tokens a call actually used, for the next estimate and for
        the fallback window."""
        if tokens <= 0:
            return
        self.estimate = max(1000, int(tokens * 1.2))
        self._window.append((self.clock(), tokens))

    # -- before a call ----------------------------------------------------
    def before_call(self) -> None:
        if self.remaining_requests == 0:
            raise QuotaExhausted(
                "Groq reports no requests left today (x-ratelimit-remaining-requests is 0)."
            )
        if (
            self.remaining_tokens is not None
            and self.remaining_tokens < self.estimate
        ):
            wait = max(0.0, self.tokens_reset_at - self.clock()) + 0.5
            self.say(f"  pacing: {self.remaining_tokens} tokens left this minute, waiting {wait:.0f}s")
            self.sleep(wait)
            self.remaining_tokens = None  # budget refilled; unknown until the next response
        if self.manual or not self.headers_seen:
            self._fallback_wait()

    def _fallback_wait(self) -> None:
        # Only the first call can run without headers; if they never arrive we
        # pace conservatively and say why.
        if not self.manual and self.headers_seen:
            return
        if not self.manual and self._window and not self._warned:
            self._warned = True
            self.say(
                "  note: no Groq rate-limit headers seen; pacing with the "
                f"fallback of {self.tpm} tokens and {self.rpm} requests a minute."
            )
        while True:
            cutoff = self.clock() - 60
            while self._window and self._window[0][0] <= cutoff:
                self._window.popleft()
            used = sum(t for _, t in self._window)
            # An empty window always proceeds: a single call bigger than the
            # cap could otherwise never run.
            if not self._window or (
                len(self._window) < self.rpm and used + self.estimate <= self.tpm
            ):
                return
            self.sleep(2)

    # -- after a 429 ------------------------------------------------------
    def on_rate_limited(self, retry_after: float | None) -> None:
        """Sleep out a per-minute limit, or raise QuotaExhausted for a daily one."""
        wait = retry_after if retry_after is not None else 20.0
        if wait > DAILY_WAIT_LIMIT_SECONDS:
            raise QuotaExhausted(
                f"Groq asked us to wait {wait / 60:.0f} minutes, which means a daily limit."
            )
        self.say(f"  rate limited, waiting {wait + 1:.0f}s")
        self.sleep(wait + 1)
        self.remaining_tokens = None


# -- resume ----------------------------------------------------------------

def save_run(path: Path, meta: dict, rows: list[dict], summary: dict | None = None) -> None:
    """Write the run so far. Written after every question, so a stopped run
    loses at most the question in flight."""
    path.write_text(json.dumps({"meta": meta, "summary": summary, "rows": rows}, indent=2))


def load_resume(path: Path, meta: dict) -> list[dict]:
    """Rows already saved for this tag. Refuses to continue a run made with a
    different threshold, cap, top_k, model or subset, since mixing them would
    make the results meaningless."""
    if not path.exists():
        return []
    saved = json.loads(path.read_text())
    old = saved.get("meta", {})
    changed = {k: (old.get(k), v) for k, v in meta.items() if old.get(k) != v}
    if changed:
        detail = ", ".join(f"{k}: saved {a!r}, now {b!r}" for k, (a, b) in changed.items())
        raise ValueError(f"Cannot resume {path.name}: settings differ ({detail}).")
    return saved.get("rows", [])


def remaining_questions(questions: list[dict], rows: list[dict]) -> list[dict]:
    done = {r["id"] for r in rows}
    return [q for q in questions if q["id"] not in done]


# -- small statistics shared by the rescoring script -----------------------

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    import math

    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def fmt_rate(k: int, n: int) -> str:
    if n == 0:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({k / n * 100:.0f}%, {lo * 100:.0f}-{hi * 100:.0f}%)"
