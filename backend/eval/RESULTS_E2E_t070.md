# End-to-end results (real `/ask`, real Groq calls)

**PARTIAL: 9 of 53 questions so far. Resume the run to finish.**

Generated 2026-12-06 by `eval/run_e2e.py` with `openai/gpt-oss-120b`, rerank threshold 0.7, per-document cap 2, top_k 8. Same dev and held-out split as `RESULTS.md`; **held-out is the headline**. The stress set is short, underspecified questions the documents cover (never used for tuning). Rates are count/total with a 95% Wilson interval. Answer quality is not auto-judged; answers are in the JSON output.

| Metric | Held-out | Dev | Stress set |
| --- | --- | --- | --- |
| Answerable questions answered with a citation | 8/9 (89%, 56-98%) | n/a | n/a |
| False refusals (answerable, reported not grounded) | 1/9 (11%, 2-44%) | n/a | n/a |
| Correct refusals (unanswerable, reported not grounded) | n/a | n/a | n/a |
| Unanswerable refused by the gate | n/a | n/a | n/a |
| Unanswerable refused by the model | n/a | n/a | n/a |
| Near-misses the model declined on its own (Rule 3 test) | n/a | n/a | n/a |
| Answers citing a correct document | 8/9 (89%, 56-98%) | n/a | n/a |
| Multi-document answers citing every expected document | n/a | n/a | n/a |
| Follow-ups the rewrite changed | n/a | n/a | n/a |

Held-out: `/ask` latency not valid for these rows (the timings included our own pacing waits). Groq tokens per question that called the model (n=9): prompt median 3181, p95 3726; completion median 200, p95 321.
