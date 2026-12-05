"""Chroma vector store, isolated per session.

Persists chunk text, metadata, and embeddings together in a local
directory. We use cosine space, and because fastembed returns normalised
vectors, cosine similarity is simply 1 minus the returned distance.

Every visitor session gets its own Chroma collection, named with the
configured prefix plus the session token. Isolation is per collection:
each store operation takes a session id, and one session can never read
or clear another's documents.
"""

from dataclasses import dataclass

import chromadb

from app.config import settings
from app.rag.chunking import Chunk


@dataclass
class Match:
    text: str
    filename: str
    page: int | None
    section: str | None
    score: float


@dataclass
class SearchResult:
    matches: list[Match]


_client: chromadb.ClientAPI | None = None


def _get_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=settings.vector_dir)
    return _client


def _collection_name(session_id: str) -> str:
    return f"{settings.collection_prefix}{session_id}"


def _collection(session_id: str) -> chromadb.Collection:
    return _get_client().get_or_create_collection(
        name=_collection_name(session_id),
        metadata={"hnsw:space": "cosine"},
    )


def add_chunks(
    session_id: str,
    filename: str,
    chunks: list[Chunk],
    embeddings: list[list[float]],
) -> None:
    collection = _collection(session_id)
    # Re-uploading a filename replaces the old copy. Delete first rather
    # than upsert, so a shorter re-upload leaves no stale high-index chunks.
    collection.delete(where={"filename": filename})
    ids = [f"{filename}::{chunk.index}" for chunk in chunks]
    documents = [chunk.text for chunk in chunks]
    metadatas = [
        # Chroma metadata values cannot be None, so we store -1 for "no
        # page" and an empty string for "no section", translating both
        # back on read.
        {
            "filename": filename,
            "page": chunk.page if chunk.page is not None else -1,
            "section": chunk.section or "",
        }
        for chunk in chunks
    ]
    collection.add(
        ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas
    )


def search(session_id: str, query_embedding: list[float], top_k: int) -> SearchResult:
    collection = _collection(session_id)
    if collection.count() == 0:
        return SearchResult(matches=[])

    result = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, collection.count()),
    )
    matches: list[Match] = []
    documents = result["documents"][0]
    metadatas = result["metadatas"][0]
    distances = result["distances"][0]
    for text, meta, distance in zip(documents, metadatas, distances):
        page = meta.get("page", -1)
        section = str(meta.get("section", ""))
        matches.append(
            Match(
                text=text,
                filename=str(meta.get("filename", "unknown")),
                page=None if page == -1 else int(page),
                section=section or None,
                score=1.0 - float(distance),
            )
        )
    return SearchResult(matches=matches)


def list_documents(session_id: str) -> dict[str, int]:
    """Return a map of filename to chunk count for this session's store."""
    collection = _collection(session_id)
    if collection.count() == 0:
        return {}
    data = collection.get(include=["metadatas"])
    counts: dict[str, int] = {}
    for meta in data["metadatas"]:
        name = str(meta.get("filename", "unknown"))
        counts[name] = counts.get(name, 0) + 1
    return counts


def drop_session(session_id: str) -> int:
    """Delete a session's collection and return how many chunks it held.
    Idempotent, so dropping an already gone session is fine. Used both by
    the demo reset control and by the inactivity sweep."""
    client = _get_client()
    name = _collection_name(session_id)
    try:
        removed = client.get_collection(name=name).count()
    except Exception:
        # Collection does not exist. Nothing to remove.
        return 0
    try:
        client.delete_collection(name=name)
    except Exception:
        return 0
    return removed


def list_sessions() -> list[str]:
    """Return the session ids of every persisted collection. Used at
    startup to reconcile the in-memory activity registry with what is
    already on disk."""
    prefix = settings.collection_prefix
    sessions: list[str] = []
    for collection in _get_client().list_collections():
        if collection.name.startswith(prefix):
            sessions.append(collection.name[len(prefix):])
    return sessions
