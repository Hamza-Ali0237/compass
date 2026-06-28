"""Chroma vector store.

Persists chunk text, metadata, and embeddings together in a local
directory. We use cosine space, and because fastembed returns normalised
vectors, cosine similarity is simply 1 minus the returned distance.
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
    score: float


@dataclass
class SearchResult:
    matches: list[Match]


_client: chromadb.ClientAPI | None = None


def _collection() -> chromadb.Collection:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=settings.vector_dir)
    return _client.get_or_create_collection(
        name=settings.collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def add_chunks(filename: str, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
    collection = _collection()
    ids = [f"{filename}::{chunk.index}" for chunk in chunks]
    documents = [chunk.text for chunk in chunks]
    metadatas = [
        # Chroma metadata values cannot be None, so we store -1 for "no
        # page" and translate it back on read.
        {"filename": filename, "page": chunk.page if chunk.page is not None else -1}
        for chunk in chunks
    ]
    collection.add(
        ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas
    )


def search(query_embedding: list[float], top_k: int) -> SearchResult:
    collection = _collection()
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
        matches.append(
            Match(
                text=text,
                filename=str(meta.get("filename", "unknown")),
                page=None if page == -1 else int(page),
                score=1.0 - float(distance),
            )
        )
    return SearchResult(matches=matches)


def list_documents() -> dict[str, int]:
    """Return a map of filename to chunk count for everything stored."""
    collection = _collection()
    if collection.count() == 0:
        return {}
    data = collection.get(include=["metadatas"])
    counts: dict[str, int] = {}
    for meta in data["metadatas"]:
        name = str(meta.get("filename", "unknown"))
        counts[name] = counts.get(name, 0) + 1
    return counts


def reset() -> int:
    """Drop everything and return how many chunks were removed. Idempotent,
    so clearing an already empty store is fine. Handy for demos."""
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=settings.vector_dir)
    removed = _collection().count()
    try:
        _client.delete_collection(name=settings.collection_name)
    except Exception:
        # Collection did not exist. Nothing to remove.
        return 0
    return removed
