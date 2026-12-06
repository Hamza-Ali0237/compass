from types import SimpleNamespace

import pytest

from app import limits
from app.limits import SlidingWindowLimiter


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(limits, "time", SimpleNamespace(monotonic=lambda: now[0]))
    return now


def test_allows_up_to_the_limit_then_blocks(clock):
    lim = SlidingWindowLimiter(3, 60)
    assert [lim.check("k") for _ in range(3)] == [None, None, None]
    assert lim.check("k") is not None


def test_retry_after_is_seconds_until_oldest_leaves(clock):
    lim = SlidingWindowLimiter(1, 60)
    lim.check("k")
    clock[0] += 20
    assert lim.check("k") == pytest.approx(40)


def test_window_expiry_frees_slots(clock):
    lim = SlidingWindowLimiter(1, 60)
    lim.check("k")
    clock[0] += 61
    assert lim.check("k") is None


def test_keys_are_independent(clock):
    lim = SlidingWindowLimiter(1, 60)
    lim.check("a")
    assert lim.check("b") is None


def test_blocked_attempts_are_not_recorded(clock):
    lim = SlidingWindowLimiter(1, 60)
    lim.check("k")
    for _ in range(5):
        lim.check("k")
    clock[0] += 61
    assert lim.check("k") is None


def test_zero_limit_always_blocks_with_at_least_one_second(clock):
    assert SlidingWindowLimiter(0, 60).check("k") >= 1.0


def test_forget_clears_session_state(clock):
    lim = SlidingWindowLimiter(1, 60)
    lim.check("k")
    lim.forget("k")
    assert lim.check("k") is None
