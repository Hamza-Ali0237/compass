"""Retrieval and gate evaluation. Needs no API key and makes no model call.

Usage (from backend/):  python eval/run_eval.py

It ingests the public documents in eval/docs into a temporary Chroma
directory, then measures:
  - retrieval ablations on the answerable questions (recall@5, MRR@10)
  - the honesty gates on the unanswerable ones (correct refusal) and on the
    answerable ones (false refusal), including a rerank-threshold sweep
  - retrieval latency (median and p95)
and writes eval/results.json and eval/RESULTS.md.

Threshold selection rule, fixed before looking at any result: the best
rerank threshold maximises balanced accuracy, (correct-refusal rate +
(1 - false-refusal rate)) / 2. Ties go to the lower false-refusal rate,
then to the value closest to the current default.

Follow-up questions are retrieved here with their hand-written standalone
rewrite. The real query rewrite needs the model, so it is measured by
eval/run_e2e.py instead.
"""

import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import date
from hashlib import sha256
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
BACKEND = EVAL_DIR.parent
sys.path.insert(0, str(BACKEND))

# Must be set before app.config is imported.
_tmp = tempfile.mkdtemp(prefix="compass-eval-")
os.environ["COMPASS_VECTOR_DIR"] = _tmp

from rank_bm25 import BM25Okapi  # noqa: E402

from app.config import settings  # noqa: E402
from app.rag import embeddings, pipeline, rerank, retrieval, store  # noqa: E402
from app.rag.store import Match  # noqa: E402

SESSION = "eval"
K = 5
MRR_CUTOFF = 10
SWEEP = [0.20, 0.25, 0.30, 0.33, 0.35, 0.40, 0.45, 0.50]
DEFAULT_T = settings.rerank_threshold
METHODS = ["dense", "bm25", "hybrid_rrf", "hybrid_rerank", "production"]
LABELS = {
    "dense": "Dense only (cosine)",
    "bm25": "BM25 only (full corpus)",
    "hybrid_rrf": "Hybrid (dense + BM25, RRF)",
    "hybrid_rerank": "Hybrid + reranker",
    "production": "Hybrid + reranker + per-document cap (what the model sees)",
}


def norm(text: str) -> str:
    return " ".join(text.split())


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True,
            cwd=BACKEND,
        )
        return out.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def load_chunks() -> list[Match]:
    data = store._collection(SESSION).get(include=["documents", "metadatas"])
    return [
        Match(text=t, filename=m["filename"], page=None, section=None, score=0.0)
        for t, m in zip(data["documents"], data["metadatas"])
    ]


def relevant(match: Match, evidence: list[dict]) -> int | None:
    """Index of the evidence item this chunk satisfies, else None."""
    for i, ev in enumerate(evidence):
        if match.filename == ev["doc"] and norm(ev["quote"]) in norm(match.text):
            return i
    return None


def validate_quotes(questions: list[dict], chunks: list[Match]) -> None:
    missing = [
        f"{q['id']}: {ev['doc']}: {ev['quote'][:70]}"
        for q in questions
        for ev in q["evidence"]
        if not any(relevant(c, [ev]) is not None for c in chunks)
    ]
    if missing:
        sys.exit("Evidence quotes not found in any chunk:\n" + "\n".join(missing))


def rankings(query: str, all_chunks: list[Match], bm25: BM25Okapi) -> dict:
    """Ranked chunk lists for each ablation, plus the gate signals."""
    qvec = embeddings.embed_query(query)
    dense = store.search(SESSION, qvec, settings.hybrid_candidates).matches
    lex_scores = bm25.get_scores(retrieval._tokenize(query))
    by_lex = sorted(range(len(all_chunks)), key=lambda i: -lex_scores[i])
    fused = retrieval.fuse(
        dense, query, settings.rerank_candidates, settings.rrf_k
    )
    reranked = rerank.rerank(query, fused, settings.rerank_candidates)
    production = retrieval.select_diverse(
        reranked, settings.top_k, settings.per_document_cap
    )
    return {
        "dense": dense,
        "bm25": [all_chunks[i] for i in by_lex],
        "hybrid_rrf": fused,
        "hybrid_rerank": [m for m, _ in reranked],
        "production": production,
        "cosine_top1": dense[0].score if dense else 0.0,
        "rerank_top1": reranked[0][1] if reranked else 0.0,
    }


