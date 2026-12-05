"""Pacing, quota and resume logic for eval/run_e2e.py, with fake responses.
No Groq, no models, no real waiting."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

EVAL = Path(__file__).resolve().parents[1] / "eval"
sys.path.insert(0, str(EVAL))

from e2e_support import (  # noqa: E402
    DAILY_WAIT_LIMIT_SECONDS,
    QuotaExhausted,
    RatePacer,
    load_resume,
    parse_duration,
    remaining_questions,
    save_run,
)


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.slept: list[float] = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def pacer(clock, **kw):
    return RatePacer(clock=clock, sleep=clock.sleep, say=lambda _m: None, **kw)


def headers(tokens, reset="10s", requests="1000"):
    return {
        "x-ratelimit-remaining-tokens": str(tokens),
        "x-ratelimit-reset-tokens": reset,
        "x-ratelimit-remaining-requests": requests,
        "x-ratelimit-reset-requests": "1m",
    }


# --- parsing -------------------------------------------------------------

@pytest.mark.parametrize("text,seconds", [
    ("7.66s", 7.66), ("2m59.56s", 179.56), ("1h2m3s", 3723.0),
    ("450ms", 0.45), ("12", 12.0), ("1.5", 1.5),
])
def test_parse_duration(text, seconds):
    assert parse_duration(text) == pytest.approx(seconds)


@pytest.mark.parametrize("text", [None, "", "soon", "5x", "1m foo"])
def test_parse_duration_rejects_junk(text):
    assert parse_duration(text) is None


# --- header-driven pacing -----------------------------------------------

def test_no_wait_when_the_minute_budget_has_room():
    clock = Clock()
    p = pacer(clock)
    p.update(headers(tokens=5000))
    p.before_call()
    assert clock.slept == []


def test_waits_for_the_reset_when_tokens_run_low():
    clock = Clock()
    p = pacer(clock)
    p.record(3000)  # next call is expected to need about 3600
    p.update(headers(tokens=500, reset="12s"))
    p.before_call()
    assert sum(clock.slept) == pytest.approx(12.5)


def test_the_estimate_follows_what_calls_really_used():
    clock = Clock()
    p = pacer(clock)
    p.record(6000)
    p.update(headers(tokens=5000, reset="8s"))  # fine for 3000, not for 7200
    p.before_call()
    assert sum(clock.slept) == pytest.approx(8.5)


def test_zero_requests_left_today_stops_the_run():
    clock = Clock()
    p = pacer(clock)
    p.update(headers(tokens=9000, requests="0"))
    with pytest.raises(QuotaExhausted, match="today"):
        p.before_call()


def test_header_names_are_case_insensitive():
    clock = Clock()
    p = pacer(clock)
    p.update({k.title(): v for k, v in headers(tokens=100, reset="5s").items()})
    p.record(2000)
    p.before_call()
    assert clock.slept


# --- 429 handling ---------------------------------------------------------

def test_a_short_retry_after_is_slept_out():
    clock = Clock()
    p = pacer(clock)
    p.on_rate_limited(7)
    assert clock.slept == [8]


def test_a_long_retry_after_is_a_daily_quota_and_stops():
    p = pacer(Clock())
    with pytest.raises(QuotaExhausted, match="daily"):
        p.on_rate_limited(DAILY_WAIT_LIMIT_SECONDS + 1)


def test_a_missing_retry_after_gets_a_default_wait():
    clock = Clock()
    pacer(clock).on_rate_limited(None)
    assert clock.slept == [21.0]


# --- fallback and manual caps ----------------------------------------------

def test_manual_caps_apply_even_when_headers_exist():
    clock = Clock()
    p = pacer(clock, tpm=3000, rpm=10)
    p.update(headers(tokens=99999))
    p.record(2800)
    p.before_call()  # 2800 used + 3360 estimated > 3000, so it must wait
    assert clock.slept


def test_without_headers_the_fallback_window_still_paces():
    clock = Clock()
    p = pacer(clock)
    for _ in range(3):
        p.record(2500)
    p.before_call()  # 7500 in the window, over the 6000 fallback
    assert clock.slept
    assert not p.headers_seen


def test_request_cap_is_respected():
    clock = Clock()
    p = pacer(clock, tpm=10**9, rpm=2)
    p.record(10)
    p.record(10)
    p.before_call()
    assert clock.slept


# --- resume -----------------------------------------------------------------

META = {"model": "m", "threshold": 0.33, "cap": 2, "top_k": 8, "subset": "core"}
QUESTIONS = [{"id": f"Q{i}"} for i in range(5)]


def test_resume_skips_saved_ids(tmp_path):
    path = tmp_path / "r.json"
    rows = [{"id": "Q0"}, {"id": "Q1"}, {"id": "Q3"}]
    save_run(path, META, rows)
    saved = load_resume(path, META)
    todo = remaining_questions(QUESTIONS, saved)
    assert [q["id"] for q in todo] == ["Q2", "Q4"]


def test_resume_with_no_file_starts_from_nothing(tmp_path):
    assert load_resume(tmp_path / "missing.json", META) == []


def test_resume_refuses_a_different_threshold(tmp_path):
    path = tmp_path / "r.json"
    save_run(path, META, [{"id": "Q0"}])
    with pytest.raises(ValueError, match="threshold"):
        load_resume(path, {**META, "threshold": 0.7})


def test_resume_refuses_a_different_subset(tmp_path):
    path = tmp_path / "r.json"
    save_run(path, META, [{"id": "Q0"}])
    with pytest.raises(ValueError, match="subset"):
        load_resume(path, {**META, "subset": "all"})


def test_save_run_is_valid_json_with_meta_and_rows(tmp_path):
    path = tmp_path / "r.json"
    save_run(path, META, [{"id": "Q0"}], {"complete": False})
    data = json.loads(path.read_text())
    assert data["meta"] == META and data["rows"] == [{"id": "Q0"}]
    assert data["summary"] == {"complete": False}


# --- the wiring in run_e2e: spy reads headers, ask backs off ----------------

def test_spy_feeds_headers_and_usage_to_the_pacer(monkeypatch):
    import run_e2e

    raw = SimpleNamespace(
        headers=headers(tokens=4200, reset="3s"),
        parse=lambda: SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=900, completion_tokens=100)
        ),
    )
    fake = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                with_raw_response=SimpleNamespace(create=lambda **kw: raw)
            )
        )
    )
    clock = Clock()
    monkeypatch.setattr(run_e2e, "PACER", pacer(clock))
    monkeypatch.setattr(run_e2e, "_real_client", lambda: fake)
    monkeypatch.setattr(run_e2e, "USAGE", [])
    monkeypatch.setattr(run_e2e, "_logged_headers", True)

    run_e2e._spy_client().chat.completions.create(model="m", messages=[])

    assert run_e2e.PACER.remaining_tokens == 4200
    assert run_e2e.USAGE == [{"prompt": 900, "completion": 100}]
    assert run_e2e.PACER.estimate == 1200


def test_ask_sleeps_out_a_429_then_succeeds(monkeypatch):
    import run_e2e

    clock = Clock()
    monkeypatch.setattr(run_e2e, "PACER", pacer(clock))
    monkeypatch.setattr(run_e2e, "USAGE", [])
    replies = iter([
        SimpleNamespace(status_code=429, headers={"retry-after": "5"}, json=lambda: {}),
        SimpleNamespace(status_code=200, headers={}, json=lambda: {"answer": "ok"}),
    ])
    client = SimpleNamespace(post=lambda *a, **k: next(replies))
    body, _seconds, used = run_e2e.ask(client, "q")
    assert body == {"answer": "ok"} and clock.slept == [6.0] and used["calls"] == 0


def test_ask_stops_cleanly_on_a_daily_quota_429(monkeypatch):
    import run_e2e

    monkeypatch.setattr(run_e2e, "PACER", pacer(Clock()))
    monkeypatch.setattr(run_e2e, "USAGE", [])
    reply = SimpleNamespace(status_code=429, headers={"retry-after": "7200"}, json=lambda: {})
    client = SimpleNamespace(post=lambda *a, **k: reply)
    with pytest.raises(QuotaExhausted):
        run_e2e.ask(client, "q")


def test_pacer_totals_the_time_it_spends_waiting():
    clock = Clock()
    p = pacer(clock)
    p.record(3000)
    p.update(headers(tokens=100, reset="10s"))
    p.before_call()
    p.on_rate_limited(4)
    assert p.slept == pytest.approx(10.5 + 5)
