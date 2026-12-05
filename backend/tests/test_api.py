import groq
import httpx

from app import limits
from app.config import settings
from app.limits import SlidingWindowLimiter
from tests.conftest import upload

REQ = httpx.Request("POST", "http://test")


def ask(client, question="remote work approval"):
    return client.post("/ask", json={"question": question})


def slots_used() -> int:
    return len(limits._global_asks._events["global"])


def test_health_shape(client):
    assert client.get("/health").json() == {"status": "ok", "service": "compass-api"}


def test_ask_response_shape_is_unchanged(client, fake_llm):
    upload(client)
    body = ask(client).json()
    assert set(body) == {"answer", "grounded", "citations", "interpreted_question"}
    assert set(body["citations"][0]) == {
        "id", "filename", "page", "section", "snippet", "score"
    }


def test_upload_response_shape_is_unchanged(client):
    body = upload(client).json()
    assert set(body) == {"filename", "pages", "chunks"}


# --- upload validation ---------------------------------------------------

def test_unsupported_type_is_415(client):
    r = client.post("/documents", files={"file": ("virus.exe", b"MZ", "application/x")})
    assert r.status_code == 415


def test_oversized_file_is_413(client, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 0.001)
    r = upload(client, text="x" * 5000)
    assert r.status_code == 413


def test_empty_file_is_400(client):
    r = client.post("/documents", files={"file": ("a.txt", b"", "text/plain")})
    assert r.status_code == 400


def test_file_with_no_extractable_text_is_422(client):
    r = client.post("/documents", files={"file": ("a.txt", b"   \n  ", "text/plain")})
    assert r.status_code == 422


def test_document_cap_is_409(client, monkeypatch):
    monkeypatch.setattr(settings, "max_documents_per_session", 1)
    assert upload(client, "a.md").status_code == 200
    assert upload(client, "b.md").status_code == 409


def test_reupload_at_the_cap_replaces_instead_of_409(client, monkeypatch):
    monkeypatch.setattr(settings, "max_documents_per_session", 1)
    assert upload(client, "a.md").status_code == 200
    assert upload(client, "a.md", "New text.").status_code == 200


def test_sample_set_can_be_reloaded_at_the_cap(client, monkeypatch):
    monkeypatch.setattr(settings, "max_documents_per_session", 3)
    assert client.post("/documents/sample").status_code == 200
    assert client.post("/documents/sample").status_code == 200
    assert len(client.get("/documents").json()) == 3


def test_upload_rate_limit_is_429_with_retry_after(client, monkeypatch):
    monkeypatch.setattr(limits, "_uploads", SlidingWindowLimiter(1, 60))
    assert upload(client, "a.md").status_code == 200
    r = upload(client, "b.md")
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


# --- question validation and per-session pace ----------------------------

def test_empty_question_is_400(client):
    assert ask(client, "   ").status_code == 400


def test_overlong_question_is_413(client, monkeypatch):
    monkeypatch.setattr(settings, "max_question_chars", 10)
    assert ask(client, "x" * 11).status_code == 413


def test_per_session_ask_rate_limit_is_429(client, fake_llm, monkeypatch):
    monkeypatch.setattr(limits, "_asks", SlidingWindowLimiter(1, 60))
    upload(client)
    assert ask(client).status_code == 200
    r = ask(client)
    assert r.status_code == 429 and "retry-after" in r.headers


# --- the global ceiling counts model calls -------------------------------

def test_gate_refusal_costs_no_slot(client, fake_llm):
    upload(client)
    body = ask(client, "quantum entanglement of photons").json()
    assert body["grounded"] is False
    assert slots_used() == 0


def test_first_question_costs_one_slot_and_a_followup_costs_two(client, fake_llm):
    upload(client)
    fake_llm.reply = lambda kw: (
        "remote work approval for contractors"
        if kw["messages"][0]["content"].startswith("You rewrite")
        else "Yes [1]."
    )
    ask(client)
    assert slots_used() == 1
    ask(client, "and for contractors, remote work approval?")
    assert slots_used() == 3


def test_spent_ceiling_is_429(client, fake_llm, monkeypatch):
    monkeypatch.setattr(limits, "_global_asks", SlidingWindowLimiter(1, 60))
    upload(client)
    assert ask(client).status_code == 200
    # The follow-up's rewrite is refused and swallowed; the answer call then
    # hits the ceiling and the request fails with 429.
    r = ask(client)
    assert r.status_code == 429
    assert "busy" in r.json()["detail"]
    assert "retry-after" in r.headers


def test_ceiling_cannot_be_bypassed_by_rotating_cookies(
    client, other_client, fake_llm, monkeypatch
):
    monkeypatch.setattr(limits, "_global_asks", SlidingWindowLimiter(1, 60))
    upload(client)
    upload(other_client)
    assert ask(client).status_code == 200
    assert ask(other_client).status_code == 429


def test_missing_key_is_503_and_spends_no_slot(client):
    upload(client)
    r = ask(client)
    assert r.status_code == 503 and "GROQ_API_KEY" in r.json()["detail"]
    assert slots_used() == 0


# --- Groq failures -------------------------------------------------------

def test_groq_rate_limit_is_429_with_groqs_retry_after(client, fake_llm):
    upload(client)
    resp = httpx.Response(429, request=REQ, headers={"retry-after": "7"})
    fake_llm.error = groq.RateLimitError("limited", response=resp, body=None)
    r = ask(client)
    assert r.status_code == 429
    assert r.headers["retry-after"] == "7"
    assert "rate limiting" in r.json()["detail"]


def test_groq_rate_limit_without_header_still_gets_a_retry_after(client, fake_llm):
    upload(client)
    resp = httpx.Response(429, request=REQ)
    fake_llm.error = groq.RateLimitError("limited", response=resp, body=None)
    assert ask(client).headers["retry-after"] == "30"


def test_groq_unreachable_is_503(client, fake_llm):
    upload(client)
    fake_llm.error = groq.APIConnectionError(request=REQ)
    r = ask(client)
    assert r.status_code == 503 and "language model provider" in r.json()["detail"]


def test_groq_rejecting_our_key_is_503(client, fake_llm):
    upload(client)
    resp = httpx.Response(401, request=REQ)
    fake_llm.error = groq.AuthenticationError("bad key", response=resp, body=None)
    assert ask(client).status_code == 503


def test_failed_answer_is_not_recorded_in_history(client, fake_llm):
    upload(client)
    fake_llm.error = groq.APIConnectionError(request=REQ)
    ask(client)
    fake_llm.error = None
    ask(client)
    # The failed exchange left no history, so the retry made no rewrite call:
    # one failed answer call, one good one, two slots.
    assert len(fake_llm.calls) == 2
    assert slots_used() == 2
