# Decisions

Each setting below is tied to a result from `backend/eval/`. We show the
evidence we have and say where we have none. The figures are generated from the
saved evaluation files (`backend/eval/build_readme_results.py`), not typed by
hand. Held-out is the half of the questions we did not tune on; dev is the half
we did. Rates are count/total with a 95% Wilson interval, and the sets are
small, so read the intervals.

## 1. Hybrid search, not dense search alone

We search by meaning and by exact words and combine them. Policy and
procedure text is full of exact terms (a number of days, a form, an acronym)
that an embedding can blur.

<!-- D_HYBRID:BEGIN -->
Recall@5 on the labelled evidence (count/total, 95% interval):

| Method | Held-out | Dev |
| --- | --- | --- |
| Dense only (cosine) | 20/25 (80%, 61-91%) | 18/25 (72%, 52-86%) |
| BM25 only (whole corpus) | 20/25 (80%, 61-91%) | 22/25 (88%, 70-96%) |
| Hybrid (dense + BM25, RRF) | 22/25 (88%, 70-96%) | 19/25 (76%, 57-89%) |

MRR on held-out: dense 0.593, BM25 0.725, hybrid 0.734. Multi-document questions with every required document in the top 5: dense 1/7 (14%, 3-51%), hybrid 2/7 (29%, 8-64%) (held-out).

The honest reading: hybrid beats dense-only on both halves (18 to 19 of 25 on dev, 20 to 22 of 25 on held-out), but the gain is modest and the intervals overlap. On dev, BM25 alone (22 of 25) was ahead of hybrid, which is a reminder that exact words matter a lot in policy text.
<!-- D_HYBRID:END -->

## 2. Reciprocal Rank Fusion to combine them

We use Reciprocal Rank Fusion with the constant 60 from the original paper.
The reason is practical: it needs no score calibration between a cosine
similarity and a BM25 score, because it only uses ranks, and it has one
parameter. We tested no other fusion method, so no result here favours RRF over
the alternatives. The evidence for combining the two rankings at all is in the
table above. BM25 scores only the 50 closest candidates by cosine, not the
whole corpus, which keeps the work bounded on a large store. In the
evaluation's BM25-only row it ranks the whole corpus, so that row is not the
production behaviour.

## 3. A cross-encoder reranker, and this small one

After fusion, a cross-encoder reads the question and each candidate together
and re-sorts the top 20. We chose `jinaai/jina-reranker-v1-tiny-en` because it
runs on CPU through ONNX with no PyTorch, which matters for Intel macOS and for
free CPU hosting. We did not compare it with a larger reranker.

<!-- D_RERANK:BEGIN -->
| Step | Held-out recall@5 | Held-out MRR | Dev recall@5 | Dev MRR |
| --- | --- | --- | --- | --- |
| Hybrid (RRF) | 22/25 (88%, 70-96%) | 0.734 | 19/25 (76%, 57-89%) | 0.671 |
| Hybrid + reranker | 23/25 (92%, 75-98%) | 0.733 | 22/25 (88%, 70-96%) | 0.768 |

The reranker's gain is clear on dev and small on held-out, where MRR is unchanged (0.734 to 0.733). We did not compare it with any other reranker.
<!-- D_RERANK:END -->

## 4. Chunk size and overlap

<!-- D_CHUNK:BEGIN -->
The chunks are 2000 characters with 300 of overlap, which gives 300 chunks over the five evaluation documents. We did not run a chunk-size ablation. The one result that bears on it is that all 86 labelled evidence quotes (checked by `eval/check_questions.py`) fall inside a single chunk, so these sizes did not split a short fact in two. Whether smaller or larger chunks retrieve better is untested.
<!-- D_CHUNK:END -->

## 5. Per-document cap 2 and top 8

A question that spans two documents needs a chunk from each. With no cap, one
long document can fill the context. The cap keeps a second document in, and
more chunks (top 8) leave room for it. The setting came from a rule we fixed
before running: pick, on dev, the configuration that puts every required
document in the context most often without lowering overall recall, then adopt
it only if held-out confirms the gain.

<!-- D_CAP:BEGIN -->
| Setting | Multi-document: every document in context | All answerable: recall |
| --- | --- | --- |
| Earlier default, cap 3 and top 5, held-out | 1/7 (14%, 3-51%) | 22/25 (88%, 70-96%) |
| Current default, cap 2 and top 8, held-out | 3/7 (43%, 16-75%) | 23/25 (92%, 75-98%) |
| Earlier default, dev | 2/7 (29%, 8-64%) | 21/25 (84%, 65-94%) |
| Current default, dev | 4/7 (57%, 25-84%) | 21/25 (84%, 65-94%) |

