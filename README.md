---
title: Compass
emoji: 🌍
colorFrom: gray
colorTo: green
sdk: docker
app_port: 7860
pinned: false
license: apache-2.0
short_description: Ask your documents in plain language and get answers.
---

# Compass

A RAG document Q&A app. Upload documents, ask questions, and get answers
grounded in the source with citations. When the documents do not support an
answer, we say so.

Live as a Hugging Face Space (Docker SDK): a single container where the
FastAPI backend serves both the API and the built Next.js frontend from one
origin. See [Deployment](#deployment).

Compass is a focused demo, not a full product: no auth, no multi-user, one
clean flow. The aims are grounded answers, citations back to the source, and an
honest "we don't know." We measured how well each holds up in
`backend/eval/RESULTS.md`, including where it falls short.

## Status

Working end to end. You can upload a document, ask a question, and get a
grounded answer with clickable citations, all in the Struoware-branded UI.

Done:

- Ingest: parse (PDF, TXT, Markdown), chunk, embed, and store
- Hybrid retrieval: dense vectors and BM25, fused with Reciprocal Rank
  Fusion, so meaning and exact terms both count
- Cross-encoder reranking: a tiny Jina reranker reads each fused candidate
  against the question and reorders them, sharpening what reaches the model
- Multi-document context: a per-document cap (2 chunks) and a top 8 keep
  one file from crowding out the context, and the prompt asks the model to
  combine sources and cite each one. This is a known weak spot: on held-out
  questions the context held every required document for 3 of 7
  multi-document questions (43%, 95% interval 16-75%). See
  `backend/eval/RESULTS.md`
- Conversation memory: a chat thread with session-scoped history, so a
  follow-up like "what about contractors?" is rewritten into a standalone
  query before retrieval and answered in context
- Grounded Q&A over Groq with inline citations to the source
- Two gates before the model is called (a cosine pre-gate, then a reranker
  relevance threshold), plus a grounded prompt that tells the model to say it
  does not know. At the current threshold (0.33) the gates are weak: on
  held-out questions they refused 2 of 16 unsupported ones (both off-topic)
  and none of 25 answerable ones. Everything else, including every in-domain
  near-miss, reaches the model, and we have not yet measured how often it
  declines (`backend/eval/run_e2e.py` does, and has not been run). A higher
  threshold refuses more but risks refusing covered questions, so we are
  testing it before changing the default
- Branded UI: drop zone, question box, polished answer panel with citation
  chips that link to their source snippet
- Clear-documents control to reset between demos
- Abuse protection for the public demo: per-session upload and ask rate
  limits, file size, type, and per-session document caps, a question length
  cap, and a global ask ceiling that bounds total Groq usage

Open:

- No automated test suite yet
- Single shared document store (no per-user or per-session isolation)
- Answers are not streamed (the full answer arrives at once)
- PDF parsing is text only (no tables, images, or OCR)

## Layout

```
compass/
  frontend/   Next.js + TypeScript + Tailwind, Struoware brand
  backend/    Python + FastAPI, the RAG pipeline
```

## Stack

- Frontend: Next.js, TypeScript, Tailwind v4, react-markdown. Self-hosted
  Clash Display, Switzer, and JetBrains Mono, wired through the shared
  Struoware design tokens.
- Backend: Python 3.12, FastAPI.
- LLM: Groq, default `openai/gpt-oss-120b` (free tier).
- Embeddings: fastembed running `BAAI/bge-small-en-v1.5` locally (ONNX, no
  PyTorch).
- Vector store: Chroma, persisted to a local directory, cosine space.

Python 3.12 is required, not 3.13. On Intel macOS there is no onnxruntime
wheel for 3.13, which fastembed needs. See `backend/README.md`.

## Running it

Two processes. Start the backend first, then the frontend.

### Backend

Needs Python 3.12 and a free Groq API key from https://console.groq.com.

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then set GROQ_API_KEY
uvicorn app.main:app --reload --port 8000
```

Confirm: `curl http://localhost:8000/health` returns `{"status":"ok",...}`.
The embedding model weights (about 130 MB) download once on first use.

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000`, drop in a document, and ask a question. The
frontend needs the backend running to upload and answer.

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
| `COMPASS_GLOBAL_ASK_RATE_MAX` | backend | Questions across all sessions per minute (Groq ceiling) | `45` |
| `NEXT_PUBLIC_API_BASE_URL` | frontend | Base URL of the Compass API | `http://localhost:8000` |

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness probe |
| `POST` | `/documents` | Upload a document (multipart `file`) |
| `GET` | `/documents` | List ingested documents and chunk counts |
| `DELETE` | `/documents` | Clear all documents (reset) |
| `POST` | `/ask` | Ask a question, get a grounded answer with citations |

## Deployment

Compass ships as a single Docker image on Hugging Face Spaces. A multi-stage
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
  `app_port` in this README's metadata) and runs a single uvicorn worker.
  Never scale past one worker or instance: the abuse limits, the global Groq
  ceiling, and the session registry are per-process in-memory.
- Link visitors to the direct Space URL (`https://<user>-<space>.hf.space`),
  not the embedded iframe preview, where a third-party context would drop the
  `SameSite=Lax` cookie.

### Space setup

1. Create a new Space, SDK **Docker**, hardware CPU basic (free).
2. In the Space settings, add a **secret** `GROQ_API_KEY`, and variables
   `COMPASS_COOKIE_SECURE=true`, `COMPASS_COOKIE_SAMESITE=lax`, and
   `COMPASS_CORS_ORIGINS=https://<user>-<space>.hf.space`.
3. Add the Space as a git remote and push this repository. Hugging Face
   builds the `Dockerfile` and starts the container.
