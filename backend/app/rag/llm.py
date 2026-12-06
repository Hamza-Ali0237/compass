"""Groq chat completion.

We default to a GPT-OSS reasoning model, so we ask Groq to keep the
reasoning out of the returned content and give us just the final answer.
"""

from functools import lru_cache

from groq import Groq

from app import limits
from app.config import settings


class LLMNotConfigured(Exception):
    pass


class CeilingExceeded(Exception):
    """The process-wide model-call ceiling is spent. Carries the seconds
    until a slot frees, for Retry-After."""

    def __init__(self, retry_after: float) -> None:
        super().__init__("global model-call ceiling reached")
        self.retry_after = retry_after


@lru_cache(maxsize=1)
def _client() -> Groq:
    if not settings.groq_api_key:
        raise LLMNotConfigured(
            "GROQ_API_KEY is not set. Add it to backend/.env (see .env.example)."
        )
    return Groq(api_key=settings.groq_api_key)


def generate(messages: list[dict[str, str]], reasoning_effort: str = "medium") -> str:
    # Reasoning effort is tunable per call: grounded answers want some
    # reasoning, the query rewrite is a cheap, near-mechanical edit.
    client = _client()
    # Every Groq call passes through here, so this is the one place the
    # global ceiling is charged. A refusal at an honesty gate never gets
    # here and costs nothing. Charged after _client() so a missing key does
    # not spend a slot.
    retry = limits.check_global_ask()
    if retry is not None:
        raise CeilingExceeded(retry)
    response = client.chat.completions.create(
        model=settings.llm_model,
        messages=messages,
        temperature=0.2,
        # GPT-OSS models reason before answering. Keep that out of the
        # content so we return a clean answer.
        reasoning_effort=reasoning_effort,
        reasoning_format="hidden",
    )
    return (response.choices[0].message.content or "").strip()
