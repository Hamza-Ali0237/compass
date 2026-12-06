# End-to-end results, rescored with the corrected refusal metric

From the saved answers in `results_e2e_t033.json`, by `eval/rescore_e2e.py`, with no API calls. This is a post-hoc correction of the pre-registered metric; see the amendment in `eval/PROTOCOL.md`. Original means grounded whenever a source was cited. Corrected also treats an answer whose first sentence matches the fixed refusal patterns as a refusal. Held-out is the headline. Counts with 95% Wilson intervals. Latency is not reported: the timings in this run included our own pacing waits and are not valid.

## Held-out (headline)

| Metric | Original | Corrected |
| --- | --- | --- |
| Answerable questions answered with a citation | 24/25 (96%, 80-99%) | 24/25 (96%, 80-99%) |
| False refusals (answerable, reported not grounded) | 1/25 (4%, 1-20%) | 1/25 (4%, 1-20%) |
| Correct refusals (unanswerable, reported not grounded) | 12/16 (75%, 51-90%) | 15/16 (94%, 72-99%) |
| Unanswerable refused by the gate | 2/16 (12%, 3-36%) | 2/16 (12%, 3-36%) |
| Unanswerable refused by the model | 10/16 (62%, 39-82%) | 13/16 (81%, 57-93%) |
| Near-misses the model declined on its own (the Rule 3 test) | 9/13 (69%, 42-87%) | 12/13 (92%, 67-99%) |
| Answers citing a correct document | 24/25 (96%, 80-99%) | 24/25 (96%, 80-99%) |
| Multi-document answers citing every expected document | 6/7 (86%, 49-97%) | 6/7 (86%, 49-97%) |

## Stress set A

| Metric | Original | Corrected |
| --- | --- | --- |
| Answerable questions answered with a citation | 12/12 (100%, 76-100%) | 12/12 (100%, 76-100%) |
| False refusals (answerable, reported not grounded) | 0/12 (0%, 0-24%) | 0/12 (0%, 0-24%) |
| Correct refusals (unanswerable, reported not grounded) | n/a | n/a |
| Unanswerable refused by the gate | n/a | n/a |
| Unanswerable refused by the model | n/a | n/a |
| Near-misses the model declined on its own (the Rule 3 test) | n/a | n/a |
| Answers citing a correct document | 12/12 (100%, 76-100%) | 12/12 (100%, 76-100%) |
| Multi-document answers citing every expected document | n/a | n/a |

## Rule outcome

Corrected held-out near-misses declined by the model alone: **12 of 13**. The rule needs at least 10 of 13. Outcome: **keep 0.33**. (The literal pre-registered outcome, with the original metric, was 0.60.)

## Answers whose status changed

| Question | Set | Original | Corrected |
| --- | --- | --- | --- |
| U03: Does TTS pay for a home office desk or chair? | heldout | grounded | refusal (not grounded) |
| U20: What phone number do I call to reach the GSA Incident Response team? | heldout | grounded | refusal (not grounded) |
| U21: Who is the information system security officer for Login.gov? | heldout | grounded | refusal (not grounded) |
