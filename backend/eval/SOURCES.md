# Evaluation document sources

Five public documents. We use them only for evaluation and the demo. Each
file is stored unmodified in `eval/docs/`; SHA-256 hashes are in
`eval/results.json`. Retrieved 2026-12-06.

| File | Source | License / status |
| --- | --- | --- |
| `gsa-tts-leave.md` | https://github.com/GSA-TTS/handbook/blob/c220f93896b39e9e4ab0f486a1d5bf346ac06e3e/pages/travel-and-leave/leave.md | Public domain (US government work) and CC0 1.0, per the repository's `LICENSE.md` |
| `gsa-tts-work-schedules.md` | https://github.com/GSA-TTS/handbook/blob/c220f93896b39e9e4ab0f486a1d5bf346ac06e3e/pages/general-information-and-resources/employee-resources-policies/work-schedules.md | Same |
| `gsa-tts-security-incidents.md` | https://github.com/GSA-TTS/handbook/blob/c220f93896b39e9e4ab0f486a1d5bf346ac06e3e/pages/general-information-and-resources/tech-policies/security-incidents.md | Same |
| `nist-sp-800-61r2.pdf` | https://nvlpubs.nist.gov/nistpubs/specialpublications/nist.sp.800-61r2.pdf (NIST SP 800-61 Rev. 2, Computer Security Incident Handling Guide) | The publication states it "is not subject to copyright in the United States" (US government work), attribution desired |
| `cisa-incident-response-playbooks.pdf` | https://www.cisa.gov/sites/default/files/2024-08/Federal_Government_Cybersecurity_Incident_and_Vulnerability_Response_Playbooks_508C.pdf (CISA, Federal Government Cybersecurity Incident and Vulnerability Response Playbooks) | US government work, marked TLP:CLEAR ("may be distributed without restriction"). It carries no explicit CC0 grant, so the licence basis is its status as a US federal work |

The GSA handbook repository (GSA-TTS/handbook) is archived. The commit above
is the version we used, so the files can be re-fetched exactly.

We did not use `app/sample_docs/`. The rerank and cosine thresholds were
tuned on those files, so scoring against them would be circular.

## How questions are labelled

`eval/questions.json` holds 42 questions. Each answerable question lists the
document and a short verbatim quote that contains the answer. A retrieved
chunk counts as relevant when it comes from that document and contains the
quote (whitespace-normalised). `run_eval.py` refuses to run if any quote is
missing from the chunks, so a PDF extraction quirk cannot silently count as
a miss. Multi-document questions list a quote per document. Follow-up
questions carry a short prior exchange and a hand-written standalone
rewrite. The unanswerable questions were checked by searching the documents
for their key terms; they are mostly in-domain near-misses, plus two
off-topic controls.