def score_ranking(ranked: list[Match], evidence: list[dict]) -> dict:
    top = ranked[:MRR_CUTOFF]
    first = next(
        (r for r, m in enumerate(top, 1) if relevant(m, evidence) is not None),
        None,
    )
    covered = {relevant(m, evidence) for m in ranked[:K]} - {None}
    return {
        "hit": first is not None and first <= K,
        "rr": 1.0 / first if first else 0.0,
        "all_docs_covered": len(covered) == len(evidence),
    }


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1)))]


def refused(sig: dict, threshold: float) -> bool:
    """Gate-level refusal exactly as pipeline.answer decides it."""
    if sig["cosine_top1"] < settings.score_threshold:
        return True
    return sig["rerank_top1"] < threshold


def main() -> None:
    questions = json.loads((EVAL_DIR / "questions.json").read_text())
    docs_dir = EVAL_DIR / "docs"
    doc_hashes = {}
    for path in sorted(docs_dir.iterdir()):
        data = path.read_bytes()
        doc_hashes[path.name] = sha256(data).hexdigest()
        pipeline.ingest(SESSION, path.name, data)

    chunks = load_chunks()
    validate_quotes(questions, chunks)
    bm25 = BM25Okapi([retrieval._tokenize(c.text) for c in chunks])

    # Warm both models, then measure.
    for q in questions[:3]:
        rankings(q.get("standalone", q["question"]), chunks, bm25)

    signals: dict[str, dict] = {}
    timings: list[float] = []
    for _ in range(3):
        for q in questions:
            query = q.get("standalone", q["question"])
            start = time.perf_counter()
            sig = rankings(query, chunks, bm25)
            timings.append((time.perf_counter() - start) * 1000)
            signals[q["id"]] = sig

    answerable = [q for q in questions if q["answerable"]]
    unanswerable = [q for q in questions if not q["answerable"]]

    # Retrieval metrics, overall and per question kind.
    per_method: dict[str, dict] = {}
    for method in METHODS:
        rows = {
            q["id"]: score_ranking(signals[q["id"]][method], q["evidence"])
            for q in answerable
        }

        def summarise(ids: list[str]) -> dict:
            sel = [rows[i] for i in ids]
            return {
                "n": len(sel),
                "recall@5": sum(r["hit"] for r in sel) / len(sel),
                "mrr@10": sum(r["rr"] for r in sel) / len(sel),
            }

        kinds = sorted({q["kind"] for q in answerable})
        multi = [q["id"] for q in answerable if q["kind"] == "multi"]
        per_method[method] = {
            "overall": summarise([q["id"] for q in answerable]),
            "by_kind": {
                k: summarise([q["id"] for q in answerable if q["kind"] == k])
                for k in kinds
            },
            "multi_all_docs_in_top5": sum(
                rows[i]["all_docs_covered"] for i in multi
            ) / len(multi),
            "missed": [i for i, r in rows.items() if not r["hit"]],
        }

    # Honesty gates.
    sweep = []
    for t in SWEEP:
        correct = sum(refused(signals[q["id"]], t) for q in unanswerable)
        false = sum(refused(signals[q["id"]], t) for q in answerable)
        c_rate = correct / len(unanswerable)
        f_rate = false / len(answerable)
        sweep.append({
            "threshold": t,
            "correct_refusal": c_rate,
            "false_refusal": f_rate,
            "balanced_accuracy": (c_rate + (1 - f_rate)) / 2,
        })
    best = min(
        sweep,
        key=lambda s: (
            -s["balanced_accuracy"], s["false_refusal"],
            abs(s["threshold"] - DEFAULT_T),
        ),
    )
    at_default = next(s for s in sweep if s["threshold"] == DEFAULT_T)
    pregate_unans = sum(
        signals[q["id"]]["cosine_top1"] < settings.score_threshold
        for q in unanswerable
    )
    pregate_ans = sum(
        signals[q["id"]]["cosine_top1"] < settings.score_threshold
        for q in answerable
    )
    scores = {
        "answerable_rerank_top1": sorted(
            round(signals[q["id"]]["rerank_top1"], 3) for q in answerable
        ),
        "unanswerable_rerank_top1": sorted(
            round(signals[q["id"]]["rerank_top1"], 3) for q in unanswerable
        ),
    }
    unans_detail = [
        {
            "id": q["id"], "kind": q["kind"], "question": q["question"],
            "cosine_top1": round(signals[q["id"]]["cosine_top1"], 3),
            "rerank_top1": round(signals[q["id"]]["rerank_top1"], 3),
            "refused_at_default": refused(signals[q["id"]], DEFAULT_T),
        }
        for q in unanswerable
    ]
    false_refused = [
        {
            "id": q["id"], "question": q["question"],
            "cosine_top1": round(signals[q["id"]]["cosine_top1"], 3),
            "rerank_top1": round(signals[q["id"]]["rerank_top1"], 3),
        }
        for q in answerable if refused(signals[q["id"]], DEFAULT_T)
    ]

    results = {
        "generated": date.today().isoformat(),
        "git_sha": git_sha(),
        "hardware": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "config": {
            "embedding_model": settings.embedding_model,
            "reranker_model": settings.reranker_model,
            "chunk_size": settings.chunk_size,
            "chunk_overlap": settings.chunk_overlap,
            "top_k": settings.top_k,
            "hybrid_candidates": settings.hybrid_candidates,
            "rerank_candidates": settings.rerank_candidates,
            "rrf_k": settings.rrf_k,
            "per_document_cap": settings.per_document_cap,
            "score_threshold": settings.score_threshold,
            "rerank_threshold": DEFAULT_T,
        },
        "corpus": {"documents": doc_hashes, "chunks": len(chunks)},
        "questions": {
            "answerable": len(answerable),
            "unanswerable": len(unanswerable),
            "by_kind": {
                k: sum(1 for q in questions if q["kind"] == k)
                for k in sorted({q["kind"] for q in questions})
            },
        },
        "retrieval": per_method,
        "gates": {
            "selection_rule": "max balanced accuracy; ties: lower false "
                              "refusal, then closest to default",
            "sweep": sweep,
            "best": best,
            "at_default": at_default,
            "pregate_refusals": {
                "unanswerable": pregate_unans, "answerable": pregate_ans,
                "threshold": settings.score_threshold,
            },
            "rerank_top1_scores": scores,
            "unanswerable_detail": unans_detail,
            "false_refusals_at_default": false_refused,
        },
        "latency_ms": {
            "what": "embed query + Chroma search + BM25 fuse + rerank + "
                    "per-document cap; no model call",
            "samples": len(timings),
            "median": statistics.median(timings),
            "p95": percentile(timings, 95),
        },
    }
    (EVAL_DIR / "results.json").write_text(json.dumps(results, indent=2))
    (EVAL_DIR / "RESULTS.md").write_text(render(results))
    print((EVAL_DIR / "RESULTS.md").read_text())


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def render(r: dict) -> str:
    q = r["questions"]
    out = [
        "# Evaluation results (retrieval and gates, no model calls)",
        "",
        f"Generated {r['generated']} by `eval/run_eval.py` at commit "
        f"`{r['git_sha'][:10]}`. Raw numbers: `eval/results.json`.",
        "",
        f"Corpus: {len(r['corpus']['documents'])} public documents, "
        f"{r['corpus']['chunks']} chunks (see `eval/SOURCES.md`). "
        f"Questions: {q['answerable']} answerable "
        f"({', '.join(f'{v} {k}' for k, v in q['by_kind'].items() if k in ('single', 'multi', 'followup'))}) "
        f"and {q['unanswerable']} unanswerable "
        f"({q['by_kind'].get('near-miss', 0)} in-domain near-misses, "
        f"{q['by_kind'].get('off-topic', 0)} off-topic).",
        "",
        "## Retrieval ablations",
        "",
        "A question counts as a hit when one of the top 5 chunks contains "
        "its labelled evidence quote from the right document. MRR is "
        f"computed over the top {MRR_CUTOFF} (the last row only has "
        f"{r['config']['top_k']} slots). Follow-up questions use their "
        "hand-written standalone rewrite; the real rewrite is measured in "
        "the end-to-end run.",
        "",
        "| Method | Recall@5 | MRR | Single | Multi-doc | Follow-up | "
        "Multi-doc: every document in top 5 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for m in METHODS:
        d = r["retrieval"][m]
        bk = d["by_kind"]
        out.append(
            f"| {LABELS[m]} | {pct(d['overall']['recall@5'])} | "
            f"{d['overall']['mrr@10']:.3f} | "
            f"{pct(bk['single']['recall@5'])} | "
            f"{pct(bk['multi']['recall@5'])} | "
            f"{pct(bk['followup']['recall@5'])} | "
            f"{pct(d['multi_all_docs_in_top5'])} |"
        )
    out += [
        "",
        "BM25 only ranks the whole corpus. In production BM25 only reorders "
        f"the top {r['config']['hybrid_candidates']} cosine candidates, so "
        "the hybrid rows are the production behaviour.",
        "",
        "Missed questions per method: "
        + "; ".join(
            f"{LABELS[m].split(' (')[0]}: "
            f"{', '.join(r['retrieval'][m]['missed']) or 'none'}"
            for m in METHODS
        )
        + ".",
        "",
        "## Honesty gates",
        "",
        f"The cosine pre-gate ({r['gates']['pregate_refusals']['threshold']}) "
        f"stops {r['gates']['pregate_refusals']['unanswerable']} of "
        f"{q['unanswerable']} unanswerable and "
        f"{r['gates']['pregate_refusals']['answerable']} of "
        f"{q['answerable']} answerable questions. The table is the full "
        "gate (pre-gate, then rerank threshold). These are gate-level "
        "refusals only: the model's own \"I don't know\" is measured in the "
        "end-to-end run.",
        "",
        "| Rerank threshold | Correct refusal (unanswerable) | "
        "False refusal (answerable) | Balanced accuracy |",
        "| --- | --- | --- | --- |",
    ]
    for s in r["gates"]["sweep"]:
        mark = ""
        if s["threshold"] == r["config"]["rerank_threshold"]:
            mark += " (default)"
        if s["threshold"] == r["gates"]["best"]["threshold"]:
            mark += " (best)"
        out.append(
            f"| {s['threshold']:.2f}{mark} | {pct(s['correct_refusal'])} | "
            f"{pct(s['false_refusal'])} | {pct(s['balanced_accuracy'])} |"
        )
    best, default = r["gates"]["best"], r["gates"]["at_default"]
    tied = [
        s["threshold"] for s in r["gates"]["sweep"]
        if s["balanced_accuracy"] == best["balanced_accuracy"]
        and s["false_refusal"] == best["false_refusal"]
    ]
    if len(tied) > 1:
        verdict = (
            f"{len(tied)} thresholds tie for best "
            f"({', '.join(f'{t:.2f}' for t in tied)}), so this sweep cannot "
            "tell them apart and gives no reason to move the default "
            f"({default['threshold']:.2f})."
        )
    elif best["threshold"] == default["threshold"]:
        verdict = "The current default is the best value in this sweep."
    else:
        verdict = (
            f"The current default ({default['threshold']:.2f}) is not the "
            f"best value in this sweep: {best['threshold']:.2f} scores "
            f"{pct(best['balanced_accuracy'])} balanced accuracy against "
            f"{pct(default['balanced_accuracy'])}."
        )
    out += [
        "",
        f"Selection rule, fixed in advance: {r['gates']['selection_rule']}. "
        f"{verdict}",
        "",
        "Caveats: with "
        f"{q['unanswerable']} unanswerable questions each one moves a rate "
        f"by {100 / q['unanswerable']:.0f} points, and the threshold is "
        "chosen on the same questions it is scored on, so treat the best "
        "value as indicative, not proven.",
        "",
        "Rerank top score, answerable: "
        + ", ".join(str(x) for x in r["gates"]["rerank_top1_scores"]["answerable_rerank_top1"]),
        "",
        "Rerank top score, unanswerable: "
        + ", ".join(str(x) for x in r["gates"]["rerank_top1_scores"]["unanswerable_rerank_top1"]),
        "",
        "### Unanswerable questions at the default",
        "",
        "| Question | Kind | Cosine top 1 | Rerank top 1 | Refused |",
        "| --- | --- | --- | --- | --- |",
    ]
    for d in r["gates"]["unanswerable_detail"]:
        out.append(
            f"| {d['question']} | {d['kind']} | {d['cosine_top1']} | "
            f"{d['rerank_top1']} | {'yes' if d['refused_at_default'] else 'NO'} |"
        )
    fr = r["gates"]["false_refusals_at_default"]
    out += ["", "### Answerable questions refused at the default", ""]
    if fr:
        out += [
            f"- {d['id']}: {d['question']} (cosine {d['cosine_top1']}, "
            f"rerank {d['rerank_top1']})"
            for d in fr
        ]
    else:
        out.append("None.")
    lat = r["latency_ms"]
    hw = r["hardware"]
    out += [
        "",
        "## Retrieval latency",
        "",
        f"Median {lat['median']:.0f} ms, p95 {lat['p95']:.0f} ms over "
        f"{lat['samples']} runs ({lat['what']}). Models warmed first. "
        f"Hardware: {hw['platform']}, {hw['machine']}, Python {hw['python']}. "
        "Full `/ask` latency includes the Groq call and is measured by "
        "`eval/run_e2e.py`.",
        "",
    ]
    return "\n".join(out)


if __name__ == "__main__":
    main()
