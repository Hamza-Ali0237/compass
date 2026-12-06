"""Retrieval, gate, and multi-document evaluation. Needs no API key and
makes no model call.

Usage (from backend/):  python eval/run_eval.py

Follows eval/PROTOCOL.md, which was committed before this script was run on
the expanded set. Settings are chosen on the dev half of eval/split.json
only. Held-out is the headline and is never used to choose anything.

Follow-up questions are retrieved with their hand-written standalone
rewrite. The real rewrite needs the model, so eval/run_e2e.py measures it.

Writes eval/results.json and eval/RESULTS.md.
"""

import json
import math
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
os.environ["COMPASS_VECTOR_DIR"] = tempfile.mkdtemp(prefix="compass-eval-")

from rank_bm25 import BM25Okapi  # noqa: E402

from app.config import settings  # noqa: E402
from app.rag import embeddings, pipeline, rerank, retrieval, store  # noqa: E402
from app.rag.store import Match  # noqa: E402

SESSION = "eval"
K = 5
MRR_CUTOFF = 10
SWEEP = [round(0.20 + 0.05 * i, 2) for i in range(15)]  # 0.20 .. 0.90
MAX_FALSE_REFUSAL = 0.05
CAPS = [None, 2, 3, 4]  # None means no per-document cap
TOP_KS = [5, 8]
DEFAULT_T = settings.rerank_threshold
DEFAULT_CFG = (settings.per_document_cap, settings.top_k)
METHODS = ["dense", "bm25", "hybrid_rrf", "hybrid_rerank", "production"]
LABELS = {
    "dense": "Dense only (cosine)",
    "bm25": "BM25 only (full corpus)",
    "hybrid_rrf": "Hybrid (dense + BM25, RRF)",
    "hybrid_rerank": "Hybrid + reranker",
    "production": "Hybrid + reranker + per-document cap (what the model sees)",
}


def method_label(method: str, cfg: dict) -> str:
    if method == "production":
        return (
            f"Hybrid + reranker + cap {cfg['per_document_cap']}, "
            f"top {cfg['top_k']} (what the model sees)"
        )
    return LABELS[method]


def norm(text: str) -> str:
    return " ".join(text.split())


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def rate(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": k / n if n else 0.0, "lo": lo, "hi": hi}


def fmt(r: dict) -> str:
    return (
        f"{r['k']}/{r['n']} ({r['rate'] * 100:.0f}%, "
        f"{r['lo'] * 100:.0f}-{r['hi'] * 100:.0f}%)"
    )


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
    for i, ev in enumerate(evidence):
        if match.filename == ev["doc"] and norm(ev["quote"]) in norm(match.text):
            return i
    return None


def collect(query: str, all_chunks: list[Match], bm25: BM25Okapi) -> dict:
    """Everything one question needs, computed once: each retriever's ranked
    list, the reranked pool, and the two gate signals."""
    qvec = embeddings.embed_query(query)
    dense = store.search(SESSION, qvec, settings.hybrid_candidates).matches
    lex_scores = bm25.get_scores(retrieval._tokenize(query))
    by_lex = sorted(range(len(all_chunks)), key=lambda i: -lex_scores[i])
    fused = retrieval.fuse(
        dense, query, settings.rerank_candidates, settings.rrf_k
    )
    reranked = rerank.rerank(query, fused, settings.rerank_candidates)
    return {
        "dense": dense,
        "bm25": [all_chunks[i] for i in by_lex],
        "hybrid_rrf": fused,
        "hybrid_rerank": [m for m, _ in reranked],
        "reranked": reranked,
        "cosine_top1": dense[0].score if dense else 0.0,
        "rerank_top1": reranked[0][1] if reranked else 0.0,
    }


def context(sig: dict, cap: int | None, top_k: int) -> list[Match]:
    """The chunks that would reach the model for a given cap and top_k."""
    return retrieval.select_diverse(
        sig["reranked"], top_k, top_k if cap is None else cap
    )


def ranking(sig: dict, method: str) -> list[Match]:
    if method == "production":
        return context(sig, DEFAULT_CFG[0], DEFAULT_CFG[1])
    return sig[method]


def hit_at(ranked: list[Match], evidence: list[dict], k: int) -> bool:
    return any(relevant(m, evidence) is not None for m in ranked[:k])


def all_docs_at(ranked: list[Match], evidence: list[dict], k: int) -> bool:
    covered = {relevant(m, evidence) for m in ranked[:k]} - {None}
    return len(covered) == len(evidence)


def reciprocal_rank(ranked: list[Match], evidence: list[dict]) -> float:
    for r, m in enumerate(ranked[:MRR_CUTOFF], 1):
        if relevant(m, evidence) is not None:
            return 1.0 / r
    return 0.0


def refused(sig: dict, threshold: float) -> bool:
    """Gate-level refusal exactly as pipeline.answer decides it."""
    if sig["cosine_top1"] < settings.score_threshold:
        return True
    return sig["rerank_top1"] < threshold


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1)))]


