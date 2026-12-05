# Stress sets: gate-level results

Generated 2026-12-06 by `eval/run_stress.py`. Stress A is 12 short questions about the evaluation documents (section-heading words). Stress B is 10 natural, underspecified questions about the bundled sample documents. All are answerable, so a refusal is a false refusal. Rule 3 and its amendment are in `eval/PROTOCOL.md`. Counts with 95% Wilson intervals.

| Rerank threshold | Stress A refused | Stress B refused | Combined refused (rule: at most 2 of 22) | Within the rule |
| --- | --- | --- | --- | --- |
| 0.33 | 0/12 (0%, 0-24%) | 0/10 (0%, 0-28%) | 0/22 (0%, 0-15%) | yes |
| 0.50 | 0/12 (0%, 0-24%) | 1/10 (10%, 2-40%) | 1/22 (5%, 1-22%) | yes |
| 0.60 | 0/12 (0%, 0-24%) | 1/10 (10%, 2-40%) | 1/22 (5%, 1-22%) | yes |
| 0.70 | 0/12 (0%, 0-24%) | 5/10 (50%, 24-76%) | 5/22 (23%, 10-43%) | no |

By the gate alone, the highest candidate within the rule is **0.60**. The end-to-end exception in the protocol can still keep 0.33.

### Stress B (sample documents)

| Question | Cosine | Top rerank score | Refused at 0.33 / 0.50 / 0.60 / 0.70 | Evidence in top 5 |
| --- | --- | --- | --- | --- |
| Can I work from another country? | 0.679 | 0.799 | ok / ok / ok / ok | yes |
| How does sick leave work? | 0.722 | 0.624 | ok / ok / ok / refused | yes |
| When is my laptop ordered? | 0.625 | 0.631 | ok / ok / ok / refused | yes |
| What are the core hours? | 0.738 | 0.927 | ok / ok / ok / ok | yes |
| Is there a home office budget? | 0.612 | 0.349 | ok / refused / refused / refused | yes |
| What if I click a phishing link? | 0.622 | 0.631 | ok / ok / ok / refused | yes |
| What is the parental leave? | 0.703 | 0.625 | ok / ok / ok / refused | yes |
| Can I use text messages for two-factor? | 0.709 | 0.755 | ok / ok / ok / ok | yes |
| How long do I have to file expenses? | 0.751 | 0.731 | ok / ok / ok / ok | yes |
| When do I need to finish security training? | 0.763 | 0.785 | ok / ok / ok / ok | yes |

### Stress A (evaluation documents)

| Question | Cosine | Top rerank score | Refused at 0.33 / 0.50 / 0.60 / 0.70 | Evidence in top 5 |
| --- | --- | --- | --- | --- |
| Jury duty? | 0.719 | 0.738 | ok / ok / ok / ok | yes |
| Weather leave | 0.711 | 0.732 | ok / ok / ok / ok | yes |
| Unpaid leave rules | 0.751 | 0.708 | ok / ok / ok / ok | yes |
| Compressed schedule? | 0.673 | 0.773 | ok / ok / ok / ok | yes |
| Holiday pay on a flexible schedule | 0.85 | 0.903 | ok / ok / ok / ok | yes |
| Reporting phishing | 0.79 | 0.754 | ok / ok / ok / ok | yes |
| What is an incident? | 0.776 | 0.925 | ok / ok / ok / ok | no |
| Responder rules | 0.728 | 0.787 | ok / ok / ok / ok | yes |
| Containment strategy | 0.795 | 0.933 | ok / ok / ok / ok | yes |
| Evidence retention | 0.798 | 0.876 | ok / ok / ok / ok | yes |
| CISA preparation phase | 0.697 | 0.912 | ok / ok / ok / ok | yes |
| Vulnerability response | 0.781 | 0.914 | ok / ok / ok / ok | yes |
