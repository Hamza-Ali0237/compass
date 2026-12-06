# Demo script

Exact steps for recording the Compass demo. It uses the five public
evaluation documents, so what you see matches the evaluation in
`backend/eval/`. A recording takes about three minutes.

## Before you record

1. Start the app (see the root `README.md`: backend on port 8000, frontend on
   port 3000, or `docker compose up --build` and open port 7860).
2. Use a fresh browser profile or click "Clear documents" so the thread is
   empty. Each take needs an empty chat history, because the follow-up scene
   relies on it.
3. Documents are in `backend/eval/docs/`. Find them in Finder or your file
   manager ahead of time:
   - `gsa-tts-leave.md`
   - `gsa-tts-work-schedules.md`
   - `gsa-tts-security-incidents.md`
   - `nist-sp-800-61r2.pdf` (80 pages, 1.7 MB)
   - `cisa-incident-response-playbooks.pdf` (44 pages, 2.7 MB)
4. Keep the default settings (rerank threshold 0.33, cap 2, top_k 8).

**How the questions were chosen.** Each question below passes the honesty gate
at 0.33 and has its labelled evidence in the chunks that reach the model, as
checked by a retrieval run at the current defaults. That confirms retrieval,
not the wording of the model's answer, because the end-to-end run
(`backend/eval/run_e2e.py`) has not been run yet. Rehearse each question once
before recording and read the answer. If the wording is off, use the
alternate listed under the scene.

## Scene 1: upload (about 30 seconds)

1. Drag the five files onto the drop zone together, or one by one.
2. Wait for the document list to show each file with its chunk count. The two
   PDFs take a few seconds each (they are embedded locally).
3. Say: "Everything is embedded on this machine. Nothing leaves it until we
   ask a question."

## Scene 2: a cited answer (about 30 seconds)

Ask:

> How long do the records of an incident have to be kept under General Records Schedule 24?

Expected: three years, with a citation chip pointing to
`nist-sp-800-61r2.pdf` and a page number. Click the chip to jump to the
source card and show the snippet and match score.

Alternate (a Markdown source with a section name instead of a page): "What is
the maximum number of annual leave hours I can carry over from one leave year
to the next?" Expected: 240 hours, cited to `gsa-tts-leave.md`.

## Scene 3: a multi-document question (about 40 seconds)

Ask:

> What should we do with evidence when an incident happens at TTS, and how long does NIST say it should be kept?

Expected: an answer that combines the TTS incident policy (do not delete or
alter evidence) with NIST (keep a chain of custody; set a retention policy; the
General Records Schedule 24 figure), with citations to both
`gsa-tts-security-incidents.md` and `nist-sp-800-61r2.pdf`. This is the one in
the README screenshot.

Avoid for now: "If I want to vote on election day, which working time options
can I use under the leave policy and the schedules page?" It retrieves well,
but the model answered with a Markdown table and the page shows it as plain
text with pipe characters, because the page does not render tables.

Be honest on camera that this is the hardest kind of question: in our held-out
measurements the right documents reach the model for under half of
multi-document questions (see `backend/eval/RESULTS.md`).

## Scene 4: a follow-up (about 40 seconds)

Ask these two, one straight after the other:

> How much annual leave do I accrue per pay period if I have worked for the federal government fewer than 3 years?

Expected: 4 hours per pay period, cited to `gsa-tts-leave.md`. Then:

> And between 3 and 15 years?

Expected: 6 hours per pay period. Under the answer the page shows how we read
the follow-up, something like "How much annual leave do I accrue per pay
period if I have worked between 3 and 15 years?". Point at that line: it is
the standalone question we searched on.

## Scene 5: a "we don't know" refusal (about 30 seconds)

Ask:

> What is the capital of Australia?

Expected: "We don't have anything in the uploaded documents that answers
this", labelled "No grounded answer", no citations. This refusal is
deterministic: the reranker scores it 0.26, under the 0.33 floor, so we never
call the language model at all.

Be honest that this is the easy case. The gate does not reliably catch
in-domain questions the documents do not cover (for example "How many weeks of
sabbatical leave does TTS offer after five years of service?"). Those reach the
model, which is told to say it does not know. Whether it does is what
`run_e2e.py` measures. Do not use that question in a recording until that
result is in and shows the model declines it.

## After recording

Click "Clear documents" so the next take starts clean. The GIF and video links
go in the README's Demo section once the files exist.
