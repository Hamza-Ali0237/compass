"""Hybrid retrieval: dense vectors and lexical BM25, fused with RRF.

Dense embeddings catch meaning; BM25 catches exact terms (acronyms, form
numbers, section labels) that embeddings blur. The pipeline retrieves a
candidate pool ranked by cosine, and we score that same pool with BM25,
then combine the two rankings with Reciprocal Rank Fusion so a chunk that
is strong in either method rises to the top.

Both rankings cover the identical candidate list, so fusion is by list
position: no chunk identity to track, and every fused result keeps the
cosine score the candidate already carried, which is what the UI shows.
"""

import re

from rank_bm25 import BM25Okapi

from app.rag.store import Match

_TOKEN = re.compile(r"\w+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def fuse(candidates: list[Match], question: str, top_k: int, rrf_k: int) -> list[Match]:
    """Rerank a cosine-ranked candidate pool by fusing it with a BM25
    ranking of the same pool, and return the fused top_k. The candidates
    must already be ordered by descending cosine, which is their dense
    rank; we compute the lexical rank here."""
    if not candidates:
        return []

    bm25 = BM25Okapi([_tokenize(match.text) for match in candidates])
    lexical_scores = bm25.get_scores(_tokenize(question))

    # Lexical rank: candidate indices ordered by BM25 score, best first.
    # Ties keep the dense order, which is a sensible fallback.
    by_lexical = sorted(
        range(len(candidates)),
        key=lambda i: (lexical_scores[i], -i),
        reverse=True,
    )
    lexical_rank = {index: rank for rank, index in enumerate(by_lexical, start=1)}

    fused: list[tuple[float, int, Match]] = []
    for index, match in enumerate(candidates):
        dense_rank = index + 1
        score = 1.0 / (rrf_k + dense_rank) + 1.0 / (rrf_k + lexical_rank[index])
        fused.append((score, index, match))

    # Highest fused score first; the original index breaks ties stably.
    fused.sort(key=lambda item: (-item[0], item[1]))
    return [match for _, _, match in fused[:top_k]]
