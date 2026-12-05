"""Detect an answer that is really a refusal.

The model sometimes writes "I do not know ... [1]": an honest refusal that still
cites something. Citing a source does not make a refusal grounded, so we read
the answer's first sentence against a fixed list of refusal openings. The list
is the one fixed in backend/eval/PROTOCOL.md (a test keeps the two in step) and
must not be edited to chase a metric.

Only the first sentence is read, so a real answer that says "I do not know"
later in the text stays grounded. A real answer whose first sentence reads like
"X is not mentioned, but Y applies" is treated as a refusal. That is a known
limit of a fixed list.
"""

import re

REFUSAL_PATTERNS = [
    r"^(?:based on [^,]{0,60},\s*)?(?:i|we) (?:do not|don't|cannot|can't|could not|couldn't) (?:know|find)\b",
    r"^(?:based on [^,]{0,60},\s*)?(?:i|we) (?:do not|don't) have\b.{0,40}\b(?:information|answer)\b",
    r"^we don't have anything in the uploaded documents",
    r"^(?:the|these|none of the) (?:provided |uploaded |supplied |cited )?(?:documents?|context|sources?|policies|policy|sections?|excerpts?|passages?)(?: provided)? (?:do not|does not|don't|doesn't|did not) (?:say|state|mention|contain|cover|address|specify|include|provide|describe)\b",
    r"\b(?:is|are) not mentioned\b",
    r"\b(?:does|do) not say\b",
    r"^there is no (?:information|mention)\b",
]

_COMPILED = [re.compile(p) for p in REFUSAL_PATTERNS]
_SENTENCE_END = re.compile(r"[.!?](?=\s)|\n")
_MARKER = re.compile(r"\s*\[\d+\]")


def first_sentence(text: str) -> str:
    """The normalised first sentence: leading markdown removed, lowercased,
    curly apostrophes straightened."""
    cleaned = text.strip().lstrip("*_>#` \t\n").replace("’", "'").lower()
    end = _SENTENCE_END.search(cleaned)
    return cleaned[: end.start()] if end else cleaned


def is_refusal(text: str) -> bool:
    sentence = first_sentence(text)
    return any(p.search(sentence) for p in _COMPILED)


def strip_markers(text: str) -> str:
    """Remove inline [n] citation markers, for an answer that cites nothing."""
    return _MARKER.sub("", text)
