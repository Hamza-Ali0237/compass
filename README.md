# Compass

Compass answers questions from your own documents, cites the passage each
answer came from, and says so when the documents do not cover the question.

![Compass: documents, a question, a cited answer](docs/images/readme-hero-16x9.png)

## Demo

The public demo is offline. It depended on one shared free model quota that
any visitor could use up, so we provide a recorded demo instead.

- Video: _link to come_
- GIF: _upload, question, cited answer: to come_

Screenshots from a local run, using the public documents in `backend/eval/docs`:

| Upload | A cited answer |
| --- | --- |
| ![Five documents uploaded](docs/images/01-upload.png) | ![A cited answer with a source card](docs/images/02-cited-answer.png) |

| A multi-document answer | A follow-up, read in context |
| --- | --- |
| ![An answer drawing on two documents](docs/images/03-multi-document.png) | ![A follow-up and how we read it](docs/images/04-follow-up.png) |

| A question the documents do not cover |
| --- |
| ![A refusal with no citations](docs/images/05-refusal.png) |

The exact steps and questions are in [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).

## At a glance

<!-- GLANCE:BEGIN -->
- **Answers point to their source.** On 41 held-out questions (from a set of 82), 24/25 (96%, 80-99%) answerable questions were answered with a citation, and 6/7 (86%, 49-97%) multi-document answers cited every document they needed.
- **It says so when the documents do not cover a question.** 15/16 (94%, 72-99%) unsupported held-out questions were declined: 2 by the retrieval gate and 13 by the model. In-domain near-misses were the hard case: 12/13 (92%, 67-99%) were declined by the model on its own.
- **Hybrid search with a reranker finds the right passage.** The labelled evidence was in the top 5 for 23/25 (92%, 75-98%) held-out questions, against 20/25 (80%, 61-91%) for dense search alone.
<!-- GLANCE:END -->

## How it works

- **Ingest.** We parse PDF, TXT and Markdown, split the text into overlapping
  chunks (cut at headings where there are any), embed each chunk locally, and
  store it in a per-visitor Chroma collection.
- **Retrieve.** We search by meaning (embeddings) and by exact words (BM25),
  merge the two rankings with Reciprocal Rank Fusion, then a cross-encoder
  reranker reads each candidate against the question and re-sorts them.
- **Gate.** If nothing matches well, we answer "we don't know" without calling
  the language model. A second gate, the reranker score, runs after the first.
- **Answer.** The best chunks go to the model with strict instructions: answer
  only from this context, cite each claim as [n], say so if the context does
  not cover it. We keep only the sources the answer actually cites, and an
  answer that opens with a refusal is returned as not grounded.
- **Remember.** A short chat history per visitor lets a follow-up such as "and
  for contractors?" be rewritten into a standalone question before retrieval.

The diagrams are in [`docs/architecture.md`](docs/architecture.md), and a
plain-language tour of the code is in [`WALKTHROUGH.md`](WALKTHROUGH.md).

## Results

<!-- RESULTS:BEGIN -->
All figures are from the held-out half of 82 labelled questions (25 answerable, 16 unanswerable), over five public documents (300 chunks). Settings were chosen on the other half. Rates are count/total with a 95% Wilson interval.

### Retrieval: does the right passage come back?

| Method | Recall@5 | MRR | Multi-document: every document in top 5 |
| --- | --- | --- | --- |
| Dense only (cosine) | 20/25 (80%, 61-91%) | 0.593 | 1/7 (14%, 3-51%) |
| BM25 only (whole corpus) | 20/25 (80%, 61-91%) | 0.725 | 3/7 (43%, 16-75%) |
| Hybrid (dense + BM25, RRF) | 22/25 (88%, 70-96%) | 0.734 | 2/7 (29%, 8-64%) |
| Hybrid + reranker | 23/25 (92%, 75-98%) | 0.733 | 1/7 (14%, 3-51%) |
| Hybrid + reranker + cap 2, top 8 (what the model sees) | 23/25 (92%, 75-98%) | 0.729 | 1/7 (14%, 3-51%) |

