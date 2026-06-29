"""Orchestrate ingest and question answering.

ingest: parse, chunk, embed, store.
answer: embed the question, retrieve, apply the score threshold (honesty
layer one), then generate a grounded answer with citations (layer two).
"""

import re

from app.config import settings
from app.rag import embeddings, store
from app.rag.chunking import chunk_pages
from app.rag.parsing import parse
from app.rag.prompt import build_messages
from app.rag.llm import generate
from app.schemas import AskResponse, Citation

NO_ANSWER = (
    "We don't have anything in the uploaded documents that answers this. "
    "Try uploading a document that covers it, or rephrasing the question."
)


def ingest(session_id: str, filename: str, data: bytes) -> tuple[int, int]:
    """Return (page_count, chunk_count)."""
    pages = parse(filename, data)
    chunks = chunk_pages(pages, settings.chunk_size, settings.chunk_overlap)
    if not chunks:
        return len(pages), 0
    vectors = embeddings.embed_documents([chunk.text for chunk in chunks])
    store.add_chunks(session_id, filename, chunks, vectors)
    return len(pages), len(chunks)


def answer(session_id: str, question: str) -> AskResponse:
    query_vector = embeddings.embed_query(question)
    result = store.search(session_id, query_vector, settings.top_k)

    # Honesty layer one: nothing cleared the similarity threshold, so we
    # do not call the model at all.
    relevant = [m for m in result.matches if m.score >= settings.score_threshold]
    if not relevant:
        return AskResponse(answer=NO_ANSWER, grounded=False, citations=[])

    messages = build_messages(question, relevant)
    text = _normalize_citations(generate(messages))

    # Surface only the sources the model actually cited, in their order.
    cited_numbers = _cited_numbers(text)
    citations: list[Citation] = []
    for number in cited_numbers:
        if 1 <= number <= len(relevant):
            match = relevant[number - 1]
            citations.append(
                Citation(
                    id=number,
                    filename=match.filename,
                    page=match.page,
                    section=match.section,
                    snippet=_snippet(match.text),
                    score=round(match.score, 4),
                )
            )

    # An answer that cites nothing is the model telling us the context did
    # not cover the question. Report that honestly rather than as grounded.
    return AskResponse(answer=text, grounded=bool(citations), citations=citations)


def _normalize_citations(text: str) -> str:
    """Some models emit fullwidth brackets. Normalise to ASCII [n]."""
    return text.replace("【", "[").replace("】", "]")


def _cited_numbers(text: str) -> list[int]:
    seen: list[int] = []
    for match in re.findall(r"\[(\d+)\]", text):
        number = int(match)
        if number not in seen:
            seen.append(number)
    return seen


def _snippet(text: str, limit: int = 280) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit].rstrip() + "..."
