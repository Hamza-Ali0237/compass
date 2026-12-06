from pathlib import Path

import pytest

from app.rag.refusal import (
    REFUSAL_PATTERNS,
    first_sentence,
    is_refusal,
    strip_markers,
)

PROTOCOL = Path(__file__).resolve().parents[1] / "eval" / "PROTOCOL.md"


def test_the_pattern_list_matches_the_protocol_text():
    # The list was fixed in PROTOCOL.md before any rescoring. If this fails,
    # someone edited one without the other.
    text = PROTOCOL.read_text()
    for pattern in REFUSAL_PATTERNS:
        assert pattern in text, pattern


@pytest.mark.parametrize("answer", [
    "I do not know based on the provided documents.",
    "I don't know the answer to that.",
    "**I do not know** the phone number. [1]",
    "I do not know the name of the ISSO for Login.gov based on the provided documents. The only guidance is a directory [1].",
    "Based on the provided documents, I cannot find a figure.",
    "We don't have anything in the uploaded documents that answers this. Try another.",
    "The documents do not say how many days.",
    "The provided documents do not mention a desk or chair.",
    "The cited sections do not mention that.",
    "The context does not contain a phone number.",
    "Plasma donation is not mentioned in the policy.",
    "The policy does not say.",
    "There is no information about that.",
    "I don’t know.",
])
def test_refusal_openings_match(answer):
    assert is_refusal(answer), answer


@pytest.mark.parametrize("answer", [
    "Remote work needs manager approval [1]. I do not know whether contractors are covered.",
    "You may take up to 4 hours for a blood donation [1]. The policies do not mention plasma.",
    "Annual leave carries over up to 240 hours [1].",
    "Yes. The documents do not say otherwise.",
    "Three years [1].",
    "",
])
def test_normal_answers_do_not_match(answer):
    assert not is_refusal(answer), answer


def test_only_the_first_sentence_is_read():
    assert first_sentence("Fine answer. I do not know the rest.") == "fine answer"


def test_first_sentence_stops_at_a_line_break():
    assert first_sentence("Short heading\nI do not know more.") == "short heading"


def test_strip_markers_removes_citations_and_their_spacing():
    assert strip_markers("No data [1][2]. Nothing [3]") == "No data. Nothing"
