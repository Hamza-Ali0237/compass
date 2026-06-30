"""Cross-encoder reranking of the fused hybrid candidates.

Dense and BM25 fusion builds a strong candidate set cheaply, but both
score the question and a chunk independently and never read them together.
A cross-encoder does: it takes the question and one chunk at a time and
judges their relevance directly, so it reorders the fused pool more
accurately than either retriever alone. We run the tiny Jina reranker
through fastembed's ONNX runtime, so there is no PyTorch and no network
call once the weights cache on first use.

The model's raw output is an unbounded logit. We squash it with a sigmoid
into [0, 1] so the pipeline's honesty gate can compare it against a
readable threshold, the same shape as the cosine floor.
"""

import math
from functools import lru_cache

from fastembed.rerank.cross_encoder import TextCrossEncoder

from app.config import settings
from app.rag.store import Match


@lru_cache(maxsize=1)
def _model() -> TextCrossEncoder:
    # Loaded once and reused. The first call downloads the weights.
    return TextCrossEncoder(model_name=settings.reranker_model)


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def rerank(
    question: str, candidates: list[Match], top_k: int
) -> list[tuple[Match, float]]:
    """Reorder candidates by cross-encoder relevance, best first, and return
    the top_k as (match, score) pairs. The score is sigmoid-normalised to
    [0, 1] for the honesty gate. The sort is stable, so candidates the
    reranker scores equally keep their incoming fused order."""
    if not candidates:
        return []
    scores = _model().rerank(question, [match.text for match in candidates])
    ranked = sorted(
        zip(candidates, (_sigmoid(score) for score in scores)),
        key=lambda pair: pair[1],
        reverse=True,
    )
    return ranked[:top_k]
