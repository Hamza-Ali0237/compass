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

## Amendment to Rule 3: stress set B (added before stress B was run)

**What changed.** The stress set is now stress A (12 questions, written from
section headings of the evaluation documents) plus stress B (10 questions,
`questions_stress_samples.json`, about the three sample documents that
`POST /documents/sample` loads, which is what a first-time visitor sees). The
threshold rule becomes: the highest value in {0.33, 0.50, 0.60, 0.70} with at
most **2 of 22** stress questions refused at the gate. The end-to-end
exception (the model alone declines at least 10 of the 13 held-out
near-misses, so keep 0.33) is unchanged, and the default stays 0.33 until it
is decided.

**Why.** Stress A was too easy. Its questions reuse the headings' own words,
which appear verbatim in the evaluation documents, so every threshold passed
and it did not reproduce the failure that prompted Rule 3: an ad-hoc question
on the sample documents, "What happens on my first day?", scored 0.578 and
would be refused at 0.70.

**What was seen.** The repository owner and the author had both seen that
0.578 result, and the author had seen a handful of other ad-hoc scores on the
sample documents (for example "Can I work remotely?" at 0.742). Stress B was
written afterwards, but not blind to those. To limit the bias, the "first
day" question is excluded from stress B, no stress B question repeats an
earlier ad-hoc question, and the 10 questions were written once from the
sample documents' text, before any stress B run. Stress B is a stress set: it
is never used for tuning, and it is checked at the gate level only (it is not
part of `run_e2e.py`).

**How it runs.** `run_stress.py` checks stress A against the evaluation
corpus and stress B against the sample documents alone (each in its own
collection, as a visitor would have them), then reports each set and the
combined 22 at the four thresholds.

## Amendment to Rule 3: a post-hoc correction of the "declined" metric (written before rescoring)

**What happened.** The end-to-end run at threshold 0.33 (`results_e2e_t033.json`,
53 of 53 questions) counted a question as declined by the model only when the
response was reported as not grounded, and the pipeline reports an answer as
grounded whenever it cites a source. Held-out near-misses declined by the model
alone came to 9 of 13. Reading the four unsupported near-misses the metric
counted as answered, three were explicit refusals that still cited a source
(for example "I do not know the phone number ... [1]"). So the metric
miscounts explicit refusals that cite something.

**The literal outcome.** Under the rule exactly as pre-registered, 9 of 13 is
below the 10 of 13 needed, so the exception does not apply and the threshold
rule's literal outcome is 0.60. We record that here. This amendment is a
post-hoc metric correction, made after seeing the answers, and we say so
plainly. The corrected result is the one that decides.

**The correction.** An answer is a *refusal* when its first sentence matches
the fixed pattern list below. The first sentence is the text up to the first
sentence-ending `.`, `!` or `?` followed by whitespace, or the first line break,
after removing leading markdown (`*`, `_`, `>`, `#`), lowercasing, and replacing
curly apostrophes with `'`. "Declined by the model" means a refusal that was
not already refused by the gate. A refusal is never "grounded".

The pattern list (Python regular expressions, searched with `re.search` on the
normalised first sentence). It is fixed now and will not be edited after any
count is seen:

```
^(?:based on [^,]{0,60},\s*)?(?:i|we) (?:do not|don't|cannot|can't|could not|couldn't) (?:know|find)\b
^(?:based on [^,]{0,60},\s*)?(?:i|we) (?:do not|don't) have\b.{0,40}\b(?:information|answer)\b
^we don't have anything in the uploaded documents
^(?:the|these|none of the) (?:provided |uploaded |supplied |cited )?(?:documents?|context|sources?|policies|policy|sections?|excerpts?|passages?)(?: provided)? (?:do not|does not|don't|doesn't|did not) (?:say|state|mention|contain|cover|address|specify|include|provide|describe)\b
\b(?:is|are) not mentioned\b
\b(?:does|do) not say\b
^there is no (?:information|mention)\b
```

Known limit: a real answer whose first sentence happens to say something like
"X is not mentioned, but Y applies" matches and is treated as a refusal. A normal
answer that says "I do not know" later in the text does not match, because only
the first sentence is read.

**The rescoring.** `rescore_e2e.py` recomputes declined and grounded from the
saved answers with no API calls, and shows the original and corrected counts
side by side. The 0.70 end-to-end run did not complete and is not used or cited.

**The rule, applied to the corrected count.** If the corrected number of
held-out near-miss questions declined by the model alone is at least 10 of 13,
the default threshold stays 0.33. Otherwise it is set to 0.60 (the highest
candidate within 2 of 22 stress false refusals). The product also adopts the
same first-sentence rule: an answer that matches is returned as not grounded,
with no citations.
