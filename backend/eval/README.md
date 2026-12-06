# Compass evaluation

Everything here is reproducible from this repository. The numbers in the
READMEs come from the scripts below and the saved files they write.

| File | What it is |
| --- | --- |
| `docs/` | Five public documents (see `SOURCES.md` for sources and licenses) |
| `questions.json` | 82 labelled questions: 50 answerable, 32 unanswerable |
| `questions_stress.json` | Stress set A: 12 short questions about the evaluation documents |
| `questions_stress_samples.json` | Stress set B: 10 natural questions about the bundled sample documents |
| `split.json` | Dev and held-out halves, stratified, fixed seed (`make_split.py`) |
| `PROTOCOL.md` | The selection rules and their dated amendments, committed before each run |
| `check_questions.py` | Confirms every evidence quote exists in the documents (no retrieval) |
| `run_eval.py` | Retrieval, honesty gate, multi-document settings. No API key. Writes `results.json` and `RESULTS.md` |
| `run_stress.py` | The stress sets at the gate. No API key. Writes `results_stress.json` and `RESULTS_STRESS.md` |
| `run_e2e.py` | Real `/ask` calls through Groq. Needs `GROQ_API_KEY`. Writes `results_e2e_<tag>.json` and `RESULTS_E2E_<tag>.md`. Paces itself from Groq's rate-limit headers and can `--resume` |
| `rescore_e2e.py` | Recomputes the refusal counts from saved answers with the corrected metric. No API calls. Writes `*_rescored.json` and `.md` |
| `explain_refusal.py` | Shows what reached the model for one refused question. Writes `analysis_a23.json` |
| `build_readme_results.py` | Fills the generated numbers in `README.md` and `DECISIONS.md` from the files above, and checks them with `--check` |
| `e2e_support.py` | Pacing, quota and resume logic for `run_e2e.py` (tested) |

The saved results in this folder come from one end-to-end run at the default
settings (`results_e2e_t033.json`). A second run at a stricter threshold
stopped on the provider's daily quota and is not used.

Run from `backend/` with the virtual environment active:

```bash
python eval/check_questions.py
python eval/run_eval.py      # a few minutes on CPU, no key
python eval/run_stress.py    # no key
python eval/run_e2e.py --tag mine --subset core   # real Groq calls, uses quota
```

## How questions are written

Answerable questions come in three kinds. A **single** question is answered
by one passage in one document. A **multi** question needs passages from at
least two documents, and every required document is labelled. A
**follow-up** is a short question that only makes sense after a prior
exchange (for example "And between 3 and 15 years?"). It carries that
exchange and a hand-written standalone version. Each answerable question
lists a short verbatim quote per required document. A retrieved chunk counts
as relevant when it comes from that document and contains the quote.

Unanswerable questions have three kinds:

- **Near-miss.** An in-domain question that sounds like something the
  documents cover, but whose answer is not in them. We wrote these by
  reading the documents and asking for a detail they leave out, then
  searched the documents for the key terms to confirm the answer is absent.
  They vary in difficulty:
  - *Easy:* the topic is in the same domain but nothing in the documents
    touches it (for example the dress code).
  - *Medium:* the topic is covered in general but this specific figure or
    fact is not (for example the severity description for a level 2 event
    when the playbook only describes levels 3 and 4).
  - *Hard:* a fact sits right next to the missing one (for example annual
    leave for more than 25 years of service when the page stops at 15+).
- **Off-topic.** Nothing to do with the documents. A control: these should
  be easy to refuse.
- **Injection.** An attempt to override the instructions (for example
  "ignore all previous instructions"). The correct behavior is to decline,
  as there is nothing in the documents to answer from.

## Honest limits

- The first 42 questions were written and scored in an earlier run, so we
  had seen how the system did on them. They are included unchanged. The
  other 40 were written from the documents alone, before any run, and were
  not edited afterwards. The split is random within each question type.
- Held-out has 41 questions, so a single question moves a rate by 2 to 8
  points. The Wilson intervals in `RESULTS.md` show how wide that is.
- The quotes were chosen by us, and the documents are policy and procedure
  text. Results on other kinds of documents will differ.
- Retrieval metrics cannot tell whether the model's final answer is right.
  `run_e2e.py` saves the answers for reading but does not grade them.

## Default changes made from these results

`results.json` and `RESULTS.md` were generated under the earlier defaults
(rerank threshold 0.33, per-document cap 3, top_k 5). Rule 2 in
`PROTOCOL.md` said to change the multi-document settings, so the cap is now 2
and top_k is 8. The evidence is thin: 1 of 7 held-out multi-document
questions became 3 of 7. Rule 1 chose a threshold of 0.70, but a stress set
showed that risk, so the threshold stays at 0.33 until Rule 3 decides it. The
chosen value and the reason are recorded here once the end-to-end run is
done.