# --- analyses ------------------------------------------------------------

def retrieval_table(qs: list[dict], sigs: dict) -> dict:
    ans = [q for q in qs if q["answerable"]]
    multi = [q for q in ans if q["kind"] == "multi"]
    out = {}
    for method in METHODS:
        def hits(sub, k=K, m=method):
            return sum(hit_at(ranking(sigs[q["id"]], m), q["evidence"], k) for q in sub)

        out[method] = {
            "recall@5": rate(hits(ans), len(ans)),
            "mrr": (
                sum(reciprocal_rank(ranking(sigs[q["id"]], method), q["evidence"]) for q in ans)
                / len(ans)
            ),
            "multi_recall@5": rate(hits(multi), len(multi)),
            "multi_all_docs@5": rate(
                sum(all_docs_at(ranking(sigs[q["id"]], method), q["evidence"], K) for q in multi),
                len(multi),
            ),
            "by_kind": {
                kind: rate(hits([q for q in ans if q["kind"] == kind]),
                           len([q for q in ans if q["kind"] == kind]))
                for kind in ("single", "multi", "followup")
            },
        }
    return out


def gate_row(qs: list[dict], sigs: dict, t: float) -> dict:
    ans = [q for q in qs if q["answerable"]]
    unans = [q for q in qs if not q["answerable"]]
    return {
        "threshold": t,
        "correct_refusal": rate(sum(refused(sigs[q["id"]], t) for q in unans), len(unans)),
        "false_refusal": rate(sum(refused(sigs[q["id"]], t) for q in ans), len(ans)),
    }


def choose_threshold(dev_rows: list[dict]) -> dict:
    ok = [r for r in dev_rows if r["false_refusal"]["rate"] <= MAX_FALSE_REFUSAL]
    return min(
        ok,
        key=lambda r: (-r["correct_refusal"]["k"], r["false_refusal"]["k"], r["threshold"]),
    )


def multidoc_row(qs: list[dict], sigs: dict, cap, top_k: int) -> dict:
    ans = [q for q in qs if q["answerable"]]
    multi = [q for q in ans if q["kind"] == "multi"]

    def ctx(q):
        return context(sigs[q["id"]], cap, top_k)

    return {
        "cap": cap, "top_k": top_k,
        "overall_recall": rate(sum(hit_at(ctx(q), q["evidence"], top_k) for q in ans), len(ans)),
        "multi_recall": rate(sum(hit_at(ctx(q), q["evidence"], top_k) for q in multi), len(multi)),
        "multi_all_docs": rate(sum(all_docs_at(ctx(q), q["evidence"], top_k) for q in multi), len(multi)),
        "multi_recall_top5": rate(sum(hit_at(ctx(q), q["evidence"], K) for q in multi), len(multi)),
        "multi_all_docs_top5": rate(sum(all_docs_at(ctx(q), q["evidence"], K) for q in multi), len(multi)),
    }


def choose_cfg(dev_rows: list[dict]) -> dict:
    base = next(r for r in dev_rows if (r["cap"], r["top_k"]) == DEFAULT_CFG)
    ok = [r for r in dev_rows if r["overall_recall"]["k"] >= base["overall_recall"]["k"]]

    def key(r):
        is_default = (r["cap"], r["top_k"]) == DEFAULT_CFG
        cap_order = 99 if r["cap"] is None else r["cap"]
        return (-r["multi_all_docs"]["k"], not is_default, r["top_k"], cap_order)

    return min(ok, key=key)


def cfg_name(cap, top_k) -> str:
    return f"cap {'off' if cap is None else cap}, top_k {top_k}"


# --- main ----------------------------------------------------------------

