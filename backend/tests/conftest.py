"""Shared fixtures. No test calls Groq, downloads a model, or touches the
real vector store.

What is faked, and why:
- Groq: llm._client is replaced with a recording stub, so the real
  llm.generate runs (including the global ceiling charge and error paths).
- Embeddings: a deterministic hashed bag of words, L2-normalised, so cosine
  means word overlap and no ONNX weights are needed.
- Reranker: returns a score the test controls, so each honesty gate can be
  pushed above or below its threshold on purpose.
- Chroma: a fresh temp directory per test.
- Limiters and session state: rebuilt per test.
"""

import math
import re
import zlib
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import limits, sessions
from app.config import settings
from app.main import app
from app.rag import embeddings, llm, rerank, store

DIM = 256


def fake_vector(text: str) -> list[float]:
    vec = [0.0] * DIM
    for token in re.findall(r"\w+", text.lower()):
        vec[zlib.crc32(token.encode()) % DIM] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class FakeLLM:
    """Stands in for the Groq client. `reply` is the text returned, `error`
    an exception to raise instead. Every call is recorded in `calls`."""

    def __init__(self) -> None:
        self.reply = "The answer is in the documents [1]."
        self.error: Exception | None = None
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        reply = self.reply(kwargs) if callable(self.reply) else self.reply
        message = SimpleNamespace(content=reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class FakeRerank:
    """Gives every candidate the same controllable score, keeping order."""

    def __init__(self) -> None:
        self.score = 0.9
        self.calls = 0

    def __call__(self, question, candidates, top_k):
        self.calls += 1
        return [(match, self.score) for match in candidates][:top_k]


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    # Never let a real key from backend/.env reach a test.
    monkeypatch.setattr(settings, "groq_api_key", "")
    llm._client.cache_clear()

    monkeypatch.setattr(settings, "vector_dir", str(tmp_path / "chroma"))
    monkeypatch.setattr(store, "_client", None)
    # The hashed embedding gives lower cosine than bge, so lower the floor.
    monkeypatch.setattr(settings, "score_threshold", 0.2)

    monkeypatch.setattr(embeddings, "embed_query", fake_vector)
    monkeypatch.setattr(
        embeddings, "embed_documents", lambda texts: [fake_vector(t) for t in texts]
    )
    fake_rerank = FakeRerank()
    monkeypatch.setattr(rerank, "rerank", fake_rerank)

    monkeypatch.setattr(
        limits, "_uploads",
        limits.SlidingWindowLimiter(
            settings.upload_rate_max, settings.upload_rate_window_seconds
        ),
    )
    monkeypatch.setattr(
        limits, "_asks",
        limits.SlidingWindowLimiter(
            settings.ask_rate_max, settings.ask_rate_window_seconds
        ),
    )
    monkeypatch.setattr(
        limits, "_global_asks",
        limits.SlidingWindowLimiter(
            settings.global_ask_rate_max, settings.global_ask_window_seconds
        ),
    )
    sessions._last_active.clear()
    sessions._history.clear()
    yield SimpleNamespace(rerank=fake_rerank)
    store._client = None


@pytest.fixture
def fake_rerank(isolated):
    return isolated.rerank


@pytest.fixture
def fake_llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(llm, "_client", lambda: fake)
    return fake


@pytest.fixture
def client():
    # Bare TestClient (no `with`), so the lifespan never warms real models.
    return TestClient(app)


@pytest.fixture
def other_client():
    """A second visitor: separate cookie jar, so a separate session."""
    return TestClient(app)


def upload(client, name="policy.md", text="Remote work needs manager approval."):
    return client.post(
        "/documents", files={"file": (name, text.encode(), "text/markdown")}
    )