### Honest refusals: gate and model, original and corrected metric

Held-out. "Original" counts an answer as grounded whenever it cites a source. "Corrected" also treats an answer that opens with an explicit refusal ("I do not know ...") as a refusal. The correction was made after we saw the answers; see `DECISIONS.md`.

| Metric | Original | Corrected |
| --- | --- | --- |
| Unsupported questions declined | 12/16 (75%, 51-90%) | 15/16 (94%, 72-99%) |
| ...declined by the retrieval gate | 2/16 (12%, 3-36%) | 2/16 (12%, 3-36%) |
| ...declined by the model | 10/16 (62%, 39-82%) | 13/16 (81%, 57-93%) |
| In-domain near-misses declined by the model alone | 9/13 (69%, 42-87%) | 12/13 (92%, 67-99%) |
| Answerable questions wrongly refused | 1/25 (4%, 1-20%) | 1/25 (4%, 1-20%) |
| Short, covered questions wrongly refused (stress set A) | 0/12 (0%, 0-24%) | 0/12 (0%, 0-24%) |

### Answers: citations and cost

From one end-to-end run with real model calls at the current settings. We did not grade answer wording automatically; the answers are saved in `backend/eval/results_e2e_t033.json` for reading.

| Metric (held-out) | Value |
| --- | --- |
| Answerable questions answered with a citation | 24/25 (96%, 80-99%) |
| Answers citing a correct document | 24/25 (96%, 80-99%) |
| Multi-document answers citing every expected document | 6/7 (86%, 49-97%) |
| Follow-ups the query rewrite changed | 6/6 (100%, 61-100%) |
| Model tokens per question, prompt (median / p95) | 3036 / 3675 |
| Model tokens per question, completion (median / p95) | 212 / 639 |
| Same, stress set (prompt median / completion median) | 2836 / 592 |

With a per-document cap of 2 and top 8, the chunks sent to the model held every required document for 3/7 (43%, 16-75%) held-out multi-document questions, against 1/7 (14%, 3-51%) with the earlier cap 3 and top 5. End-to-end latency was not measured (see below). Retrieval alone (embed, search, fuse, rerank; no model call) took a median of 2.4 s and p95 3.5 s on a CPU-only x86_64 macOS machine, so a newer machine will be faster.
<!-- RESULTS:END -->

The reasons behind each setting, tied to these results, are in
[`DECISIONS.md`](DECISIONS.md). The questions, the documents and their
licenses, the protocol, and the scripts are in [`backend/eval/`](backend/eval/).

### What this evaluation does not show

<!-- GAPS:BEGIN -->
- **Small sets.** Held-out has 41 questions. One question moves a rate by 2 to 8 points, and the intervals above show how wide that is. The 82 questions are about policy and procedure text and were labelled by us.
- **No end-to-end latency.** The timings from the end-to-end run included our own pacing waits, so we do not report them. Latency with the model call is not measured.
- **One end-to-end run.** A second run at a stricter threshold (0.70) stopped on the model provider's daily quota and was not completed. We do not use or cite it.
- **A vocabulary gap.** "Is there a home office budget?" scores 0.349 against a gate of 0.33, a margin of 0.019, because the sample handbook says "stipend", not "budget". Natural phrasing that misses the document's vocabulary can be refused.
- **One wrongly refused answerable question, and the cause was retrieval.** A23: "What do NIST and CISA say about letting an attacker keep access so that we can watch what they do?" got "I do not know" from the model. Neither labelled passage was among the 20 candidates the reranker saw, so none of the 8 chunks sent to the model held it, and its refusal was right for what it was given. The question's wording ("letting an attacker keep access") shares few words with the passages. See `DECISIONS.md`.
- **Answer wording is not graded.** Citations are checked against labelled evidence; whether each sentence is right was not scored.
<!-- GAPS:END -->

## Quick start

### With Docker

