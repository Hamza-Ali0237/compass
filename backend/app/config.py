"""Application settings, loaded from the environment.

We keep configuration in one place so the rest of the app never reads
os.environ directly. Sensitive values stay in .env (see .env.example).
"""

import os

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env into the environment first, so both the COMPASS_ prefixed
# settings below and the conventional GROQ_API_KEY are available.
load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COMPASS_", extra="ignore")

    # Origins allowed to call the API, comma separated.
    cors_origins: str = "http://localhost:3000"

    # Models.
    llm_model: str = "openai/gpt-oss-120b"
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # Retrieval. We pull a candidate pool by cosine, fuse it with a BM25
    # ranking over the same pool, and send the fused top_k to the model.
    # Settled on the held-out half of the eval set (eval/RESULTS.md): 8 chunks
    # put every required document in context for more multi-document
    # questions than 5, at the cost of more model tokens per question.
    top_k: int = 8
    # Size of the cosine candidate pool that BM25 reranks and fusion draws
    # from. For the demo's corpus sizes this covers every chunk, so it is
    # full hybrid search; on a large store it bounds work to the nearest
    # candidates.
    hybrid_candidates: int = 50
    # Reciprocal Rank Fusion constant. Larger flattens the weight of top
    # ranks; 60 is the value from the original RRF paper.
    rrf_k: int = 60

    # Reranking. After hybrid fusion we rerank the fused pool with a
    # cross-encoder, which reads each candidate against the question
    # instead of scoring them independently. We rerank this many fused
    # candidates and keep the top_k.
    reranker_model: str = "jinaai/jina-reranker-v1-tiny-en"
    rerank_candidates: int = 20
    # Per-document cap on the final top_k, so an answer that spans several
    # documents is not crowded out by one dominant document. We take the
    # reranked chunks best first, allowing at most this many from any single
    # file, then backfill from the rest if the cap leaves us short (a
    # single-document question is unaffected). Below top_k so at least two
    # documents can share the context.
    per_document_cap: int = 2
    # Rerank relevance floor, sigmoid-normalised to [0, 1]. This is the
    # primary honesty gate: below it we answer "we don't know" without
    # calling the LLM. Final value 0.33, settled by Rule 3 in
    # backend/eval/PROTOCOL.md: after the metric correction the model alone
    # declined 12 of 13 held-out near-misses, so a stricter gate is not needed,
    # and stricter values refuse natural, covered questions (0.70 refused 5 of
    # 10 on the sample documents). The margin is still thin for vocabulary
    # gaps: "Is there a home office budget?" scores 0.349 because the document
    # says "stipend".
    rerank_threshold: float = 0.33

    # Cosine similarity floor, applied before reranking as a cheap
    # pre-gate. Below this nothing is even semantically close, so we skip
    # both the reranker and the LLM. Tuned for bge-small, where unrelated
    # text floors around 0.4 and relevant text sits above 0.6.
    score_threshold: float = 0.45

    # Chunking. Sizes are in characters.
    chunk_size: int = 2000
    chunk_overlap: int = 300

    # Built Next.js static export to serve from the API's own origin in the
    # single-container deployment. When the directory is absent (local
    # backend-only runs) the API serves without a frontend.
    frontend_dist: str = "./frontend_dist"

    # Where Chroma persists its data.
    vector_dir: str = "./.chroma"
    # Each visitor session gets its own collection, named with this prefix
    # plus the session token. Isolation is per collection, so one session
    # can never see another's documents.
    collection_prefix: str = "session_"

    # Sessions. A visitor is keyed by an opaque cookie token. We clear a
    # session's documents after this many seconds of inactivity, sweeping
    # on a fixed interval, and cap how many sessions we hold at once.
    session_ttl_seconds: int = 1800  # 30 minutes idle
    session_sweep_seconds: int = 300  # sweep every 5 minutes
    max_sessions: int = 500

    # Abuse protection. Compass is a public demo with no login, so we bound
    # what any one session can do and cap total question volume across all
    # sessions. Enforced in app.limits with in-memory sliding windows (a
    # single-process demo). An upload over the size limit is rejected before
    # it is fully read; questions over the char limit before the model is
    # called. The global ceiling counts model calls, not questions: a first
    # question costs one, a follow-up costs two (rewrite plus answer), and a
    # question refused at an honesty gate costs none.
    max_upload_mb: float = 5.0
    max_documents_per_session: int = 5
    upload_rate_max: int = 20
    upload_rate_window_seconds: int = 60
    max_question_chars: int = 2000
    ask_rate_max: int = 10
    ask_rate_window_seconds: int = 60
    global_ask_rate_max: int = 45
    global_ask_window_seconds: int = 60

    # Conversation memory. We keep a short, session-scoped chat history so a
    # follow-up can be rewritten into a standalone query before retrieval.
    # Bounded to the most recent exchanges (one question and its answer
    # each) and cleared on reset or session expiry.
    history_max_exchanges: int = 6

    # Session cookie. SameSite and Secure are environment dependent: local
    # dev is same-site over http (lax, not secure), cross-domain prod needs
    # SameSite=None and Secure. Max-Age keeps the token in the browser; the
    # real data lifetime is governed by session_ttl_seconds on the server.
    cookie_name: str = "compass_session"
    cookie_samesite: str = "lax"
    cookie_secure: bool = False
    cookie_max_age_seconds: int = 86400  # 1 day

    # Groq API key, read from GROQ_API_KEY (the name Groq documents).
    groq_api_key: str = os.environ.get("GROQ_API_KEY", "")

    @property
    def max_upload_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
