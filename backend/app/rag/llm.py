"""Groq chat completion.

We default to a GPT-OSS reasoning model, so we ask Groq to keep the
reasoning out of the returned content and give us just the final answer.
"""

from functools import lru_cache

from groq import Groq

from app.config import settings


class LLMNotConfigured(Exception):
    pass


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
    response = _client().chat.completions.create(
        model=settings.llm_model,
        messages=messages,
        temperature=0.2,
        # GPT-OSS models reason before answering. Keep that out of the
        # content so we return a clean answer.
        reasoning_effort=reasoning_effort,
        reasoning_format="hidden",
    )
    return (response.choices[0].message.content or "").strip()
