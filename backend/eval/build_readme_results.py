"""Fill the numbers in the README from the saved evaluation files.

    python eval/build_readme_results.py          # rewrite the generated blocks
    python eval/build_readme_results.py --check  # fail if the README is out of date

Every number in the generated blocks of README.md and DECISIONS.md comes from:
    eval/analysis_a23.json                 why one question was refused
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
    a23 = load("analysis_a23.json")
    assert not any(a23["evidence_in_reranked_pool"]), "analysis no longer supports the claim"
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
        (
            f"- **One wrongly refused answerable question, and the cause was retrieval.** "
            f"{a23['id']}: \"{a23['question']}\" got \"I do not know\" from the model. "
            f"Neither labelled passage was among the {a23['pool_size']} candidates the "
            f"reranker saw, so none of the {len(a23['sent_to_model'])} chunks sent to the "
            "model held it, and its refusal was right for what it was given. The "
            "question's wording (\"letting an attacker keep access\") shares few words "
            "with the passages. See `DECISIONS.md`."
        ),
        "- **Answer wording is not graded.** Citations are checked against "
        "labelled evidence; whether each sentence is right was not scored.",
    ])


# -- DECISIONS.md evidence ---------------------------------------------------

def d_hybrid(res: dict) -> str:
    ho, dv = res["retrieval"]["heldout"], res["retrieval"]["dev"]
    return "\n".join([
        "Recall@5 on the labelled evidence (count/total, 95% interval):",
        "",
        "| Method | Held-out | Dev |",
        "| --- | --- | --- |",
        *[
            f"| {label} | {r_fmt(ho[k]['recall@5'])} | {r_fmt(dv[k]['recall@5'])} |"
            for k, label in METHODS[:3]
        ],
        "",
        f"MRR on held-out: dense {ho['dense']['mrr']:.3f}, BM25 {ho['bm25']['mrr']:.3f}, "
        f"hybrid {ho['hybrid_rrf']['mrr']:.3f}. Multi-document questions with "
        f"every required document in the top 5: dense {r_fmt(ho['dense']['multi_all_docs@5'])}, "
        f"hybrid {r_fmt(ho['hybrid_rrf']['multi_all_docs@5'])} (held-out).",
        "",
        f"The honest reading: hybrid beats dense-only on both halves "
        f"({dv['dense']['recall@5']['k']} to {dv['hybrid_rrf']['recall@5']['k']} of "
        f"{dv['dense']['recall@5']['n']} on dev, {ho['dense']['recall@5']['k']} to "
        f"{ho['hybrid_rrf']['recall@5']['k']} of {ho['dense']['recall@5']['n']} on held-out), "
        f"but the gain is modest and the intervals overlap. On dev, BM25 alone "
        f"({dv['bm25']['recall@5']['k']} of {dv['bm25']['recall@5']['n']}) was ahead of hybrid, "
        "which is a reminder that exact words matter a lot in policy text.",
    ])


def d_rerank(res: dict) -> str:
    ho, dv = res["retrieval"]["heldout"], res["retrieval"]["dev"]
    return "\n".join([
        "| Step | Held-out recall@5 | Held-out MRR | Dev recall@5 | Dev MRR |",
        "| --- | --- | --- | --- | --- |",
        f"| Hybrid (RRF) | {r_fmt(ho['hybrid_rrf']['recall@5'])} | {ho['hybrid_rrf']['mrr']:.3f} | "
        f"{r_fmt(dv['hybrid_rrf']['recall@5'])} | {dv['hybrid_rrf']['mrr']:.3f} |",
        f"| Hybrid + reranker | {r_fmt(ho['hybrid_rerank']['recall@5'])} | {ho['hybrid_rerank']['mrr']:.3f} | "
        f"{r_fmt(dv['hybrid_rerank']['recall@5'])} | {dv['hybrid_rerank']['mrr']:.3f} |",
        "",
        "The reranker's gain is clear on dev and small on held-out, where "
        f"MRR is unchanged ({ho['hybrid_rrf']['mrr']:.3f} to {ho['hybrid_rerank']['mrr']:.3f}). "
        "We did not compare it with any other reranker.",
    ])


def d_chunk(res: dict) -> str:
    cfg = res["config"]
    quotes = 0
    for name in ("questions.json", "questions_stress.json", "questions_stress_samples.json"):
        quotes += sum(len(q["evidence"]) for q in load(name))
    return (
        f"The chunks are {cfg['chunk_size']} characters with {cfg['chunk_overlap']} of overlap, "
        f"which gives {res['corpus']['chunks']} chunks over the five evaluation documents. "
        f"We did not run a chunk-size ablation. The one result that bears on it is "
        f"that all {quotes} labelled evidence quotes (checked by `eval/check_questions.py`) "
        "fall inside a single chunk, so these sizes did not split a short fact in two. "
        "Whether smaller or larger chunks retrieve better is untested."
    )


def d_cap(res: dict, e2e: dict) -> str:
    md = res["multidoc"]
    d = md["default"]
    pick = lambda rows, cap, k: next(r for r in rows if (r["cap"], r["top_k"]) == (cap, k))  # noqa: E731
    cur_h, old_h = pick(md["heldout"], d["cap"], d["top_k"]), pick(md["heldout"], 3, 5)
    cur_d, old_d = pick(md["dev"], d["cap"], d["top_k"]), pick(md["dev"], 3, 5)
    tok = e2e["summary"]["heldout"]["groq_tokens_per_question"]
    return "\n".join([
        "| Setting | Multi-document: every document in context | All answerable: recall |",
        "| --- | --- | --- |",
        f"| Earlier default, cap 3 and top 5, held-out | {r_fmt(old_h['multi_all_docs'])} | {r_fmt(old_h['overall_recall'])} |",
        f"| Current default, cap {d['cap']} and top {d['top_k']}, held-out | {r_fmt(cur_h['multi_all_docs'])} | {r_fmt(cur_h['overall_recall'])} |",
        f"| Earlier default, dev | {r_fmt(old_d['multi_all_docs'])} | {r_fmt(old_d['overall_recall'])} |",
        f"| Current default, dev | {r_fmt(cur_d['multi_all_docs'])} | {r_fmt(cur_d['overall_recall'])} |",
        "",
        f"Seven multi-document questions per half is very little: one question is "
        f"{100 / old_h['multi_all_docs']['n']:.0f} points. The gain is real in the data "
        "and fragile as evidence. Sending 8 chunks costs more model tokens: held-out "
        f"prompts had a median of {tok['prompt_median']:.0f} and a p95 of {tok['prompt_p95']:.0f} tokens. "
        "We did not measure token use at top 5, so we cannot state the exact increase.",
    ])


def d_threshold(res: dict, resc: dict, stress: dict) -> str:
    g = res["gates"]
    ho_def, ho_ch = g["heldout_at_default"], g["heldout_at_chosen"]
    tables = stress["tables"]

    def row(t: float, which: str) -> dict:
        return next(r for r in tables[which] if abs(r["threshold"] - t) < 1e-9)

    o, c = resc["original"]["heldout"], resc["corrected"]["heldout"]
    sa = next(r for r in stress["stress_b"] if r["question"] == "Is there a home office budget?")
    thr = res["config"]["rerank_threshold"]
    lines = [
        f"1. **Rule 1 (dev sweep).** Fixed in advance, on dev: the threshold that "
        f"maximises correct refusal subject to at most 5% false refusal. It picked "
        f"{g['chosen']['threshold']:.2f}. On held-out that refused "
        f"{r_fmt(ho_ch['correct_refusal'])} unsupported questions against "
        f"{r_fmt(ho_def['correct_refusal'])} at {thr}, with {r_fmt(ho_ch['false_refusal'])} "
        "false refusals.",
        "2. **A warning sign.** Before acting on it, an ad-hoc check on the "
        "bundled sample documents showed a clearly covered question, \"What happens "
        "on my first day?\", scoring 0.578. That would be refused at 0.70.",
        f"3. **Stress sets.** Stress A (short questions from section headings) "
        f"was too easy: {r_fmt(row(0.70, 'A')['refused'])} refused at 0.70. Stress B "
        "(natural questions about the sample documents, written after the 0.578 "
        "was seen, which we say in the protocol) reproduced the problem. Refused "
        f"at 0.33 / 0.50 / 0.60 / 0.70: {r_fmt(row(0.33, 'B')['refused'])} / "
        f"{r_fmt(row(0.50, 'B')['refused'])} / {r_fmt(row(0.60, 'B')['refused'])} / "
        f"{r_fmt(row(0.70, 'B')['refused'])}.",
        f"4. **The literal outcome of the pre-registered rule.** The end-to-end "
        f"run at {thr} counted {r_fmt(dict(zip('kn', o['near_miss_declined_by_model_alone'])))} "
        "in-domain near-misses as declined by the model alone. The exception "
        f"needed at least 10 of 13, so by the rule as written the final threshold "
        f"was the highest candidate within 2 of 22 stress false refusals: "
        f"{stress['gate_only_choice']:.2f}.",
        "5. **The metric defect.** That count treated an answer as declined only "
        "if it was reported as not grounded, and the pipeline reports an answer "
        "as grounded whenever it cites a source. Three of the four near-misses it "
        "counted as answered were explicit refusals that still cited something, "
        "for example \"I do not know the phone number ... [1]\".",
        f"6. **The correction, disclosed as post-hoc.** We fixed a list of refusal "
        "openings, recorded it in `backend/eval/PROTOCOL.md` before rescoring, and "
        f"rescored the saved answers with no new API calls: "
        f"{r_fmt(dict(zip('kn', c['near_miss_declined_by_model_alone'])))} declined. We "
        "made this correction after seeing the answers, which is why we show both "
        "counts everywhere.",
        f"7. **Final value: {thr}.** With the corrected count at or above 10 of 13, "
        "the exception applies and the threshold stays. A stricter gate is not "
        "needed to make near-misses decline, and it refuses natural, covered "
        "questions. The product also now returns such an answer as not grounded, "
        "with no citations.",
        f"8. **The remaining margin.** \"Is there a home office budget?\" scores "
        f"{sa['rerank_top1']:.3f} against {thr}, a margin of {sa['rerank_top1'] - thr:.3f}, "
        "because the sample handbook says \"stipend\". A different phrasing could "
        "fall under the gate.",
    ]
    return "\n".join(lines)


def d_a23(a23: dict) -> str:
    docs = ", ".join(e["doc"] for e in a23["evidence"])
    held = sum(1 for m in a23["sent_to_model"] if m["holds_evidence"])
    return (
        f"The question was \"{a23['question']}\" and it needs one passage from each of "
        f"{docs}. The model answered \"{a23['model_answer']}\". We checked what "
        f"it was given: of the {len(a23['sent_to_model'])} chunks sent to it, {held} held "
        f"either passage, and neither passage was even among the {a23['pool_size']} "
        f"candidates the reranker scored. The reranker's top score for the "
        f"irrelevant chunks was still {a23['rerank_top_score']}, well above the gate, "
        "so the gate could not have caught this."
    )


BLOCKS = {
    "GLANCE": lambda d: glance(d["res"], d["resc"]),
    "RESULTS": lambda d: results(d["res"], d["resc"], d["e2e"], d["stress"]),
    "GAPS": lambda d: gaps(d["res"], d["e2e"], d["stress"]),
}


DBLOCKS = {
    "D_HYBRID": lambda d: d_hybrid(d["res"]),
    "D_RERANK": lambda d: d_rerank(d["res"]),
    "D_CHUNK": lambda d: d_chunk(d["res"]),
    "D_CAP": lambda d: d_cap(d["res"], d["e2e"]),
    "D_THRESHOLD": lambda d: d_threshold(d["res"], d["resc"], d["stress"]),
    "D_A23": lambda d: d_a23(load("analysis_a23.json")),
}


def render(text: str, data: dict, blocks: dict = BLOCKS) -> str:
    for name, build in blocks.items():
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
    targets = [(README, BLOCKS), (README.parent / "DECISIONS.md", DBLOCKS)]
    stale = []
    for path, blocks in targets:
        current = path.read_text()
        updated = render(current, data, blocks)
        if "--check" in sys.argv:
            if updated != current:
                stale.append(path.name)
        else:
            path.write_text(updated)
    if "--check" in sys.argv:
        if stale:
            sys.exit(f"Out of date: {', '.join(stale)}. Run: python eval/build_readme_results.py")
        print("README.md and DECISIONS.md numbers match the saved evaluation files.")
        return
    print("README.md and DECISIONS.md updated.")


if __name__ == "__main__":
    main()
