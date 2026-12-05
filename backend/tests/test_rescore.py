import sys
from pathlib import Path

EVAL = Path(__file__).resolve().parents[1] / "eval"
sys.path.insert(0, str(EVAL))

import rescore_e2e as rs  # noqa: E402


def row(id_, kind, answerable, answer, grounded=True, gate=False, s="heldout", cites=True):
    return {
        "id": id_, "kind": kind, "answerable": answerable, "set": s,
        "question": "q", "answer": answer, "grounded": grounded,
        "gate_refusal": gate, "cites_any_expected_doc": cites,
        "cites_expected_docs": cites,
    }


def test_explicit_refusal_that_cites_is_no_longer_grounded():
    r = rs.correct(row("U1", "near-miss", False, "I do not know the number [1]."))
    assert r["grounded"] is True and r["grounded_corrected"] is False


def test_a_real_answer_stays_grounded():
    r = rs.correct(row("A1", "single", True, "Three years [1]. I do not know more."))
    assert r["grounded_corrected"] is True


def test_corrected_counts_differ_from_original_as_expected():
    rows = [
        rs.correct(row("U1", "near-miss", False, "I do not know [1].")),
        rs.correct(row("U2", "near-miss", False, "Up to 4 hours for blood [1].")),
        rs.correct(row("U3", "near-miss", False, "We don't have anything in the uploaded documents.", grounded=False, gate=True)),
    ]
    o = rs.metrics(rows, corrected=False)
    c = rs.metrics(rows, corrected=True)
    assert o["near_miss_declined_by_model_alone"] == (0, 3)
    assert c["near_miss_declined_by_model_alone"] == (1, 3)
    assert c["refused_by_gate"] == (1, 3)
    assert c["correct_refusal"] == (2, 3)


def test_a_refusal_no_longer_counts_as_citing_a_document():
    rows = [rs.correct(row("A1", "single", True, "I do not know [1].", cites=True))]
    assert rs.metrics(rows, corrected=True)["cites_a_correct_document"] == (0, 1)
    assert rs.metrics(rows, corrected=False)["cites_a_correct_document"] == (1, 1)


def test_rule_needs_ten_of_thirteen():
    assert rs.decide({"near_miss_declined_by_model_alone": (10, 13)})["outcome"] == "keep 0.33"
    assert rs.decide({"near_miss_declined_by_model_alone": (9, 13)})["outcome"] == "set 0.60"
