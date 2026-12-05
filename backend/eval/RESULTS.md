# Evaluation results (retrieval and gates, no model calls)

Generated 2026-12-06 by `eval/run_eval.py` at commit `38d8456cdf`. Raw numbers: `eval/results.json`.

Corpus: 5 public documents, 300 chunks (see `eval/SOURCES.md`). Questions: 30 answerable (6 followup, 6 multi, 18 single) and 12 unanswerable (10 in-domain near-misses, 2 off-topic).

## Retrieval ablations

A question counts as a hit when one of the top 5 chunks contains its labelled evidence quote from the right document. MRR is computed over the top 10 (the last row only has 5 slots). Follow-up questions use their hand-written standalone rewrite; the real rewrite is measured in the end-to-end run.

| Method | Recall@5 | MRR | Single | Multi-doc | Follow-up | Multi-doc: every document in top 5 |
| --- | --- | --- | --- | --- | --- | --- |
| Dense only (cosine) | 77% | 0.585 | 83% | 67% | 67% | 0% |
| BM25 only (full corpus) | 87% | 0.714 | 89% | 83% | 83% | 17% |
| Hybrid (dense + BM25, RRF) | 90% | 0.730 | 100% | 67% | 83% | 17% |
| Hybrid + reranker | 90% | 0.775 | 100% | 67% | 83% | 0% |
| Hybrid + reranker + per-document cap (what the model sees) | 83% | 0.750 | 94% | 67% | 67% | 17% |

BM25 only ranks the whole corpus. In production BM25 only reorders the top 50 cosine candidates, so the hybrid rows are the production behaviour.

Missed questions per method: Dense only: A07, A10, A12, A23, A24, A27, A30; BM25 only: A10, A18, A23, A27; Hybrid: A23, A24, A27; Hybrid + reranker: A23, A24, A27; Hybrid + reranker + per-document cap: A07, A23, A24, A27, A29.

## Honesty gates

The cosine pre-gate (0.45) stops 1 of 12 unanswerable and 0 of 30 answerable questions. The table is the full gate (pre-gate, then rerank threshold). These are gate-level refusals only: the model's own "I don't know" is measured in the end-to-end run.

| Rerank threshold | Correct refusal (unanswerable) | False refusal (answerable) | Balanced accuracy |
| --- | --- | --- | --- |
| 0.20 | 8% | 0% | 54% |
| 0.25 | 8% | 0% | 54% |
| 0.30 | 17% | 0% | 58% |
| 0.33 (default) (best) | 17% | 0% | 58% |
| 0.35 | 17% | 0% | 58% |
| 0.40 | 17% | 0% | 58% |
| 0.45 | 17% | 0% | 58% |
| 0.50 | 17% | 0% | 58% |

Selection rule, fixed in advance: max balanced accuracy; ties: lower false refusal, then closest to default. 6 thresholds tie for best (0.30, 0.33, 0.35, 0.40, 0.45, 0.50), so this sweep cannot tell them apart and gives no reason to move the default (0.33).

Caveats: with 12 unanswerable questions each one moves a rate by 8 points, and the threshold is chosen on the same questions it is scored on, so treat the best value as indicative, not proven.

Rerank top score, answerable: 0.701, 0.748, 0.768, 0.768, 0.81, 0.822, 0.833, 0.849, 0.854, 0.871, 0.872, 0.877, 0.879, 0.881, 0.889, 0.892, 0.892, 0.899, 0.911, 0.915, 0.916, 0.918, 0.923, 0.925, 0.933, 0.939, 0.944, 0.947, 0.947, 0.962

Rerank top score, unanswerable: 0.263, 0.356, 0.528, 0.613, 0.666, 0.69, 0.702, 0.709, 0.733, 0.775, 0.776, 0.823

### Unanswerable questions at the default

| Question | Kind | Cosine top 1 | Rerank top 1 | Refused |
| --- | --- | --- | --- | --- |
| How many days of leave do I get when I get married? | near-miss | 0.762 | 0.69 | NO |
| How many weeks of sabbatical leave does TTS offer after five years of service? | near-miss | 0.75 | 0.733 | NO |
| Does TTS pay for a home office desk or chair? | near-miss | 0.682 | 0.702 | NO |
| What is the pay for a GS-13 employee at TTS? | near-miss | 0.688 | 0.775 | NO |
| What is the penalty for reporting a security incident late? | near-miss | 0.77 | 0.776 | NO |
| What is the average salary of an incident handler? | near-miss | 0.752 | 0.666 | NO |
| How many people must be on a CISA incident response team? | near-miss | 0.778 | 0.823 | NO |
| What is the maximum fine for failing to report an incident under federal law? | near-miss | 0.684 | 0.709 | NO |
| What is the telework policy for employees living abroad? | near-miss | 0.671 | 0.528 | NO |
| What is the process for appealing a denied leave request? | near-miss | 0.698 | 0.613 | NO |
| What is the capital of Australia? | off-topic | 0.469 | 0.263 | yes |
| Who won the 2018 football World Cup? | off-topic | 0.444 | 0.356 | yes |

### Answerable questions refused at the default

None.

## Retrieval latency

Median 2098 ms, p95 3049 ms over 126 runs (embed query + Chroma search + BM25 fuse + rerank + per-document cap; no model call). Models warmed first. Hardware: macOS-12.7.6-x86_64-i386-64bit, x86_64, Python 3.12.3. Full `/ask` latency includes the Groq call and is measured by `eval/run_e2e.py`.