def main() -> None:
    questions = json.loads((EVAL_DIR / "questions.json").read_text())
    split = json.loads((EVAL_DIR / "split.json").read_text())
    by_id = {q["id"]: q for q in questions}
    dev = [by_id[i] for i in split["dev"]]
    held = [by_id[i] for i in split["heldout"]]

    doc_hashes = {}
    for path in sorted((EVAL_DIR / "docs").iterdir()):
        data = path.read_bytes()
        doc_hashes[path.name] = sha256(data).hexdigest()
        pipeline.ingest(SESSION, path.name, data)
    chunks = load_chunks()
    bm25 = BM25Okapi([retrieval._tokenize(c.text) for c in chunks])

    for q in questions[:3]:  # warm both models
        collect(q.get("standalone", q["question"]), chunks, bm25)

    sigs: dict[str, dict] = {}
    timings: list[float] = []
    for passno in range(3):
        for q in questions:
            query = q.get("standalone", q["question"])
            start = time.perf_counter()
            sig = collect(query, chunks, bm25)
            timings.append((time.perf_counter() - start) * 1000)
            if passno == 0:
                sigs[q["id"]] = sig

    # Rule 1: threshold, chosen on dev only.
    dev_rows = [gate_row(dev, sigs, t) for t in SWEEP]
    held_rows = [gate_row(held, sigs, t) for t in SWEEP]
    chosen = choose_threshold(dev_rows)
    held_chosen = next(r for r in held_rows if r["threshold"] == chosen["threshold"])
    held_default = gate_row(held, sigs, DEFAULT_T)
    gate_change = (
        chosen["threshold"] != DEFAULT_T
        and held_chosen["correct_refusal"]["k"] > held_default["correct_refusal"]["k"]
        and held_chosen["false_refusal"]["rate"] <= MAX_FALSE_REFUSAL
    )
    kinds = ("near-miss", "off-topic", "injection")
    by_kind = {}
    for label, t in (("default", DEFAULT_T), ("chosen", chosen["threshold"])):
        by_kind[label] = {
            "threshold": t,
            **{
                kind: rate(
                    sum(refused(sigs[q["id"]], t) for q in held if q["kind"] == kind),
                    sum(1 for q in held if q["kind"] == kind),
                )
                for kind in kinds
            },
        }
    pregate = {
        "threshold": settings.score_threshold,
        "heldout_unanswerable": rate(
            sum(sigs[q["id"]]["cosine_top1"] < settings.score_threshold for q in held if not q["answerable"]),
            sum(1 for q in held if not q["answerable"]),
        ),
        "heldout_answerable": rate(
            sum(sigs[q["id"]]["cosine_top1"] < settings.score_threshold for q in held if q["answerable"]),
            sum(1 for q in held if q["answerable"]),
        ),
    }
    score_detail = {
        name: sorted(round(sigs[q["id"]]["rerank_top1"], 3) for q in sub)
        for name, sub in (
            ("heldout_answerable", [q for q in held if q["answerable"]]),
            ("heldout_unanswerable", [q for q in held if not q["answerable"]]),
        )
    }
    held_unans_detail = [
        {
            "id": q["id"], "kind": q["kind"], "question": q["question"],
            "cosine_top1": round(sigs[q["id"]]["cosine_top1"], 3),
            "rerank_top1": round(sigs[q["id"]]["rerank_top1"], 3),
            "refused_at_default": refused(sigs[q["id"]], DEFAULT_T),
            "refused_at_chosen": refused(sigs[q["id"]], chosen["threshold"]),
        }
        for q in held if not q["answerable"]
    ]
    held_false_refusals = [
        {"id": q["id"], "question": q["question"],
         "rerank_top1": round(sigs[q["id"]]["rerank_top1"], 3)}
        for q in held
        if q["answerable"] and refused(sigs[q["id"]], chosen["threshold"])
    ]

    # Rule 2: multi-document settings.
    cfgs = [(c, k) for k in TOP_KS for c in CAPS]
    dev_cfg = [multidoc_row(dev, sigs, c, k) for c, k in cfgs]
    held_cfg = [multidoc_row(held, sigs, c, k) for c, k in cfgs]
    chosen_cfg = choose_cfg(dev_cfg)
    pick = (chosen_cfg["cap"], chosen_cfg["top_k"])
    held_pick = next(r for r in held_cfg if (r["cap"], r["top_k"]) == pick)
    held_base = next(r for r in held_cfg if (r["cap"], r["top_k"]) == DEFAULT_CFG)
    cfg_change = (
        pick != DEFAULT_CFG
        and held_pick["multi_all_docs"]["k"] > held_base["multi_all_docs"]["k"]
        and held_pick["overall_recall"]["k"] >= held_base["overall_recall"]["k"]
    )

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
        "split": {
            "seed": split["seed"],
            "dev": len(dev), "heldout": len(held),
            "heldout_answerable": sum(q["answerable"] for q in held),
            "heldout_unanswerable": sum(not q["answerable"] for q in held),
            "heldout_by_kind": {
                k: sum(1 for q in held if q["kind"] == k)
                for k in sorted({q["kind"] for q in held})
            },
        },
        "retrieval": {
            "heldout": retrieval_table(held, sigs),
            "dev": retrieval_table(dev, sigs),
        },
        "gates": {
            "rule": f"max correct refusal on dev subject to false refusal <= "
                    f"{MAX_FALSE_REFUSAL:.0%} on dev; ties: lower false "
                    "refusal, then lower threshold",
            "dev_sweep": dev_rows,
            "heldout_sweep_informational": held_rows,
            "chosen": chosen,
            "heldout_at_chosen": held_chosen,
            "heldout_at_default": held_default,
            "default_threshold": DEFAULT_T,
            "change_default": gate_change,
            "heldout_by_kind": by_kind,
            "pregate": pregate,
            "rerank_top1_scores": score_detail,
            "heldout_unanswerable_detail": held_unans_detail,
            "heldout_false_refusals_at_chosen": held_false_refusals,
        },
        "multidoc": {
            "rule": "max multi-document share with every document in the "
                    "context on dev, not lowering overall recall; ties: "
                    "current default, smaller top_k, smaller cap",
            "default": {"cap": DEFAULT_CFG[0], "top_k": DEFAULT_CFG[1]},
            "dev": dev_cfg,
            "heldout": held_cfg,
            "chosen": {"cap": pick[0], "top_k": pick[1]},
            "change_default": cfg_change,
        },
        "latency_ms": {
            "what": "embed query + Chroma search + BM25 + fuse + rerank; "
                    "no model call",
            "samples": len(timings),
            "median": statistics.median(timings),
            "p95": percentile(timings, 95),
        },
    }
    (EVAL_DIR / "results.json").write_text(json.dumps(results, indent=2))
    (EVAL_DIR / "RESULTS.md").write_text(render(results))
    print((EVAL_DIR / "RESULTS.md").read_text())


