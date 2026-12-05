"""Fill the numbers in the README from the saved evaluation files.

    python eval/build_readme_results.py          # rewrite the generated blocks
    python eval/build_readme_results.py --check  # fail if the README is out of date

Every number in the README's "at a glance" and "results" blocks comes from:
    eval/results.json                      retrieval, gates, multi-document, retrieval latency
    eval/results_stress.json               the stress sets at the gate
    eval/results_e2e_t033.json             answers, token usage (saved end-to-end run)
    eval/results_e2e_t033_rescored.json    the corrected refusal counts

Nothing is typed by hand inside the markers. The text outside them is prose.
"""

import json
import sys
from pathlib import Path

EVAL = Path(__file__).resolve().parent
README = EVAL.parents[1] / "README.md"
sys.path.insert(0, str(EVAL))

from e2e_support import fmt_rate  # noqa: E402

METHODS = [
    ("dense", "Dense only (cosine)"),
    ("bm25", "BM25 only (whole corpus)"),
    ("hybrid_rrf", "Hybrid (dense + BM25, RRF)"),
    ("hybrid_rerank", "Hybrid + reranker"),
    ("production", "Hybrid + reranker + per-document cap (what the model sees)"),
]


def load(name: str) -> dict:
    return json.loads((EVAL / name).read_text())


def r_fmt(r: dict) -> str:
    return fmt_rate(r["k"], r["n"])


def glance(res: dict, resc: dict) -> str:
    ho = res["retrieval"]["heldout"]
    c = resc["corrected"]["heldout"]
    held = res["split"]["heldout"]
    total = res["split"]["dev"] + held
    refused = c["correct_refusal"]
    return "\n".join([
        f"- **Answers point to their source.** On {held} held-out questions "
        f"(from a set of {total}), {fmt_rate(*c['answered_with_citation'])} answerable "
        f"questions were answered with a citation, and "
        f"{fmt_rate(*c['multi_cites_every_document'])} multi-document answers cited "
        "every document they needed.",
        f"- **It says so when the documents do not cover a question.** "
        f"{fmt_rate(*refused)} unsupported held-out questions were declined: "
        f"{c['refused_by_gate'][0]} by the retrieval gate and "
        f"{c['refused_by_model'][0]} by the model. In-domain near-misses were "
        f"the hard case: {fmt_rate(*c['near_miss_declined_by_model_alone'])} "
        "were declined by the model on its own.",
        f"- **Hybrid search with a reranker finds the right passage.** The "
        f"labelled evidence was in the top 5 for "
        f"{r_fmt(ho['hybrid_rerank']['recall@5'])} held-out questions, against "
        f"{r_fmt(ho['dense']['recall@5'])} for dense search alone.",
    ])


def results(res: dict, resc: dict, e2e: dict, stress: dict) -> str:
    ho = res["retrieval"]["heldout"]
    cfg = res["config"]
    o, c = resc["original"]["heldout"], resc["corrected"]["heldout"]
    os_, cs = resc["original"]["stress"], resc["corrected"]["stress"]
    md = res["multidoc"]
    default = md["default"]
    row = next(
        x for x in md["heldout"]
        if (x["cap"], x["top_k"]) == (default["cap"], default["top_k"])
    )
    prev = next(x for x in md["heldout"] if (x["cap"], x["top_k"]) == (3, 5))
    tok = e2e["summary"]["heldout"]["groq_tokens_per_question"]
    tok_s = e2e["summary"]["stress"]["groq_tokens_per_question"]
    lat = res["latency_ms"]
    hw = res["hardware"]
    out = [
        f"All figures are from the held-out half of {res['split']['dev'] + res['split']['heldout']} "
        f"labelled questions ({res['split']['heldout_answerable']} answerable, "
        f"{res['split']['heldout_unanswerable']} unanswerable), over five public documents "
        f"({res['corpus']['chunks']} chunks). Settings were chosen on the other half. "
        "Rates are count/total with a 95% Wilson interval.",
        "",
        "### Retrieval: does the right passage come back?",
        "",
        "| Method | Recall@5 | MRR | Multi-document: every document in top 5 |",
        "| --- | --- | --- | --- |",
    ]
    for key, label in METHODS:
        d = ho[key]
        name = label.replace(
            "per-document cap",
            f"cap {cfg['per_document_cap']}, top {cfg['top_k']}",
        ) if key == "production" else label
        out.append(
            f"| {name} | {r_fmt(d['recall@5'])} | {d['mrr']:.3f} | "
            f"{r_fmt(d['multi_all_docs@5'])} |"
        )
    out += [
        "",
        "### Honest refusals: gate and model, original and corrected metric",
        "",
        "Held-out. \"Original\" counts an answer as grounded whenever it cites "
        "a source. \"Corrected\" also treats an answer that opens with an "
        "explicit refusal (\"I do not know ...\") as a refusal. The correction "
        "was made after we saw the answers; see `DECISIONS.md`.",
        "",
        "| Metric | Original | Corrected |",
        "| --- | --- | --- |",
        f"| Unsupported questions declined | {fmt_rate(*o['correct_refusal'])} | {fmt_rate(*c['correct_refusal'])} |",
        f"| ...declined by the retrieval gate | {fmt_rate(*o['refused_by_gate'])} | {fmt_rate(*c['refused_by_gate'])} |",
        f"| ...declined by the model | {fmt_rate(*o['refused_by_model'])} | {fmt_rate(*c['refused_by_model'])} |",
        f"| In-domain near-misses declined by the model alone | {fmt_rate(*o['near_miss_declined_by_model_alone'])} | {fmt_rate(*c['near_miss_declined_by_model_alone'])} |",
        f"| Answerable questions wrongly refused | {fmt_rate(*o['false_refusal'])} | {fmt_rate(*c['false_refusal'])} |",
        f"| Short, covered questions wrongly refused (stress set A) | {fmt_rate(*os_['false_refusal'])} | {fmt_rate(*cs['false_refusal'])} |",
        "",
        "### Answers: citations and cost",
        "",
        "From one end-to-end run with real model calls at the current "
        "settings. We did not grade answer wording automatically; the answers "
        "are saved in `backend/eval/results_e2e_t033.json` for reading.",
        "",
        "| Metric (held-out) | Value |",
        "| --- | --- |",
        f"| Answerable questions answered with a citation | {fmt_rate(*c['answered_with_citation'])} |",
        f"| Answers citing a correct document | {fmt_rate(*c['cites_a_correct_document'])} |",
        f"| Multi-document answers citing every expected document | {fmt_rate(*c['multi_cites_every_document'])} |",
        f"| Follow-ups the query rewrite changed | {r_fmt(e2e['summary']['heldout']['followups_rewritten'])} |",
        f"| Model tokens per question, prompt (median / p95) | {tok['prompt_median']:.0f} / {tok['prompt_p95']:.0f} |",
        f"| Model tokens per question, completion (median / p95) | {tok['completion_median']:.0f} / {tok['completion_p95']:.0f} |",
        f"| Same, stress set (prompt median / completion median) | {tok_s['prompt_median']:.0f} / {tok_s['completion_median']:.0f} |",
        "",
        f"With a per-document cap of {default['cap']} and top {default['top_k']}, "
        f"the chunks sent to the model held every required document for "
        f"{r_fmt(row['multi_all_docs'])} held-out multi-document questions, "
        f"against {r_fmt(prev['multi_all_docs'])} with the earlier cap 3 and top 5. "
        "End-to-end latency was not measured (see below). Retrieval alone "
        f"(embed, search, fuse, rerank; no model call) took a median of "
        f"{lat['median'] / 1000:.1f} s and p95 {lat['p95'] / 1000:.1f} s on a CPU-only "
        f"{hw['machine']} {hw['platform'].split('-')[0]} machine, so a newer machine will be faster.",
    ]
    return "\n".join(out)


