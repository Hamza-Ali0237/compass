"""Explain why one answerable question was refused: what reached the model.

    python eval/explain_refusal.py [--id A23]

Ingests the evaluation documents, retrieves for the question exactly as the
pipeline does, and records which chunks were sent to the model, whether any
held the labelled evidence, and whether the evidence was even among the
candidates the reranker saw. Reads the model's saved answer from
results_e2e_t033.json. Writes analysis_<id>.json. No API calls.
"""

import argparse
import json
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))

import run_eval as ev  # noqa: E402
from rank_bm25 import BM25Okapi  # noqa: E402

from app.config import settings  # noqa: E402
from app.rag import pipeline, retrieval  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", default="A23")
    qid = parser.parse_args().id
    question = next(
        q for q in json.loads((EVAL_DIR / "questions.json").read_text()) if q["id"] == qid
    )
    saved = next(
        r for r in json.loads((EVAL_DIR / "results_e2e_t033.json").read_text())["rows"]
        if r["id"] == qid
    )
    for path in sorted((EVAL_DIR / "docs").iterdir()):
        pipeline.ingest(ev.SESSION, path.name, path.read_bytes())
    chunks = ev.load_chunks()
    bm25 = BM25Okapi([retrieval._tokenize(c.text) for c in chunks])
    query = question.get("standalone", question["question"])
    sig = ev.collect(query, chunks, bm25)
    context = ev.context(sig, settings.per_document_cap, settings.top_k)
    pool = [m for m, _ in sig["reranked"]]
    out = {
        "id": qid,
        "question": question["question"],
        "evidence": question["evidence"],
        "model_answer": saved["answer"],
        "rerank_top_score": round(sig["rerank_top1"], 3),
        "sent_to_model": [
            {
                "filename": m.filename,
                "holds_evidence": ev.relevant(m, question["evidence"]) is not None,
                "starts": " ".join(m.text.split())[:90],
            }
            for m in context
        ],
        "evidence_in_reranked_pool": [
            any(ev.relevant(m, [e]) is not None for m in pool)
            for e in question["evidence"]
        ],
        "pool_size": len(pool),
    }
    (EVAL_DIR / f"analysis_{qid.lower()}.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
