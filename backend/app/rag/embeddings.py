"""Local embeddings via fastembed.

We run BGE through ONNX Runtime, so there is no PyTorch dependency and no
network calls at inference time. The model weights download once on first
use and are cached. BGE wants a query instruction prefix on the query
side only, which fastembed applies through query_embed.
"""

from functools import lru_cache

from fastembed import TextEmbedding

from app.config import settings


@lru_cache(maxsize=1)
def _model() -> TextEmbedding:
    # Loaded once and reused. The first call downloads the weights.
    return TextEmbedding(model_name=settings.embedding_model)


def embed_documents(texts: list[str]) -> list[list[float]]:
    return [vector.tolist() for vector in _model().embed(texts)]


def embed_query(text: str) -> list[float]:
    vector = next(iter(_model().query_embed(text)))
    return vector.tolist()
