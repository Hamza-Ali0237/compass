"""Orchestrate ingest and question answering.

ingest: parse, chunk, embed, store.
answer: rewrite the question into a standalone query using the session's
chat history, embed it, retrieve a candidate pool, apply the cosine floor
as a cheap pre-gate, fuse dense and lexical rankings, rerank the fused pool
with a cross-encoder, apply the rerank floor as the primary honesty gate,
then generate a grounded answer with citations (layer two).
"""

import re

from app.config import settings
from app.rag import conversation, embeddings, refusal, rerank, retrieval, store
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


def answer(
    session_id: str,
    question: str,
    history: list[dict[str, str]] | None = None,
) -> AskResponse:
    # History-aware rewrite: fold a follow-up and the recent conversation
    # into a standalone query, so retrieval and the answer both see the full
    # intent. With no history this returns the question unchanged.
    standalone = conversation.rewrite_query(history or [], question)
    interpreted = _interpreted(question, standalone)

    query_vector = embeddings.embed_query(standalone)
    result = store.search(session_id, query_vector, settings.hybrid_candidates)

    # Honesty pre-gate (cheap): if nothing is even semantically close, do
    # not spend the reranker or the model. The candidates come back
    # cosine-ranked, so the first is the strongest, and cosine is our cheap
    # relevance floor.
    if not result.matches or result.matches[0].score < settings.score_threshold:
        return AskResponse(
            answer=NO_ANSWER, grounded=False, citations=[],
            interpreted_question=interpreted,
        )

    # Hybrid: fuse the cosine ranking with a BM25 ranking of the same
    # candidates to get a strong pool, then let the cross-encoder read each
    # fused candidate against the query and reorder the whole pool.
    fused = retrieval.fuse(
        result.matches, standalone, settings.rerank_candidates, settings.rrf_k
    )
    reranked = rerank.rerank(standalone, fused, settings.rerank_candidates)

    # Honesty gate (primary): the cross-encoder judged the query against the
    # actual chunk text, not an independent embedding. If even the best
    # match is weak, the documents do not cover the question, so we say so
    # without calling the model.
    if reranked[0][1] < settings.rerank_threshold:
        return AskResponse(
            answer=NO_ANSWER, grounded=False, citations=[],
            interpreted_question=interpreted,
        )

    # Multi-document reasoning: cap how many chunks any single document can
    # take in the final context, so an answer that spans documents is not
    # crowded out by one. The synthesis prompt then combines them.
    sources = retrieval.select_diverse(
        reranked, settings.top_k, settings.per_document_cap
    )

    messages = build_messages(standalone, sources)
    text = _normalize_citations(generate(messages))

    # An explicit refusal that still cites a source is not grounded: citing
    # something does not make "I do not know" an answer. Return it as not
    # grounded, with no citations and no dangling [n] markers.
    if refusal.is_refusal(text):
        return AskResponse(
            answer=refusal.strip_markers(text), grounded=False, citations=[],
            interpreted_question=interpreted,
        )

    # Surface only the sources the model actually cited, in their order.
    cited_numbers = _cited_numbers(text)
    citations: list[Citation] = []
    for number in cited_numbers:
        if 1 <= number <= len(sources):
            match = sources[number - 1]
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
    return AskResponse(
        answer=text, grounded=bool(citations), citations=citations,
        interpreted_question=interpreted,
    )


def _interpreted(question: str, standalone: str) -> str | None:
    """The standalone query to show the user, but only when the rewrite
    actually changed the question. Identical text means nothing to show."""
    rewritten = standalone.strip()
    if rewritten.lower() == question.strip().lower():
        return None
    return rewritten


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
