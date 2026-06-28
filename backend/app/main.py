"""Compass API.

A RAG document Q&A service. This is the scaffold: it stands up the app,
configures CORS, and exposes a health check. Retrieval, the vector store,
and grounded answers come next.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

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
