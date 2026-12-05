"""End-to-end evaluation through the real POST /ask route. Needs GROQ_API_KEY.

Usage (from backend/):  python eval/run_e2e.py [--pause 3] [--limit N]

This calls the real model, so it costs Groq quota and takes a few minutes.
It paces its requests (--pause seconds between questions) and backs off on
429 using the Retry-After header. Nothing here is run in CI.

It measures what run_eval.py cannot: the real query rewrite on follow-ups,
whether the model cites the right documents, how often the model itself
declines, and the full /ask latency (retrieval plus the model call).

It does not judge answer quality. Answers are saved in the output so you
can read them. Writes eval/results_e2e.json and eval/RESULTS_E2E.md.
"""

import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent))

os.environ["COMPASS_VECTOR_DIR"] = tempfile.mkdtemp(prefix="compass-e2e-")
# Our own pacing stays well under Groq's limits, so lift the demo limits
# that would otherwise 429 a batch run from one session.
os.environ["COMPASS_ASK_RATE_MAX"] = "1000"
os.environ["COMPASS_GLOBAL_ASK_RATE_MAX"] = "1000"
os.environ["COMPASS_MAX_UPLOAD_MB"] = "5"

from fastapi.testclient import TestClient  # noqa: E402

from app import sessions  # noqa: E402
from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.rag.pipeline import NO_ANSWER  # noqa: E402


def ask(client: TestClient, question: str) -> tuple[dict, float]:
    """POST /ask, backing off on 429. Returns (body, seconds for the call
    that succeeded). Raises after 6 failed attempts."""
    for attempt in range(6):
        start = time.perf_counter()
        r = client.post("/ask", json={"question": question})
        elapsed = time.perf_counter() - start
        if r.status_code == 200:
            return r.json(), elapsed
        if r.status_code == 429:
            wait = float(r.headers.get("retry-after", "10")) + 1
            print(f"  429, waiting {wait:.0f}s ({r.json().get('detail')})")
            time.sleep(wait)
            continue
        raise RuntimeError(f"/ask returned {r.status_code}: {r.text[:200]}")
    raise RuntimeError("gave up after repeated 429s")


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pause", type=float, default=3.0)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    if not settings.groq_api_key:
        sys.exit("GROQ_API_KEY is not set. Add it to backend/.env.")

    questions = json.loads((EVAL_DIR / "questions.json").read_text())
    if args.limit:
        questions = questions[: args.limit]

    client = TestClient(app)
    for path in sorted((EVAL_DIR / "docs").iterdir()):
        r = client.post(
            "/documents", files={"file": (path.name, path.read_bytes())}
        )
        r.raise_for_status()
    session_id = client.cookies.get(settings.cookie_name)

    rows = []
    for q in questions:
        # Independent questions start with no history. A follow-up replays
        # its prior question first, so the real rewrite sees real history.
        sessions.clear_history(session_id)
        if q.get("history"):
            ask(client, q["history"][0]["user"])
            time.sleep(args.pause)
        body, seconds = ask(client, q["question"])
        time.sleep(args.pause)
        cited = {c["filename"] for c in body["citations"]}
        expected = {e["doc"] for e in q["evidence"]}
        rows.append({
            "id": q["id"], "kind": q["kind"], "answerable": q["answerable"],
            "question": q["question"], "seconds": round(seconds, 3),
            "grounded": body["grounded"],
            "gate_refusal": body["answer"] == NO_ANSWER,
            "cites_expected_docs": bool(expected) and expected <= cited,
            "cites_any_expected_doc": bool(expected & cited),
            "interpreted_question": body["interpreted_question"],
            "answer": body["answer"],
        })
        print(f"{q['id']} {q['kind']:<9} grounded={body['grounded']} "
              f"{seconds:.1f}s")

    ans = [r for r in rows if r["answerable"]]
    unans = [r for r in rows if not r["answerable"]]
    follow = [r for r in ans if r["kind"] == "followup"]
    multi = [r for r in ans if r["kind"] == "multi"]
    done = [r["seconds"] for r in rows]
    summary = {
        "generated": date.today().isoformat(),
        "model": settings.llm_model,
        "questions": len(rows),
        "answerable_grounded": sum(r["grounded"] for r in ans) / max(len(ans), 1),
        "false_refusal": sum(not r["grounded"] for r in ans) / max(len(ans), 1),
        "correct_refusal": sum(not r["grounded"] for r in unans) / max(len(unans), 1),
        "refused_by_gate_unanswerable": sum(r["gate_refusal"] for r in unans),
        "refused_by_model_unanswerable": sum(
            (not r["grounded"]) and not r["gate_refusal"] for r in unans
        ),
        "cites_a_correct_document": sum(r["cites_any_expected_doc"] for r in ans)
        / max(len(ans), 1),
        "multi_cites_every_document": sum(r["cites_expected_docs"] for r in multi)
        / max(len(multi), 1),
        "followups_rewritten": sum(
            r["interpreted_question"] is not None for r in follow
        ) / max(len(follow), 1),
        "latency_seconds": {
            "median": statistics.median(done),
            "p95": percentile(done, 95),
            "samples": len(done),
        },
    }
    (EVAL_DIR / "results_e2e.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, indent=2)
    )
    lat = summary["latency_seconds"]
    md = [
        "# End-to-end results (real `/ask`, real Groq calls)",
        "",
        f"Generated {summary['generated']} by `eval/run_e2e.py` with "
        f"`{summary['model']}`. Raw rows and answers: "
        "`eval/results_e2e.json`. Answer quality was not auto-judged.",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Answerable questions answered with a citation | {pct(summary['answerable_grounded'])} |",
        f"| False refusals (answerable, reported not grounded) | {pct(summary['false_refusal'])} |",
        f"| Correct refusals (unanswerable, reported not grounded) | {pct(summary['correct_refusal'])} |",
        f"| Unanswerable refused by the gate / by the model | {summary['refused_by_gate_unanswerable']} / {summary['refused_by_model_unanswerable']} |",
        f"| Answers citing a correct document | {pct(summary['cites_a_correct_document'])} |",
        f"| Multi-document answers citing every expected document | {pct(summary['multi_cites_every_document'])} |",
        f"| Follow-ups the rewrite changed | {pct(summary['followups_rewritten'])} |",
        f"| `/ask` latency, median / p95 | {lat['median']:.1f} s / {lat['p95']:.1f} s (n={lat['samples']}) |",
        "",
    ]
    (EVAL_DIR / "RESULTS_E2E.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
