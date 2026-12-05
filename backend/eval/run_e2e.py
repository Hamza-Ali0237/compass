"""End-to-end evaluation through the real POST /ask route. Needs GROQ_API_KEY.

Usage (from backend/):

    python eval/run_e2e.py --threshold 0.33 --tag t033
    python eval/run_e2e.py --threshold 0.70 --tag t070

Options:
    --threshold X   rerank threshold for this run (default: the app default)
    --tag NAME      names the outputs: results_e2e_NAME.json, RESULTS_E2E_NAME.md
    --subset S      all (default), core (held-out plus stress), heldout, dev,
                    or stress. Use core to save Groq quota.
    --tpm N         tokens per minute to stay under (default 6000)
    --rpm N         requests per minute to stay under (default 20)
    --limit N       only the first N questions, for a smoke test

This calls the real model, so it costs Groq quota and takes a while. It paces
itself under --tpm and --rpm (set them to your tier's limits from the Groq
console; the defaults are conservative guesses) and backs off on 429 using the
Retry-After header. Nothing here is run in CI.

It measures what run_eval.py cannot: the real query rewrite on follow-ups,
whether the model cites the right documents, how often the model itself
declines, the full /ask latency, and Groq token usage per question (so the
extra context from a larger top_k is measured, not guessed). It runs the
dev and held-out questions plus the stress set, reports them separately with
held-out as the headline, and shows counts with 95% Wilson intervals. It
does not judge answer quality: answers are saved in the JSON output.
"""

import argparse
import json
import math
import os
import statistics
import sys
import tempfile
import time
from collections import deque
from datetime import date
from pathlib import Path
from types import SimpleNamespace

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent))

_parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
_parser.add_argument("--threshold", type=float, default=None)
_parser.add_argument("--tag", default="")
_parser.add_argument(
    "--subset", choices=["all", "core", "heldout", "dev", "stress"], default="all"
)
_parser.add_argument("--tpm", type=int, default=6000)
_parser.add_argument("--rpm", type=int, default=20)
_parser.add_argument("--limit", type=int, default=0)
ARGS = _parser.parse_args() if __name__ == "__main__" else _parser.parse_args([])

os.environ["COMPASS_VECTOR_DIR"] = tempfile.mkdtemp(prefix="compass-e2e-")
if ARGS.threshold is not None:
    os.environ["COMPASS_RERANK_THRESHOLD"] = str(ARGS.threshold)
# Our own pacing stays under Groq's limits, so lift the demo limits that would
# otherwise 429 a batch run from one session.
os.environ["COMPASS_ASK_RATE_MAX"] = "1000"
os.environ["COMPASS_GLOBAL_ASK_RATE_MAX"] = "1000"
os.environ["COMPASS_MAX_UPLOAD_MB"] = "5"

from fastapi.testclient import TestClient  # noqa: E402

from app import sessions  # noqa: E402
from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.rag import llm  # noqa: E402
from app.rag.pipeline import NO_ANSWER  # noqa: E402

# --- Groq usage spy ------------------------------------------------------
# generate() looks up llm._client at call time, so wrapping it records the
# real usage of every Groq call without touching the app or its responses.
USAGE: list[dict] = []
_real_client = llm._client


def _spy_client():
    real = _real_client()

    def create(**kwargs):
        response = real.chat.completions.create(**kwargs)
        usage = getattr(response, "usage", None)
        USAGE.append({
            "prompt": getattr(usage, "prompt_tokens", 0) or 0,
            "completion": getattr(usage, "completion_tokens", 0) or 0,
        })
        return response

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


class Pacer:
    """Keeps requests and tokens under per-minute budgets. Before each ask it
    waits until the trailing 60 seconds leave room for the estimated tokens."""

    def __init__(self, tpm: int, rpm: int, clock=time.monotonic, sleep=time.sleep):
        self.tpm, self.rpm = tpm, rpm
        self.clock, self.sleep = clock, sleep
        self.window: deque[tuple[float, int]] = deque()
        self.estimate = 4000

    def _trim(self) -> None:
        cutoff = self.clock() - 60
        while self.window and self.window[0][0] <= cutoff:
            self.window.popleft()

    def wait(self) -> None:
        while True:
            self._trim()
            used = sum(t for _, t in self.window)
            if len(self.window) < self.rpm and used + self.estimate <= self.tpm:
                return
            self.sleep(2)

    def record(self, tokens: int) -> None:
        if tokens:
            self.window.append((self.clock(), tokens))
            self.estimate = max(1000, int(tokens * 1.2))


