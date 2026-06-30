"""History-aware query rewriting.

A follow-up like "what about contractors?" only means something against the
conversation it sits in. Before retrieval we fold the recent history and
the follow-up into a single standalone question, so the retriever, the
reranker, and the answer prompt all see the full intent instead of a
fragment. The first question in a session has no history, so we skip the
rewrite and its model call entirely.
"""

from app.rag.llm import generate
from app.rag.prompt import build_rewrite_messages


def rewrite_query(history: list[dict[str, str]], question: str) -> str:
    """Return a standalone version of question given the prior exchanges.
    Falls back to the original question when there is no history or the
    rewrite fails, so a hiccup here never blocks an answer."""
    if not history:
        return question
    try:
        rewritten = generate(
            build_rewrite_messages(history, question), reasoning_effort="low"
        )
    except Exception:
        return question
    # Models sometimes wrap the line in quotes; strip them and any padding.
    rewritten = rewritten.strip().strip('"').strip()
    return rewritten or question