Seven multi-document questions per half is very little: one question is 14 points. The gain is real in the data and fragile as evidence. Sending 8 chunks costs more model tokens: held-out prompts had a median of 3036 and a p95 of 3675 tokens. We did not measure token use at top 5, so we cannot state the exact increase.
<!-- D_CAP:END -->

## 6. The refusal threshold: the full story

The rerank threshold is the gate that says "we don't know" without calling the
model. The default is 0.33. How we got there is worth reading in full, because
it includes a mistake in our own metric.

<!-- D_THRESHOLD:BEGIN -->
1. **Rule 1 (dev sweep).** Fixed in advance, on dev: the threshold that maximises correct refusal subject to at most 5% false refusal. It picked 0.70. On held-out that refused 8/16 (50%, 28-72%) unsupported questions against 2/16 (12%, 3-36%) at 0.33, with 0/25 (0%, 0-13%) false refusals.
2. **A warning sign.** Before acting on it, an ad-hoc check on the bundled sample documents showed a clearly covered question, "What happens on my first day?", scoring 0.578. That would be refused at 0.70.
3. **Stress sets.** Stress A (short questions from section headings) was too easy: 0/12 (0%, 0-24%) refused at 0.70. Stress B (natural questions about the sample documents, written after the 0.578 was seen, which we say in the protocol) reproduced the problem. Refused at 0.33 / 0.50 / 0.60 / 0.70: 0/10 (0%, 0-28%) / 1/10 (10%, 2-40%) / 1/10 (10%, 2-40%) / 5/10 (50%, 24-76%).
4. **The literal outcome of the pre-registered rule.** The end-to-end run at 0.33 counted 9/13 (69%, 42-87%) in-domain near-misses as declined by the model alone. The exception needed at least 10 of 13, so by the rule as written the final threshold was the highest candidate within 2 of 22 stress false refusals: 0.60.
5. **The metric defect.** That count treated an answer as declined only if it was reported as not grounded, and the pipeline reports an answer as grounded whenever it cites a source. Three of the four near-misses it counted as answered were explicit refusals that still cited something, for example "I do not know the phone number ... [1]".
6. **The correction, disclosed as post-hoc.** We fixed a list of refusal openings, recorded it in `backend/eval/PROTOCOL.md` before rescoring, and rescored the saved answers with no new API calls: 12/13 (92%, 67-99%) declined. We made this correction after seeing the answers, which is why we show both counts everywhere.
7. **Final value: 0.33.** With the corrected count at or above 10 of 13, the exception applies and the threshold stays. A stricter gate is not needed to make near-misses decline, and it refuses natural, covered questions. The product also now returns such an answer as not grounded, with no citations.
8. **The remaining margin.** "Is there a home office budget?" scores 0.349 against 0.33, a margin of 0.019, because the sample handbook says "stipend". A different phrasing could fall under the gate.
<!-- D_THRESHOLD:END -->

The protocol, with the dated amendments, is `backend/eval/PROTOCOL.md`. The
correction and its original counts side by side are in
`backend/eval/RESULTS_E2E_t033_rescored.md`.

## 7. A refusal that cites is not grounded

The pipeline used to report an answer as grounded whenever it cited a source.
The model sometimes writes "I do not know ... [1]", so that rule let a refusal
through as grounded. Now an answer whose first sentence matches the fixed
refusal patterns is returned as not grounded, with no citations and no `[n]`
markers, and the interface shows no source chips for it. Only the first sentence
is read, so a real answer that says "I do not know" later stays grounded. The
known cost: a real answer whose first sentence reads like "X is not mentioned,
but Y applies" is treated as a refusal. The response shape of `/ask` did not
change.

## 8. One wrongly refused question, and why

We report this one and do not fix it.

<!-- D_A23:BEGIN -->
The question was "What do NIST and CISA say about letting an attacker keep access so that we can watch what they do?" and it needs one passage from each of nist-sp-800-61r2.pdf, cisa-incident-response-playbooks.pdf. The model answered "I do not know based on the provided documents.". We checked what it was given: of the 8 chunks sent to it, 0 held either passage, and neither passage was even among the 20 candidates the reranker scored. The reranker's top score for the irrelevant chunks was still 0.701, well above the gate, so the gate could not have caught this.
<!-- D_A23:END -->

So this was a retrieval miss, not a bad refusal by the model. The wording of the
question ("letting an attacker keep access so that we can watch what they do")
shares almost nothing with the sentences that answer it ("allows the compromise
to continue", "directing the adversary to a sandbox"). Hybrid search leans on
shared words, and the embedding did not bridge the gap either. A query rewrite
that expands synonyms, or a second retrieval pass, would be the places to look.
We have not tried either.