def ask(client: TestClient, pacer: Pacer, question: str) -> tuple[dict, float, dict]:
    """POST /ask, paced, backing off on 429. Returns (body, seconds, usage of
    the model calls this ask made)."""
    for _ in range(6):
        pacer.wait()
        before = len(USAGE)
        start = time.perf_counter()
        r = client.post("/ask", json={"question": question})
        elapsed = time.perf_counter() - start
        calls = USAGE[before:]
        used = {
            "calls": len(calls),
            "prompt": sum(c["prompt"] for c in calls),
            "completion": sum(c["completion"] for c in calls),
        }
        pacer.record(used["prompt"] + used["completion"])
        if r.status_code == 200:
            return r.json(), elapsed, used
        if r.status_code in (429, 503):
            wait = float(r.headers.get("retry-after", "20")) + 1
            print(f"  {r.status_code}, waiting {wait:.0f}s ({r.json().get('detail')})")
            time.sleep(wait)
            continue
        raise RuntimeError(f"/ask returned {r.status_code}: {r.text[:200]}")
    raise RuntimeError("gave up after repeated 429/503 responses")


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))]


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
    return {"k": k, "n": n, "lo": lo, "hi": hi}


def fmt(r: dict) -> str:
    if r["n"] == 0:
        return "n/a"
    return (
        f"{r['k']}/{r['n']} ({r['k'] / r['n'] * 100:.0f}%, "
        f"{r['lo'] * 100:.0f}-{r['hi'] * 100:.0f}%)"
    )


def summarise(rows: list[dict]) -> dict:
    ans = [r for r in rows if r["answerable"]]
    unans = [r for r in rows if not r["answerable"]]
    near = [r for r in unans if r["kind"] == "near-miss"]
    follow = [r for r in ans if r["kind"] == "followup"]
    multi = [r for r in ans if r["kind"] == "multi"]
    secs = [r["seconds"] for r in rows] or [0.0]
    used = [r for r in rows if r["groq_calls"] > 0]
    prompt = [r["prompt_tokens"] for r in used] or [0]
    completion = [r["completion_tokens"] for r in used] or [0]

    def model_declined(r: dict) -> bool:
        return (not r["grounded"]) and not r["gate_refusal"]

    return {
        "questions": len(rows),
        "answered_with_citation": rate(sum(r["grounded"] for r in ans), len(ans)),
        "false_refusal": rate(sum(not r["grounded"] for r in ans), len(ans)),
        "correct_refusal": rate(sum(not r["grounded"] for r in unans), len(unans)),
        "unanswerable_refused_by_gate": rate(sum(r["gate_refusal"] for r in unans), len(unans)),
        "unanswerable_refused_by_model": rate(sum(model_declined(r) for r in unans), len(unans)),
        "near_miss_declined_by_model_alone": rate(sum(model_declined(r) for r in near), len(near)),
        "cites_a_correct_document": rate(sum(r["cites_any_expected_doc"] for r in ans), len(ans)),
        "multi_cites_every_document": rate(sum(r["cites_expected_docs"] for r in multi), len(multi)),
        "followups_rewritten": rate(
            sum(r["interpreted_question"] is not None for r in follow), len(follow)
        ),
        "latency_seconds": {
            "median": statistics.median(secs),
            "p95": percentile(secs, 95),
            "samples": len(secs),
        },
        "groq_tokens_per_question": {
            "questions_that_called_the_model": len(used),
            "prompt_median": statistics.median(prompt),
            "prompt_p95": percentile(prompt, 95),
            "completion_median": statistics.median(completion),
            "completion_p95": percentile(completion, 95),
        },
    }