You need Docker and a free [Groq](https://console.groq.com) API key.

```bash
export GROQ_API_KEY=your-key
docker compose up --build
```

Open http://localhost:7860. The first build downloads the model weights into
the image and takes several minutes. We tested this on Docker Desktop: the
image built, the container reported healthy within about ten seconds of
starting, the sample documents loaded through the API, and the frontend
loaded. We did not ask a question through the container, because that test
used a placeholder key. If the build times out on a slow connection, run it
again; the Dockerfile already allows pip a long timeout and several retries.

### Local development

Two processes. Start the backend first, then the frontend. The backend needs
Python 3.12, not 3.13: on Intel macOS there is no onnxruntime wheel for 3.13,
which fastembed needs.

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then set GROQ_API_KEY
uvicorn app.main:app --reload --port 8000
```

Check it with `curl http://localhost:8000/health`. The embedding and reranker
weights download once on first use.

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000. Run the tests and linter with
`pip install -r requirements-dev.txt`, then `pytest` and `ruff check .` from
`backend/`.

## Configuration

All configuration is environment based. Each half has its own `.env.example`
documenting every variable. Nothing sensitive is committed.

| Variable | Where | Purpose | Default |
| --- | --- | --- | --- |
| `GROQ_API_KEY` | backend | Groq API key, required to answer questions | none |
| `COMPASS_CORS_ORIGINS` | backend | Origins allowed to call the API | `http://localhost:3000` |
| `COMPASS_LLM_MODEL` | backend | Groq model | `openai/gpt-oss-120b` |
| `COMPASS_EMBEDDING_MODEL` | backend | fastembed model | `BAAI/bge-small-en-v1.5` |
| `COMPASS_TOP_K` | backend | Fused chunks sent to the model per question | `8` |
| `COMPASS_HYBRID_CANDIDATES` | backend | Cosine candidate pool that BM25 reranks | `50` |
| `COMPASS_RRF_K` | backend | Reciprocal Rank Fusion constant | `60` |
| `COMPASS_RERANKER_MODEL` | backend | fastembed cross-encoder for reranking | `jinaai/jina-reranker-v1-tiny-en` |
| `COMPASS_RERANK_CANDIDATES` | backend | Fused candidates the reranker scores | `20` |
| `COMPASS_RERANK_THRESHOLD` | backend | Reranker relevance floor for grounding (0 to 1) | `0.33` |
| `COMPASS_PER_DOCUMENT_CAP` | backend | Max chunks from one document in the context | `2` |
| `COMPASS_HISTORY_MAX_EXCHANGES` | backend | Recent exchanges kept per session for the rewrite | `6` |
| `COMPASS_SCORE_THRESHOLD` | backend | Cosine similarity floor, cheap pre-gate | `0.45` |
| `COMPASS_CHUNK_SIZE` | backend | Chunk size in characters | `2000` |
| `COMPASS_CHUNK_OVERLAP` | backend | Chunk overlap in characters | `300` |
| `COMPASS_VECTOR_DIR` | backend | Chroma persistence directory | `./.chroma` |
| `COMPASS_MAX_UPLOAD_MB` | backend | Largest file accepted per upload | `5` |
| `COMPASS_MAX_DOCUMENTS_PER_SESSION` | backend | Documents one session may hold | `5` |
| `COMPASS_UPLOAD_RATE_MAX` | backend | Uploads allowed per session per minute | `20` |
| `COMPASS_MAX_QUESTION_CHARS` | backend | Longest question accepted | `2000` |
| `COMPASS_ASK_RATE_MAX` | backend | Questions allowed per session per minute | `10` |
| `COMPASS_GLOBAL_ASK_RATE_MAX` | backend | Model calls across all sessions per minute (Groq ceiling) | `45` |
| `NEXT_PUBLIC_API_BASE_URL` | frontend | Base URL of the Compass API | `http://localhost:8000` |

## API

| Method | Path | Purpose | Status codes |
| --- | --- | --- | --- |
| `GET` | `/health` | Liveness probe | 200 |
| `POST` | `/documents` | Upload a document (multipart `file`) | 200; 400 empty file; 409 document limit; 413 too large; 415 unsupported type; 422 no text found; 429 too many uploads |
| `POST` | `/documents/sample` | Load the bundled sample documents | 200; 409 document limit; 429 too many uploads |
| `GET` | `/documents` | List this session's documents and chunk counts | 200 |
| `DELETE` | `/documents` | Clear this session's documents and chat history | 200 |
| `POST` | `/ask` | Ask a question, get an answer with citations | 200; 400 empty question; 413 question too long; 429 too many questions, or the global model-call ceiling, or the model provider rate limiting us (all send `Retry-After`); 503 no API key, or the model provider is unreachable |

Every error carries a plain `detail` message, and the interface shows it as
written. The `/ask` response is `answer`, `grounded`, `citations` and
`interpreted_question`.

## Limitations

- **Session eviction.** Each visitor gets a private collection keyed by a
  cookie, and the number of live sessions is capped. Flooding the service with
  new cookies evicts the least recently active sessions, and their documents
  with them.
- **PDFs are text only.** No tables, images or OCR.
- **No streaming.** The whole answer arrives at once.
- **Tables are shown as plain text.** If the model answers with a Markdown
  table, the page does not render it and shows the pipe characters.
- **The ceiling counts model calls.** The global limit
  (`COMPASS_GLOBAL_ASK_RATE_MAX`) counts calls to the model, so a follow-up
  costs two (rewrite and answer) and a question refused at a gate costs none.
- **One worker.** Sessions, limits and the ceiling live in memory in one
  process, so the service must not run with more than one worker.
- **A shared free tier.** Answers come from a hosted model on a free quota that
  can run out. The interface then shows the provider's rate-limit message.

## Deployment history

This is how the public demo was deployed. It is offline now.

Compass was deployed as a single Docker image on Hugging Face Spaces. A multi-stage
`Dockerfile` builds the Next.js frontend to a static export, then a Python
stage runs FastAPI, which serves both the API and that static build from one
origin. Because the frontend and API share an origin, the session cookie is
first-party (`SameSite=Lax`, `Secure`) and there is no cross-domain CORS.

Key points:

- The frontend is built with an empty `NEXT_PUBLIC_API_BASE_URL`, so the
  browser calls the API on its own origin (relative paths).
- Model weights (the BGE embedder and the Jina reranker) are baked into the
  image at build time and cached at `FASTEMBED_CACHE_PATH`, so the running
  container never downloads them. They are also warmed at startup, so the
  first visitor does not wait for a lazy load.
- The container listens on port 7860 (the Spaces default, declared as
  `app_port` in the Space settings block kept in
  [`docs/huggingface-space-frontmatter.md`](docs/huggingface-space-frontmatter.md))
  and runs a single uvicorn worker.
  Never scale past one worker or instance: the abuse limits, the global Groq
  ceiling, and the session registry are per-process in-memory.
- Visitors were sent to the direct Space URL (`https://<user>-<space>.hf.space`),
  not the embedded iframe preview, where a third-party context would drop the
  `SameSite=Lax` cookie.

### How the Space was set up

1. Create a new Space, SDK **Docker**, hardware CPU basic (free).
2. In the Space settings, add a **secret** `GROQ_API_KEY`, and variables
   `COMPASS_COOKIE_SECURE=true`, `COMPASS_COOKIE_SAMESITE=lax`, and
   `COMPASS_CORS_ORIGINS=https://<user>-<space>.hf.space`.
3. Put the Space settings block from
   [`docs/huggingface-space-frontmatter.md`](docs/huggingface-space-frontmatter.md)
   at the top of the `README.md` in the Hugging Face remote only, add the Space
   as a git remote, and push. Hugging Face builds the `Dockerfile` and starts
   the container.

## Author

Built by Humza Ali at Struoware. Licensed under the
Apache License 2.0, see [`LICENSE`](LICENSE).
