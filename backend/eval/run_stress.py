"""Gate-level check on the stress set (no API key, no model call).

    python eval/run_stress.py

Applies Rule 3 in eval/PROTOCOL.md: at each candidate threshold, how many of
the 12 short, underspecified but covered questions does the gate refuse?
Writes eval/results_stress.json and eval/RESULTS_STRESS.md.
"""

import json
import sys
from datetime import date
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))

import run_eval as ev  # noqa: E402
from rank_bm25 import BM25Okapi  # noqa: E402

from app.rag import pipeline, retrieval  # noqa: E402

CANDIDATES = [0.33, 0.50, 0.60, 0.70]
MAX_REFUSED = 1


def main() -> None:
    stress = json.loads((EVAL_DIR / "questions_stress.json").read_text())
    for path in sorted((EVAL_DIR / "docs").iterdir()):
        pipeline.ingest(ev.SESSION, path.name, path.read_bytes())
    chunks = ev.load_chunks()
    bm25 = BM25Okapi([retrieval._tokenize(c.text) for c in chunks])

    rows = []
    for q in stress:
        sig = ev.collect(q["question"], chunks, bm25)
        rows.append({
            "id": q["id"], "question": q["question"],
            "cosine_top1": round(sig["cosine_top1"], 3),
            "rerank_top1": round(sig["rerank_top1"], 3),
            "retrieved_evidence": ev.hit_at(
                [m for m, _ in sig["reranked"]], q["evidence"], 5
            ),
            "_sig": sig,
        })
    table = []
    for t in CANDIDATES:
        refused = sum(ev.refused(r["_sig"], t) for r in rows)
        table.append({
            "threshold": t, "refused": ev.rate(refused, len(rows)),
            "passes_rule": refused <= MAX_REFUSED,
        })
    passing = [r["threshold"] for r in table if r["passes_rule"]]
    chosen = max(passing) if passing else None
    for r in rows:
        del r["_sig"]
    results = {
        "generated": date.today().isoformat(),
        "git_sha": ev.git_sha(),
        "rule": f"highest of {CANDIDATES} with at most {MAX_REFUSED} of "
                f"{len(rows)} refused; subject to the end-to-end exception "
                "in PROTOCOL.md",
        "table": table,
        "gate_only_choice": chosen,
        "questions": rows,
    }
    (EVAL_DIR / "results_stress.json").write_text(json.dumps(results, indent=2))
    md = [
        "# Stress set: gate-level results",
        "",
        f"Generated {results['generated']} by `eval/run_stress.py`. "
        f"{len(rows)} short, underspecified questions the documents cover, "
        "written from section headings before any run. A refusal here is a "
        "false refusal. Rule 3 in `eval/PROTOCOL.md`.",
        "",
        "| Rerank threshold | False refusals (refused / total, 95% interval) | "
        "Within the rule (at most 1) |",
        "| --- | --- | --- |",
    ]
    for r in table:
        md.append(
            f"| {r['threshold']:.2f} | {ev.fmt(r['refused'])} | "
            f"{'yes' if r['passes_rule'] else 'no'} |"
        )
    md += [
        "",
        "By the gate alone, the highest candidate within the rule is "
        f"**{chosen if chosen is None else format(chosen, '.2f')}**. The "
        "end-to-end exception in the protocol can still keep 0.33.",
        "",
        "| Question | Cosine | Rerank | Evidence in top 5 |",
        "| --- | --- | --- | --- |",
    ]
    for r in rows:
        md.append(
            f"| {r['question']} | {r['cosine_top1']} | {r['rerank_top1']} | "
            f"{'yes' if r['retrieved_evidence'] else 'no'} |"
        )
    md.append("")
    (EVAL_DIR / "RESULTS_STRESS.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