def render(r: dict) -> str:
    s = r["split"]
    g = r["gates"]
    out = [
        "# Evaluation results (retrieval, gates, multi-document settings)",
        "",
        f"Generated {r['generated']} by `eval/run_eval.py` at commit "
        f"`{r['git_sha'][:10]}`. Raw numbers: `eval/results.json`. No model "
        "calls. The rules below were committed before the run "
        "(`eval/PROTOCOL.md`).",
        "",
        f"The {s['dev'] + s['heldout']} questions are split in half, "
        f"stratified by type, with a fixed seed. Settings are chosen on dev "
        f"only. **Held-out is the headline**: {s['heldout']} questions "
        f"({s['heldout_answerable']} answerable, {s['heldout_unanswerable']} "
        f"unanswerable). Every rate is count/total with a 95% Wilson "
        "interval. Corpus: 5 public documents, "
        f"{r['corpus']['chunks']} chunks (`eval/SOURCES.md`).",
        "",
        f"Defaults when this ran: rerank threshold "
        f"{r['config']['rerank_threshold']}, per-document cap "
        f"{r['config']['per_document_cap']}, top_k {r['config']['top_k']} "
        "(`results.json` holds the full config).",
        "",
        "## 1. Honesty gate (held-out)",
        "",
        "Gate-level refusals only, as the pipeline decides them before any "
        "model call. A pre-gate on cosine similarity "
        f"({g['pregate']['threshold']}) runs first: on held-out it stops "
        f"{fmt(g['pregate']['heldout_unanswerable'])} of the unanswerable "
        f"and {fmt(g['pregate']['heldout_answerable'])} of the answerable "
        "questions.",
        "",
        "| Rerank threshold | Correct refusal (unanswerable) | "
        "False refusal (answerable) |",
        "| --- | --- | --- |",
        f"| {g['default_threshold']:.2f} (current default) | "
        f"{fmt(g['heldout_at_default']['correct_refusal'])} | "
        f"{fmt(g['heldout_at_default']['false_refusal'])} |",
    ]
    if g["chosen"]["threshold"] != g["default_threshold"]:
        out.append(
            f"| {g['chosen']['threshold']:.2f} (chosen on dev) | "
            f"{fmt(g['heldout_at_chosen']['correct_refusal'])} | "
            f"{fmt(g['heldout_at_chosen']['false_refusal'])} |"
        )
    out += [
        "",
        "Held-out refusals by question type:",
        "",
        "| Threshold | Near-miss | Off-topic | Injection |",
        "| --- | --- | --- | --- |",
    ]
    for label in ("default", "chosen"):
        b = g["heldout_by_kind"][label]
        if label == "chosen" and b["threshold"] == g["default_threshold"]:
            continue
        out.append(
            f"| {b['threshold']:.2f} ({label}) | {fmt(b['near-miss'])} | "
            f"{fmt(b['off-topic'])} | {fmt(b['injection'])} |"
        )
    out += [
        "",
        f"**Selection (fixed in advance):** {g['rule']}. On dev this picks "
        f"**{g['chosen']['threshold']:.2f}** (correct refusal "
        f"{fmt(g['chosen']['correct_refusal'])}, false refusal "
        f"{fmt(g['chosen']['false_refusal'])}). "
        + (
            "Held-out confirms the gain with false refusals within 5%, so "
            "Rule 1 alone would change the default. The final default was set "
            "by Rule 3 (the stress sets and the end-to-end run), which "
            "overrode it: see `eval/PROTOCOL.md` and `DECISIONS.md`."
            if g["change_default"]
            else "Held-out does not meet the change rule (a gain in correct "
            "refusal over the current default with false refusals at most "
            "5%), so **the default is not changed**."
        ),
        "",
        "Top rerank score of each held-out question, sorted. Answerable: "
        + ", ".join(str(x) for x in g["rerank_top1_scores"]["heldout_answerable"])
        + ". Unanswerable: "
        + ", ".join(str(x) for x in g["rerank_top1_scores"]["heldout_unanswerable"])
        + ".",
        "",
        "### Held-out unanswerable questions",
        "",
        "| Question | Type | Cosine | Rerank | Refused at default | "
        "Refused at chosen |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for d in g["heldout_unanswerable_detail"]:
        out.append(
            f"| {d['question']} | {d['kind']} | {d['cosine_top1']} | "
            f"{d['rerank_top1']} | {'yes' if d['refused_at_default'] else 'NO'} | "
            f"{'yes' if d['refused_at_chosen'] else 'NO'} |"
        )
    fr = g["heldout_false_refusals_at_chosen"]
    out += [
        "",
        "Held-out answerable questions refused at the chosen threshold: "
        + ("; ".join(f"{d['id']} ({d['rerank_top1']})" for d in fr) if fr else "none")
        + ".",
        "",
        "### Dev sweep (used to choose)",
        "",
        "| Threshold | Correct refusal | False refusal |",
        "| --- | --- | --- |",
    ]
    for row in g["dev_sweep"]:
        mark = " (chosen)" if row["threshold"] == g["chosen"]["threshold"] else ""
        mark += " (default)" if row["threshold"] == g["default_threshold"] else ""
        out.append(
            f"| {row['threshold']:.2f}{mark} | {fmt(row['correct_refusal'])} | "
            f"{fmt(row['false_refusal'])} |"
        )
    out += [
        "",
        "Held-out at every threshold (informational, not used to choose):",
        "",
        "| Threshold | Correct refusal | False refusal |",
        "| --- | --- | --- |",
    ]
    for row in g["heldout_sweep_informational"]:
        out.append(
            f"| {row['threshold']:.2f} | {fmt(row['correct_refusal'])} | "
            f"{fmt(row['false_refusal'])} |"
        )

    m = r["multidoc"]
    d0 = m["default"]
    out += [
        "",
        "## 2. Multi-document settings (held-out)",
        "",
        "Per-document cap (off, 2, 3, 4) and top_k (5, 8), on the same "
        "reranked pool. \"In context\" means in the chunks that would reach "
        "the model. Multi-document questions need chunks from every "
        "required document.",
        "",
        "| Setting | Multi: relevant chunk in context | Multi: every document in context | Multi: every document in top 5 | All answerable: recall |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in m["heldout"]:
        name = cfg_name(row["cap"], row["top_k"])
        if (row["cap"], row["top_k"]) == (d0["cap"], d0["top_k"]):
            name += " (current default)"
        if (row["cap"], row["top_k"]) == (3, 5):
            name += " (previous default)"
        if (row["cap"], row["top_k"]) == (m["chosen"]["cap"], m["chosen"]["top_k"]):
            name += " (chosen on dev)"
        out.append(
            f"| {name} | {fmt(row['multi_recall'])} | "
            f"{fmt(row['multi_all_docs'])} | {fmt(row['multi_all_docs_top5'])} | "
            f"{fmt(row['overall_recall'])} |"
        )
    out += [
        "",
        f"**Selection (fixed in advance):** {m['rule']}. On dev this picks "
        f"**{cfg_name(m['chosen']['cap'], m['chosen']['top_k'])}**. "
        + (
            "This is the current default. It was adopted after an earlier run "
            "of this rule showed, on held-out, a strictly higher share of "
            "multi-document questions with every document in context and no "
            "loss of overall recall."
            if (m["chosen"]["cap"], m["chosen"]["top_k"]) == (d0["cap"], d0["top_k"])
            else "Held-out confirms a strictly higher share of multi-document "
            "questions with every document in context, with no loss of "
            "overall recall, so the default changes."
            if m["change_default"]
            else "Held-out does not meet the change rule, so **the default "
            "is not changed**."
        ),
        "",
        "Dev results for the same settings (used to choose):",
        "",
        "| Setting | Multi: every document in context | All answerable: recall |",
        "| --- | --- | --- |",
    ]
    for row in m["dev"]:
        out.append(
            f"| {cfg_name(row['cap'], row['top_k'])} | "
            f"{fmt(row['multi_all_docs'])} | {fmt(row['overall_recall'])} |"
        )

    out += [
        "",
        "## 3. Retrieval ablations (held-out)",
        "",
        "A hit is one of the top 5 chunks containing the labelled evidence "
        "quote from the right document. MRR is over the top "
        f"{MRR_CUTOFF} (the last row has {r['config']['top_k']} slots). Follow-ups use their "
        "hand-written standalone rewrite. BM25 only ranks the whole corpus; "
        f"in production it reorders the top {r['config']['hybrid_candidates']} "
        "cosine candidates.",
        "",
        "| Method | Recall@5 | MRR | Single | Follow-up | Multi: relevant chunk in top 5 | Multi: every document in top 5 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for method in METHODS:
        d = r["retrieval"]["heldout"][method]
        out.append(
            f"| {method_label(method, r['config'])} | {fmt(d['recall@5'])} | {d['mrr']:.3f} | "
            f"{fmt(d['by_kind']['single'])} | {fmt(d['by_kind']['followup'])} | "
            f"{fmt(d['multi_recall@5'])} | {fmt(d['multi_all_docs@5'])} |"
        )
    out += ["", "Same table on dev:", "",
            "| Method | Recall@5 | MRR | Multi: every document in top 5 |",
            "| --- | --- | --- | --- |"]
    for method in METHODS:
        d = r["retrieval"]["dev"][method]
        out.append(
            f"| {method_label(method, r['config'])} | {fmt(d['recall@5'])} | {d['mrr']:.3f} | "
            f"{fmt(d['multi_all_docs@5'])} |"
        )
    lat = r["latency_ms"]
    hw = r["hardware"]
    out += [
        "",
        "## 4. Retrieval latency (not a headline)",
        "",
        f"Median {lat['median']:.0f} ms, p95 {lat['p95']:.0f} ms over "
        f"{lat['samples']} runs ({lat['what']}). Models warmed first. "
        f"Hardware: {hw['platform']}, {hw['machine']}, Python "
        f"{hw['python']}, CPU only. A newer machine will be faster. "
        "End-to-end latency, with the model call, is not measured: the "
        "timings from our end-to-end run included our own pacing waits.",
        "",
    ]
    return "\n".join(out)


if __name__ == "__main__":
    main()
