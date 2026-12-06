"""Gate-level check on the stress set (no API key, no model call).

    python eval/run_stress.py

Applies Rule 3 and its amendment in eval/PROTOCOL.md: at each candidate
threshold, how many of the 22 short, underspecified but covered questions
(stress A on the evaluation documents, stress B on the bundled sample
documents) does the gate refuse? Writes eval/results_stress.json and eval/RESULTS_STRESS.md.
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
MAX_REFUSED = 2


def check(questions: list[dict], docs: list[Path], session: str) -> list[dict]:
    """Score every question against a corpus ingested into its own session."""
    ev.SESSION = session
    for path in docs:
        pipeline.ingest(session, path.name, path.read_bytes())
    chunks = ev.load_chunks()
    bm25 = BM25Okapi([retrieval._tokenize(c.text) for c in chunks])
    rows = []
    for q in questions:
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
    return rows


def table_for(rows: list[dict]) -> list[dict]:
    out = []
    for t in CANDIDATES:
        refused = sum(ev.refused(r["_sig"], t) for r in rows)
        out.append({"threshold": t, "refused": ev.rate(refused, len(rows))})
    return out


def main() -> None:
    a_questions = json.loads((EVAL_DIR / "questions_stress.json").read_text())
    b_questions = json.loads((EVAL_DIR / "questions_stress_samples.json").read_text())
    a_rows = check(a_questions, sorted((EVAL_DIR / "docs").iterdir()), "stress_a")
    sample_dir = EVAL_DIR.parent / "app" / "sample_docs"
    b_rows = check(b_questions, sorted(sample_dir.iterdir()), "stress_b")
    all_rows = a_rows + b_rows

    tables = {"A": table_for(a_rows), "B": table_for(b_rows), "combined": table_for(all_rows)}
    for row in tables["combined"]:
        row["passes_rule"] = row["refused"]["k"] <= MAX_REFUSED
    passing = [r["threshold"] for r in tables["combined"] if r["passes_rule"]]
    chosen = max(passing) if passing else None
    for r in all_rows:
        del r["_sig"]
    results = {
        "generated": date.today().isoformat(),
        "git_sha": ev.git_sha(),
        "rule": f"highest of {CANDIDATES} with at most {MAX_REFUSED} of "
                f"{len(all_rows)} refused (stress A + B); subject to the "
                "end-to-end exception in PROTOCOL.md",
        "tables": tables,
        "gate_only_choice": chosen,
        "stress_a": a_rows,
        "stress_b": b_rows,
    }
    (EVAL_DIR / "results_stress.json").write_text(json.dumps(results, indent=2))

    md = [
        "# Stress sets: gate-level results",
        "",
        f"Generated {results['generated']} by `eval/run_stress.py`. Stress A is "
        f"{len(a_rows)} short questions about the evaluation documents "
        f"(section-heading words). Stress B is {len(b_rows)} natural, "
        "underspecified questions about the bundled sample documents. All are "
        "answerable, so a refusal is a false refusal. Rule 3 and its amendment "
        "are in `eval/PROTOCOL.md`. Counts with 95% Wilson intervals.",
        "",
        "| Rerank threshold | Stress A refused | Stress B refused | "
        f"Combined refused (rule: at most {MAX_REFUSED} of {len(all_rows)}) | Within the rule |",
        "| --- | --- | --- | --- | --- |",
    ]
    for ra, rb, rc in zip(tables["A"], tables["B"], tables["combined"]):
        md.append(
            f"| {rc['threshold']:.2f} | {ev.fmt(ra['refused'])} | "
            f"{ev.fmt(rb['refused'])} | {ev.fmt(rc['refused'])} | "
            f"{'yes' if rc['passes_rule'] else 'no'} |"
        )
    md += [
        "",
        "By the gate alone, the highest candidate within the rule is "
        f"**{chosen if chosen is None else format(chosen, '.2f')}**. The "
        "end-to-end exception in the protocol can still keep 0.33.",
        "",
    ]
    for title, rows in (("Stress B (sample documents)", b_rows), ("Stress A (evaluation documents)", a_rows)):
        md += [
            f"### {title}",
            "",
            "| Question | Cosine | Top rerank score | Refused at 0.33 / 0.50 / 0.60 / 0.70 | Evidence in top 5 |",
            "| --- | --- | --- | --- | --- |",
        ]
        for r in rows:
            flags = " / ".join(
                "refused" if r["rerank_top1"] < t else "ok" for t in CANDIDATES
            )
            md.append(
                f"| {r['question']} | {r['cosine_top1']} | {r['rerank_top1']} | "
                f"{flags} | {'yes' if r['retrieved_evidence'] else 'no'} |"
            )
        md.append("")
    (EVAL_DIR / "RESULTS_STRESS.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
