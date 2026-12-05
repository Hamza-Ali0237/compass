# Evaluation protocol (fixed before running the expanded set)

Written and committed together with `split.json`, before any retrieval,
gate, or multi-document result existed for the expanded question set.

## Data

- `questions.json`: 82 questions (50 answerable, 32 unanswerable).
- `split.json`: dev and held-out halves, stratified by question type
  (answerable single, multi-document, follow-up; unanswerable near-miss,
  off-topic, injection), shuffled with seed 20260206. Made by
  `make_split.py`.
- The first 42 questions were written and scored in an earlier run, so we
  have seen how the system does on them. They are included unchanged and
  land in dev or held-out by the same random split. The other 40 were
  written from the documents alone, before any run, and were not edited
  afterwards.
- Held-out is never used to choose a setting. It is only used to report.

## Rule 1: rerank threshold

1. Sweep the rerank threshold from 0.20 to 0.90 in steps of 0.05, on dev
   only. The cosine pre-gate stays at its current value.
2. Choose the threshold that maximises the correct-refusal rate on dev
   unanswerable questions, subject to a false-refusal rate of at most 5%
   on dev answerable questions.
3. Ties go to the lower false-refusal rate, then to the lower threshold.
4. Report the chosen threshold, and the current default, on held-out.
5. Change the default only if held-out confirms a gain in correct refusal
   over the current default and the held-out false-refusal rate stays at or
   below 5%. Otherwise keep the default and report the finding.

## Rule 2: multi-document settings

Per-document cap (off, 2, 3, 4) crossed with top_k (5, 8), eight
configurations, evaluated on the reranked pool the pipeline already
produces. "Off" means no cap. For each we report, on multi-document
questions, recall (a relevant chunk is in the context) and the share where
every required document is in the context, plus the same two numbers
restricted to the top 5 of the context, and recall over all answerable
questions.

1. Choose on dev: the configuration with the highest share of
   multi-document questions with every required document in the context.
2. Ties go to the current default (cap 3, top_k 5), then to the smaller
   top_k, then to the smaller cap.
3. A configuration must not lower overall answerable recall on dev below
   the current default's.
4. Change the default only if held-out confirms the gain (a strictly higher
   share of multi-document questions with every document in the context)
   and overall held-out recall does not fall below the current default's.
   Otherwise keep the default and report the finding.

## Reporting

- Every rate is shown as count/total with a 95% Wilson interval.
- Held-out is the headline. Dev is shown for transparency.
- Latency is reported with the hardware and is not a headline.
- End-to-end (`run_e2e.py`) reports dev and held-out separately, with
  held-out as the headline. It is run by the repository owner.

## Rule 3: final rerank threshold default (added after Rule 1, before any stress run)

Why: Rule 1 chose 0.70 on the dev half, but an ad-hoc check on the sample
documents showed a vague, covered question ("What happens on my first day?")
scoring 0.578, so 0.70 would refuse it.

- `questions_stress.json` holds 12 short, underspecified questions the
  documents do cover, written from section headings alone, before any
  retrieval result. It is a stress set. It is never used for tuning and is
  not part of the dev or held-out split.
- Candidates: {0.33, 0.50, 0.60, 0.70}. The final default is the highest
  candidate with at most 1 of the 12 stress questions refused at the gate
  (`run_stress.py`).
- Exception: if the end-to-end run (`run_e2e.py`, with threshold 0.33) shows
  the model alone declines at least 75% of the held-out near-miss questions
  (13 of them, so at least 10), meaning not grounded and not refused by the
  gate, keep 0.33.
- Until the end-to-end result decides, the default stays at 0.33. The
  per-document cap (2) and top_k (8) from Rule 2 are unchanged.
