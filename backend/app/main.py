"""Compass API.

A RAG document Q&A service. Upload documents, ask questions, and get
answers grounded in the source with citations. When the documents do not
support an answer, we say so.
"""

import asyncio
import logging
import math
from contextlib import asynccontextmanager
from pathlib import Path

import groq
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import limits, samples, sessions
from app.config import settings
from app.rag import embeddings, parsing, pipeline, rerank, store
from app.rag.llm import CeilingExceeded, LLMNotConfigured
from app.rag.parsing import UnsupportedFileType
from app.rag.store import Match
from app.schemas import (
    AskRequest,
    AskResponse,
    DocumentSummary,
    UploadResponse,
)

logger = logging.getLogger(__name__)


def _warm_models() -> None:
    """Load the embedder and reranker into memory before serving traffic, so
    the first visitor does not pay the several-second lazy load. Weights are
    baked into the image, so this touches disk, not the network. A failure
    here is not fatal: we log it and fall back to lazy loading on first use."""
    try:
        embeddings.embed_query("warm up")
        # rerank returns early on an empty list, so pass one dummy candidate
        # to actually build and run the cross-encoder session.
        warm = Match(text="warm up", filename="warmup", page=None, section=None, score=1.0)
        rerank.rerank("warm up", [warm], settings.rerank_candidates)
    except Exception:
        logger.exception("Model warm-up failed; falling back to lazy load.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the models up front, adopt any sessions already on disk, then run
    # the inactivity sweep for as long as the app is alive.
    await asyncio.to_thread(_warm_models)
    sessions.reconcile()
    sweeper = asyncio.create_task(sessions.sweep_loop())
    try:
        yield
    finally:
        sweeper.cancel()


app = FastAPI(
    title="Compass API",
    description="RAG document Q&A. Answers grounded in your documents, with citations.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Abuse protection ---------------------------------------------------
# Compass is a public demo with no login. These guards bound what one
# session can do and cap total Groq usage. Limits live in app.config, the
# counters in app.limits.


def _too_many(retry_after: float, detail: str) -> None:
    """Raise a 429 with a Retry-After header the client can honour."""
    raise HTTPException(
        status_code=429,
        detail=detail,
        headers={"Retry-After": str(int(math.ceil(retry_after)))},
    )


def _groq_retry_after(exc: groq.RateLimitError) -> float:
    """Seconds Groq asks us to wait, from its Retry-After header, with a
    safe default when the header is absent or not a plain number."""
    try:
        return max(float(exc.response.headers["retry-after"]), 1.0)
    except (KeyError, ValueError):
        return 30.0


def _enforce_upload_limits(session_id: str, filename: str | None) -> None:
    """Rate, type, and document-count checks shared by the upload and sample
    endpoints. Runs before the file is read or ingested."""
    retry = limits.check_upload(session_id)
    if retry is not None:
        _too_many(
            retry, "You are uploading too quickly. Please wait a moment."
        )
    if filename is not None and not parsing.is_supported(filename):
        raise HTTPException(
            status_code=415,
            detail="We support PDF, TXT, and Markdown files.",
        )
    existing = store.list_documents(session_id)
    # Re-uploading a file we already hold replaces it, so it never needs
    # a new slot.
    if (
        filename not in existing
        and len(existing) >= settings.max_documents_per_session
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                f"This session is at its limit of "
                f"{settings.max_documents_per_session} documents. Clear some "
                f"to upload more."
            ),
        )


async def _read_within_limit(file: UploadFile) -> bytes:
    """Read the upload but no further than the size cap, so an oversized (or
    dishonestly sized) file can never be pulled fully into memory."""
    limit = settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status_code=413,
            detail=f"Files must be {settings.max_upload_mb:g} MB or smaller.",
        )
    return data


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe. Confirms the API is up."""
    return {"status": "ok", "service": "compass-api"}


@app.post("/documents", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    session_id: str = Depends(sessions.get_session),
) -> UploadResponse:
    _enforce_upload_limits(session_id, file.filename)
    data = await _read_within_limit(file)
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    try:
        pages, chunks = pipeline.ingest(session_id, file.filename or "document", data)
    except UnsupportedFileType as exc:
        raise HTTPException(status_code=415, detail=str(exc))
    if chunks == 0:
        raise HTTPException(
            status_code=422,
            detail="We could not extract any text from this file.",
        )
    return UploadResponse(
        filename=file.filename or "document", pages=pages, chunks=chunks
    )


@app.post("/documents/sample", response_model=list[UploadResponse])
def load_sample(
    session_id: str = Depends(sessions.get_session),
) -> list[UploadResponse]:
    """Ingest the prepared sample documents into the caller's session, so a
    visitor can try Compass in one click without uploading anything."""
    retry = limits.check_upload(session_id)
    if retry is not None:
        _too_many(
            retry, "You are uploading too quickly. Please wait a moment."
        )
    documents = samples.load_samples()
    held = store.list_documents(session_id)
    new_count = sum(1 for name, _ in documents if name not in held)
    if len(held) + new_count > settings.max_documents_per_session:
        raise HTTPException(
            status_code=409,
            detail=(
                f"The sample set needs room for {len(documents)} documents "
                f"and this session is near its limit of "
                f"{settings.max_documents_per_session}. Clear documents first."
            ),
        )
    results: list[UploadResponse] = []
    for filename, data in documents:
        pages, chunks = pipeline.ingest(session_id, filename, data)
        results.append(
            UploadResponse(filename=filename, pages=pages, chunks=chunks)
        )
    return results


@app.get("/documents", response_model=list[DocumentSummary])
def list_documents(
    session_id: str = Depends(sessions.get_session),
) -> list[DocumentSummary]:
    return [
        DocumentSummary(filename=name, chunks=count)
        for name, count in sorted(store.list_documents(session_id).items())
    ]


@app.delete("/documents")
def clear_documents(
    session_id: str = Depends(sessions.get_session),
) -> dict[str, int]:
    """Remove this session's documents and forget its conversation. Used to
    reset between demos, so the next visitor starts from a clean thread."""
    sessions.clear_history(session_id)
    return {"removed": store.drop_session(session_id)}


@app.post("/ask", response_model=AskResponse)
def ask(
    request: AskRequest,
    session_id: str = Depends(sessions.get_session),
) -> AskResponse:
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="The question is empty.")
    if len(question) > settings.max_question_chars:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Questions must be {settings.max_question_chars} characters "
                f"or fewer."
            ),
        )
    # Per-session pace first, so one visitor cannot spend the shared budget.
    # The global ceiling is charged per model call inside rag.llm.generate.
    retry = limits.check_ask_session(session_id)
    if retry is not None:
        _too_many(
            retry, "You are asking questions too quickly. Please wait a moment."
        )
    try:
        history = sessions.get_history(session_id)
        response = pipeline.answer(session_id, question, history)
    except LLMNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except CeilingExceeded as exc:
        _too_many(
            exc.retry_after,
            "Compass is busy right now. Please try again in a moment.",
        )
    except groq.RateLimitError as exc:
        _too_many(
            _groq_retry_after(exc),
            "Our language model provider is rate limiting us right now. "
            "Please try again in a moment.",
        )
    except groq.APIError:
        logger.exception("Groq call failed")
        raise HTTPException(
            status_code=503,
            detail=(
                "We could not reach our language model provider. "
                "Please try again shortly."
            ),
        )
    # Record the exchange so the next follow-up can be read in context.
    sessions.append_exchange(session_id, question, response.answer)
    return response


# --- Frontend ------------------------------------------------------------
# In the single-container deployment the built Next.js static export is
# served from the same origin as the API, so the session cookie is
# first-party and there is no cross-domain CORS. This mount is registered
# last, after every API route, so it only ever serves what the API does not
# claim (the HTML, the _next assets, fonts). It is skipped when the build is
# absent, so a backend-only local run is unaffected.
_frontend_dist = Path(settings.frontend_dist)
if _frontend_dist.is_dir():
    app.mount(
        "/", StaticFiles(directory=_frontend_dist, html=True), name="frontend"
    )
else:
    logger.info(
        "Frontend build not found at %s; serving API only.", _frontend_dist
    )