def render(summary: dict) -> str:
    keys = [
        ("Answerable questions answered with a citation", "answered_with_citation"),
        ("False refusals (answerable, reported not grounded)", "false_refusal"),
        ("Correct refusals (unanswerable, reported not grounded)", "correct_refusal"),
        ("Unanswerable refused by the gate", "unanswerable_refused_by_gate"),
        ("Unanswerable refused by the model", "unanswerable_refused_by_model"),
        ("Near-misses the model declined on its own (Rule 3 test)", "near_miss_declined_by_model_alone"),
        ("Answers citing a correct document", "cites_a_correct_document"),
        ("Multi-document answers citing every expected document", "multi_cites_every_document"),
        ("Follow-ups the rewrite changed", "followups_rewritten"),
    ]
    sets = [("heldout", "Held-out"), ("dev", "Dev"), ("stress", "Stress set")]
    out = [
        "# End-to-end results (real `/ask`, real Groq calls)",
        "",
        f"Generated {summary['generated']} by `eval/run_e2e.py` with "
        f"`{summary['model']}`, rerank threshold {summary['threshold']}, "
        f"per-document cap {summary['cap']}, top_k {summary['top_k']}. "
        "Same dev and held-out split as `RESULTS.md`; **held-out is the "
        "headline**. The stress set is short, underspecified questions the "
        "documents cover (never used for tuning). Rates are count/total with "
        "a 95% Wilson interval. Answer quality is not auto-judged; answers "
        "are in the JSON output.",
        "",
        "| Metric | " + " | ".join(label for _, label in sets) + " |",
        "| --- | " + " | ".join("---" for _ in sets) + " |",
    ]
    for label, key in keys:
        out.append(
            f"| {label} | "
            + " | ".join(fmt(summary[name][key]) for name, _ in sets)
            + " |"
        )
    for name, label in sets:
        lat = summary[name]["latency_seconds"]
        tok = summary[name]["groq_tokens_per_question"]
        if summary[name]["questions"] == 0:
            continue
        out.append("")
        out.append(
            f"{label}: `/ask` latency median {lat['median']:.1f} s, p95 "
            f"{lat['p95']:.1f} s (n={lat['samples']}). Groq tokens per "
            f"question that called the model (n={tok['questions_that_called_the_model']}): "
            f"prompt median {tok['prompt_median']:.0f}, p95 {tok['prompt_p95']:.0f}; "
            f"completion median {tok['completion_median']:.0f}, p95 {tok['completion_p95']:.0f}."
        )
    out.append("")
    return "\n".join(out)


def select_questions() -> list[dict]:
    main_qs = json.loads((EVAL_DIR / "questions.json").read_text())
    stress = json.loads((EVAL_DIR / "questions_stress.json").read_text())
    split = json.loads((EVAL_DIR / "split.json").read_text())
    pick = {
        "all": main_qs + stress,
        "core": [q for q in main_qs if q["id"] in split["heldout"]] + stress,
        "heldout": [q for q in main_qs if q["id"] in split["heldout"]],
        "dev": [q for q in main_qs if q["id"] in split["dev"]],
        "stress": stress,
    }[ARGS.subset]
    return pick[: ARGS.limit] if ARGS.limit else pick


def main() -> None:
    if not settings.groq_api_key:
        sys.exit("GROQ_API_KEY is not set. Add it to backend/.env.")
    llm._client = _spy_client

    questions = select_questions()
    split = json.loads((EVAL_DIR / "split.json").read_text())
    pacer = Pacer(ARGS.tpm, ARGS.rpm)
    client = TestClient(app)
    for path in sorted((EVAL_DIR / "docs").iterdir()):
        r = client.post("/documents", files={"file": (path.name, path.read_bytes())})
        r.raise_for_status()
    session_id = client.cookies.get(settings.cookie_name)

    rows = []
    for q in questions:
        # Independent questions start with no history. A follow-up replays its
        # prior question first, so the real rewrite sees real history.
        sessions.clear_history(session_id)
        if q.get("history"):
            ask(client, pacer, q["history"][0]["user"])
            time.sleep(2)
        body, seconds, used = ask(client, pacer, q["question"])
        time.sleep(2)
        cited = {c["filename"] for c in body["citations"]}
        expected = {e["doc"] for e in q["evidence"]}
        rows.append({
            "id": q["id"], "kind": q["kind"], "answerable": q["answerable"],
            "set": "stress" if q["kind"] == "stress" else (
                "heldout" if q["id"] in split["heldout"] else "dev"
            ),
            "question": q["question"], "seconds": round(seconds, 3),
            "grounded": body["grounded"],
            "gate_refusal": body["answer"] == NO_ANSWER,
            "cites_expected_docs": bool(expected) and expected <= cited,
            "cites_any_expected_doc": bool(expected & cited),
            "interpreted_question": body["interpreted_question"],
            "groq_calls": used["calls"],
            "prompt_tokens": used["prompt"],
            "completion_tokens": used["completion"],
            "answer": body["answer"],
        })
        print(f"{q['id']} {q['kind']:<9} grounded={body['grounded']} "
              f"{seconds:.1f}s tokens={used['prompt']}+{used['completion']}")

    summary = {
        "generated": date.today().isoformat(),
        "model": settings.llm_model,
        "threshold": settings.rerank_threshold,
        "cap": settings.per_document_cap,
        "top_k": settings.top_k,
        "subset": ARGS.subset,
        **{
            name: summarise([r for r in rows if r["set"] == name])
            for name in ("heldout", "dev", "stress")
        },
    }
    suffix = f"_{ARGS.tag}" if ARGS.tag else ""
    (EVAL_DIR / f"results_e2e{suffix}.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, indent=2)
    )
    md = render(summary)
    (EVAL_DIR / f"RESULTS_E2E{suffix}.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
