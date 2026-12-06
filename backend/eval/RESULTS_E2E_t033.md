# End-to-end results (real `/ask`, real Groq calls)

Generated 2026-12-06 by `eval/run_e2e.py` with `openai/gpt-oss-120b`, rerank threshold 0.33, per-document cap 2, top_k 8. Same dev and held-out split as `RESULTS.md`; **held-out is the headline**. The stress set is short, underspecified questions the documents cover (never used for tuning). Rates are count/total with a 95% Wilson interval. Answer quality is not auto-judged; answers are in the JSON output.

| Metric | Held-out | Dev | Stress set |
| --- | --- | --- | --- |
| Answerable questions answered with a citation | 24/25 (96%, 80-99%) | n/a | 12/12 (100%, 76-100%) |
| False refusals (answerable, reported not grounded) | 1/25 (4%, 1-20%) | n/a | 0/12 (0%, 0-24%) |
| Correct refusals (unanswerable, reported not grounded) | 12/16 (75%, 51-90%) | n/a | n/a |
| Unanswerable refused by the gate | 2/16 (12%, 3-36%) | n/a | n/a |
| Unanswerable refused by the model | 10/16 (62%, 39-82%) | n/a | n/a |
| Near-misses the model declined on its own (Rule 3 test) | 9/13 (69%, 42-87%) | n/a | n/a |
| Answers citing a correct document | 24/25 (96%, 80-99%) | n/a | 12/12 (100%, 76-100%) |
| Multi-document answers citing every expected document | 6/7 (86%, 49-97%) | n/a | n/a |
| Follow-ups the rewrite changed | 6/6 (100%, 61-100%) | n/a | n/a |

Held-out: `/ask` latency not valid for these rows (the timings included our own pacing waits). Groq tokens per question that called the model (n=39): prompt median 3036, p95 3675; completion median 212, p95 639.

Stress set: `/ask` latency not valid for these rows (the timings included our own pacing waits). Groq tokens per question that called the model (n=12): prompt median 2836, p95 3102; completion median 592, p95 1009.
