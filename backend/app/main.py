"""Compass API.

A RAG document Q&A service. Upload documents, ask questions, and get
answers grounded in the source with citations. When the documents do not
support an answer, we say so.
"""

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.rag import pipeline, store
from app.rag.llm import LLMNotConfigured
from app.rag.parsing import UnsupportedFileType
from app.schemas import (
    AskRequest,
    AskResponse,
    DocumentSummary,
    UploadResponse,
)

app = FastAPI(
    title="Compass API",
    description="RAG document Q&A. Answers grounded in your documents, with citations.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe. Confirms the API is up."""
    return {"status": "ok", "service": "compass-api"}


@app.post("/documents", response_model=UploadResponse)
async def upload_document(file: UploadFile = File(...)) -> UploadResponse:
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    try:
        pages, chunks = pipeline.ingest(file.filename or "document", data)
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


@app.get("/documents", response_model=list[DocumentSummary])
def list_documents() -> list[DocumentSummary]:
    return [
        DocumentSummary(filename=name, chunks=count)
        for name, count in sorted(store.list_documents().items())
    ]


@app.delete("/documents")
def clear_documents() -> dict[str, int]:
    """Remove every ingested document. Used to reset between demos."""
    return {"removed": store.reset()}


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest) -> AskResponse:
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="The question is empty.")
    try:
        return pipeline.answer(question)
    except LLMNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc))
