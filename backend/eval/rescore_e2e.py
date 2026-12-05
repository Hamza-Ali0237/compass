"""Rescore a saved end-to-end run with the corrected refusal metric.

    python eval/rescore_e2e.py [--tag t033]

No API calls: it only reads the answers already saved in
results_e2e_<tag>.json. The original metric called an answer grounded whenever
it cited a source. The correction (PROTOCOL.md, the amendment to Rule 3) also
treats an answer whose first sentence matches the fixed refusal patterns as a
refusal. Writes results_e2e_<tag>_rescored.json and RESULTS_E2E_<tag>_rescored.md
with the original and corrected counts side by side, and applies the rule.
"""

import argparse
import json
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent))
sys.path.insert(0, str(EVAL_DIR))

from e2e_support import fmt_rate  # noqa: E402

from app.rag.refusal import is_refusal  # noqa: E402

RULE_MIN_DECLINED = 10  # of the 13 held-out near-misses


def correct(row: dict) -> dict:
    """The same row with grounded recomputed. A refusal is never grounded and
    cites nothing."""
    refusal = is_refusal(row["answer"])
    out = dict(row)
    out["refusal_pattern"] = refusal
    out["grounded_corrected"] = bool(row["grounded"]) and not refusal
    out["cites_any_corrected"] = bool(row["cites_any_expected_doc"]) and not refusal
    out["cites_all_corrected"] = bool(row["cites_expected_docs"]) and not refusal
    return out


def metrics(rows: list[dict], corrected: bool) -> dict:
    g = "grounded_corrected" if corrected else "grounded"
    any_key = "cites_any_corrected" if corrected else "cites_any_expected_doc"
    all_key = "cites_all_corrected" if corrected else "cites_expected_docs"
    ans = [r for r in rows if r["answerable"]]
    unans = [r for r in rows if not r["answerable"]]
    near = [r for r in unans if r["kind"] == "near-miss"]
    multi = [r for r in ans if r["kind"] == "multi"]

    def by_model(r: dict) -> bool:
        return (not r[g]) and not r["gate_refusal"]

    def n(items, pred) -> tuple[int, int]:
        return (sum(1 for r in items if pred(r)), len(items))

    return {
        "answered_with_citation": n(ans, lambda r: r[g]),
        "false_refusal": n(ans, lambda r: not r[g]),
        "correct_refusal": n(unans, lambda r: not r[g]),
        "refused_by_gate": n(unans, lambda r: r["gate_refusal"]),
        "refused_by_model": n(unans, by_model),
        "near_miss_declined_by_model_alone": n(near, by_model),
        "cites_a_correct_document": n(ans, lambda r: r[any_key]),
        "multi_cites_every_document": n(multi, lambda r: r[all_key]),
    }


LABELS = [
    ("answered_with_citation", "Answerable questions answered with a citation"),
    ("false_refusal", "False refusals (answerable, reported not grounded)"),
    ("correct_refusal", "Correct refusals (unanswerable, reported not grounded)"),
    ("refused_by_gate", "Unanswerable refused by the gate"),
    ("refused_by_model", "Unanswerable refused by the model"),
    ("near_miss_declined_by_model_alone", "Near-misses the model declined on its own (the Rule 3 test)"),
    ("cites_a_correct_document", "Answers citing a correct document"),
    ("multi_cites_every_document", "Multi-document answers citing every expected document"),
]


def decide(heldout_corrected: dict) -> dict:
    k, n = heldout_corrected["near_miss_declined_by_model_alone"]
    keep = k >= RULE_MIN_DECLINED
    return {
        "near_miss_declined": [k, n],
        "needed": RULE_MIN_DECLINED,
        "outcome": "keep 0.33" if keep else "set 0.60",
    }


def render(tag: str, original: dict, corrected: dict, changed: list[dict], decision: dict) -> str:
    out = [
        "# End-to-end results, rescored with the corrected refusal metric",
        "",
        f"From the saved answers in `results_e2e_{tag}.json`, by "
        "`eval/rescore_e2e.py`, with no API calls. This is a post-hoc correction "
        "of the pre-registered metric; see the amendment in `eval/PROTOCOL.md`. "
        "Original means grounded whenever a source was cited. Corrected also "
        "treats an answer whose first sentence matches the fixed refusal "
        "patterns as a refusal. Held-out is the headline. Counts with 95% "
        "Wilson intervals. Latency is not reported: the timings in this run "
        "included our own pacing waits and are not valid.",
        "",
    ]
    for name, title in (("heldout", "Held-out (headline)"), ("stress", "Stress set A")):
        out += [
            f"## {title}",
            "",
            "| Metric | Original | Corrected |",
            "| --- | --- | --- |",
        ]
        for key, label in LABELS:
            o = original[name][key]
            c = corrected[name][key]
            out.append(f"| {label} | {fmt_rate(*o)} | {fmt_rate(*c)} |")
        out.append("")
    k, n = decision["near_miss_declined"]
    out += [
        "## Rule outcome",
        "",
        f"Corrected held-out near-misses declined by the model alone: **{k} of {n}**. "
        f"The rule needs at least {decision['needed']} of {n}. Outcome: "
        f"**{decision['outcome']}**. (The literal pre-registered outcome, with "
        "the original metric, was 0.60.)",
        "",
        "## Answers whose status changed",
        "",
    ]
    if changed:
        out += ["| Question | Set | Original | Corrected |", "| --- | --- | --- | --- |"]
        for r in changed:
            out.append(
                f"| {r['id']}: {r['question'][:80]} | {r['set']} | grounded | "
                "refusal (not grounded) |"
            )
    else:
        out.append("None.")
    out.append("")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="t033")
    tag = parser.parse_args().tag
    saved = json.loads((EVAL_DIR / f"results_e2e_{tag}.json").read_text())
    rows = [correct(r) for r in saved["rows"]]
    original, corrected = {}, {}
    for name in ("heldout", "stress"):
        subset = [r for r in rows if r["set"] == name]
        original[name] = metrics(subset, corrected=False)
        corrected[name] = metrics(subset, corrected=True)
    changed = [r for r in rows if r["grounded"] and not r["grounded_corrected"]]
    decision = decide(corrected["heldout"])
    result = {
        "source": f"results_e2e_{tag}.json",
        "pattern_source": "backend/app/rag/refusal.py (fixed in PROTOCOL.md)",
        "original": original,
        "corrected": corrected,
        "decision": decision,
        "changed": [{"id": r["id"], "question": r["question"]} for r in changed],
    }
    (EVAL_DIR / f"results_e2e_{tag}_rescored.json").write_text(json.dumps(result, indent=2))
    md = render(tag, original, corrected, changed, decision)
    (EVAL_DIR / f"RESULTS_E2E_{tag}_rescored.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