def gaps(res: dict, e2e: dict, stress: dict) -> str:
    sa = next(r for r in stress["stress_b"] if r["question"] == "Is there a home office budget?")
    thr = res["config"]["rerank_threshold"]
    refused_rows = [
        r for r in e2e["rows"]
        if r["set"] == "heldout" and r["answerable"] and not r["grounded"]
    ]
    a23 = next((r for r in refused_rows if r["id"] == "A23"), None)
    held = res["split"]["heldout"]
    return "\n".join([
        f"- **Small sets.** Held-out has {held} questions. One question moves a "
        "rate by 2 to 8 points, and the intervals above show how wide that is. "
        f"The {res['split']['dev'] + held} questions are about policy and "
        "procedure text and were labelled by us.",
        "- **No end-to-end latency.** The timings from the end-to-end run "
        "included our own pacing waits, so we do not report them. Latency "
        "with the model call is not measured.",
        "- **One end-to-end run.** A second run at a stricter threshold (0.70) "
        "stopped on the model provider's daily quota and was not completed. "
        "We do not use or cite it.",
        f"- **A vocabulary gap.** \"Is there a home office budget?\" scores "
        f"{sa['rerank_top1']:.3f} against a gate of {thr}, a margin of "
        f"{sa['rerank_top1'] - thr:.3f}, because the sample handbook says "
        "\"stipend\", not \"budget\". Natural phrasing that misses the "
        "document's vocabulary can be refused.",
        ("- **One wrongly refused answerable question.** " + a23["id"] + ": \"" + a23["question"]
         + "\" got \"I do not know\" from the model although the evidence "
         "reached it. See `DECISIONS.md`.") if a23 else
        "- **No wrongly refused held-out question in the saved run.**",
        "- **Answer wording is not graded.** Citations are checked against "
        "labelled evidence; whether each sentence is right was not scored.",
    ])


BLOCKS = {
    "GLANCE": lambda d: glance(d["res"], d["resc"]),
    "RESULTS": lambda d: results(d["res"], d["resc"], d["e2e"], d["stress"]),
    "GAPS": lambda d: gaps(d["res"], d["e2e"], d["stress"]),
}


def render(text: str, data: dict) -> str:
    for name, build in BLOCKS.items():
        begin, end = f"<!-- {name}:BEGIN -->", f"<!-- {name}:END -->"
        a, b = text.index(begin) + len(begin), text.index(end)
        text = text[:a] + "\n" + build(data) + "\n" + text[b:]
    return text


def main() -> None:
    data = {
        "res": load("results.json"),
        "resc": load("results_e2e_t033_rescored.json"),
        "e2e": load("results_e2e_t033.json"),
        "stress": load("results_stress.json"),
    }
    current = README.read_text()
    updated = render(current, data)
    if "--check" in sys.argv:
        if updated != current:
            sys.exit("README numbers are out of date. Run: python eval/build_readme_results.py")
        print("README numbers match the saved evaluation files.")
        return
    README.write_text(updated)
    print("README updated.")


if __name__ == "__main__":
    main()
