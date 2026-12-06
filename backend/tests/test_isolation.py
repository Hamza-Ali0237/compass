"""One visitor must never read, search, or clear another's data."""

from app import sessions
from app.config import settings
from app.rag import store
from tests.conftest import upload


def test_one_visitor_cannot_list_anothers_documents(client, other_client):
    upload(client, "secret-plan.md", "Project Falcon launches in March.")
    assert [d["filename"] for d in client.get("/documents").json()] == ["secret-plan.md"]
    assert other_client.get("/documents").json() == []


def test_one_visitor_cannot_get_answers_from_anothers_documents(
    client, other_client, fake_llm
):
    upload(client, "secret-plan.md", "Project Falcon launches in March.")
    body = other_client.post("/ask", json={"question": "When does Project Falcon launch?"}).json()
    assert body["grounded"] is False and body["citations"] == []
    assert fake_llm.calls == []  # refused at the gate, nothing retrieved


def test_same_filename_in_two_sessions_stays_separate(client, other_client, fake_llm):
    upload(client, "policy.md", "Alpha rule: wear a red badge.")
    upload(other_client, "policy.md", "Beta rule: wear a blue badge.")
    fake_llm.reply = "Badge [1]."
    mine = client.post("/ask", json={"question": "Which badge rule?"}).json()
    theirs = other_client.post("/ask", json={"question": "Which badge rule?"}).json()
    assert "red" in mine["citations"][0]["snippet"]
    assert "blue" in theirs["citations"][0]["snippet"]
    assert "blue" not in mine["citations"][0]["snippet"]


def test_clearing_one_session_leaves_the_other_untouched(client, other_client):
    upload(client, "policy.md")
    upload(other_client, "policy.md")
    assert client.delete("/documents").json() == {"removed": 1}
    assert client.get("/documents").json() == []
    assert len(other_client.get("/documents").json()) == 1


def test_one_visitors_history_never_reaches_anothers_rewrite(
    client, other_client, fake_llm
):
    upload(client, "a.md", "Falcon launches in March.")
    upload(other_client, "b.md", "Falcon launches in March.")
    client.post("/ask", json={"question": "Falcon launch date, my private question?"})
    other_client.post("/ask", json={"question": "Falcon launch date?"})
    # The other visitor had no history, so they triggered no rewrite call,
    # and nothing the first visitor said appears in their model messages.
    last_messages = str(fake_llm.calls[-1]["messages"])
    assert "private question" not in last_messages
    assert len(fake_llm.calls) == 2  # one answer call each, no rewrites


def test_history_is_cleared_on_reset(client, fake_llm):
    upload(client)
    client.post("/ask", json={"question": "remote work approval"})
    client.delete("/documents")
    upload(client)
    client.post("/ask", json={"question": "remote work approval"})
    assert len(fake_llm.calls) == 2  # no rewrite: history was forgotten


def test_reupload_of_a_shorter_file_leaves_no_stale_chunks(client, monkeypatch):
    monkeypatch.setattr(settings, "chunk_size", 100)
    monkeypatch.setattr(settings, "chunk_overlap", 0)
    long_text = "\n\n".join(f"Paragraph {i}. " + "word " * 15 for i in range(10))
    assert upload(client, "doc.md", long_text).json()["chunks"] > 3
    assert upload(client, "doc.md", "Just one short line.").json()["chunks"] == 1
    assert client.get("/documents").json() == [{"filename": "doc.md", "chunks": 1}]


def test_reupload_replaces_the_old_copy_in_search(client, fake_llm):
    upload(client, "doc.md", "The old rule is seven days.")
    upload(client, "doc.md", "The new rule is fourteen days.")
    body = client.post("/ask", json={"question": "what is the rule days?"}).json()
    snippets = " ".join(c["snippet"] for c in body["citations"])
    assert "fourteen" in snippets and "seven" not in snippets


def test_a_forged_cookie_is_replaced_not_trusted(client):
    client.cookies.set(settings.cookie_name, "../../etc/passwd")
    r = client.get("/documents")
    new = r.cookies.get(settings.cookie_name)
    assert new and new != "../../etc/passwd" and len(new) == 32


def test_idle_sessions_are_swept_with_their_documents(client):
    upload(client)
    sid = client.cookies.get(settings.cookie_name)
    assert sid in store.list_sessions()
    settings.session_ttl_seconds, old = -1, settings.session_ttl_seconds
    try:
        assert sessions.sweep_once() == 1
    finally:
        settings.session_ttl_seconds = old
    assert sid not in store.list_sessions()


def test_session_cap_evicts_the_least_recently_active(
    client, other_client, monkeypatch
):
    monkeypatch.setattr(settings, "max_sessions", 2)
    upload(client)
    first = client.cookies.get(settings.cookie_name)
    upload(other_client)
    from fastapi.testclient import TestClient

    from app.main import app
    upload(TestClient(app))  # a third visitor pushes the first one out
    assert first not in store.list_sessions()
