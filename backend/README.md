# Compass API

The backend for Compass, a RAG document Q&A app. Upload documents, ask
questions, and get answers grounded in the source with citations. When the
documents do not support an answer, we say so.

## How it works

1. Upload a document. We parse it (PDF, TXT, Markdown), split it into
   overlapping chunks, embed each chunk locally with fastembed (BGE), and
   store the vectors and metadata in Chroma.
2. Ask a question. If the session has a chat history, we first rewrite the
   question into a standalone query, folding in the recent conversation so a
   follow-up is retrieved on what it actually means. We embed that query and
   pull a cosine candidate pool. If nothing
   clears the cosine pre-gate we answer "we don't know" without calling the
   model. Otherwise we fuse the cosine ranking with a BM25 ranking of the
   same pool (Reciprocal Rank Fusion) so exact-term matches surface too,
   then rerank the fused pool with a cross-encoder that reads each candidate
   against the question. From the reranked pool we pick the top chunks while
   capping how many come from any single document, so an answer that spans
   documents is not crowded out by one.
3. We send those chunks to a Groq model with instructions to answer only
   from them, combine and compare across documents when the answer spans
   more than one, and cite each source inline. The answer comes back with
   citations.

Honesty has two layers. A cheap cosine pre-gate stops obviously unrelated
questions before any reranking, and the reranker's own relevance score is
the primary gate: if even the best reranked chunk falls below the floor, we
answer "we don't know" without calling the model. If chunks clear the gate
but do not actually contain the answer, the model is instructed to say it
does not know, and an answer that cites no source is reported as not
grounded.

Conversation memory is session-scoped. We keep a short chat history per
session (bounded to the most recent exchanges), held in the same registry
that tracks session activity, so it is cleared on reset and on expiry. The
history feeds the standalone-query rewrite only; the rewrite runs solely
when there is history, so the first question in a session never pays for it.
When the rewrite changes the question, the response carries the standalone
query so the UI can show how a follow-up was read.

## Requirements

- Python 3.12. On Intel macOS, Python 3.13 has no onnxruntime wheel, which
  fastembed needs, so use 3.12.
- A free Groq API key from https://console.groq.com

## Setup

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# then edit .env and set GROQ_API_KEY
```

The embedding model weights (about 130 MB) download once on first use and
are cached.

## Run

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

API at `http://localhost:8000`, interactive docs at `/docs`.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness probe |
| `POST` | `/documents` | Upload a document (multipart `file`) |
| `GET` | `/documents` | List ingested documents and chunk counts |
| `POST` | `/ask` | Ask a question, get a grounded answer with citations |

Quick check:

```bash
curl -F "file=@handbook.pdf" http://localhost:8000/documents
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"What is the refund policy?"}'
```

## Configuration

All configuration is environment based. Copy `.env.example` to `.env` and
fill it in. Nothing sensitive is committed.

| Variable | Purpose | Default |
| --- | --- | --- |
| `GROQ_API_KEY` | Groq API key (required to answer) | none |
| `COMPASS_CORS_ORIGINS` | Origins allowed to call the API | `http://localhost:3000` |
| `COMPASS_LLM_MODEL` | Groq model | `openai/gpt-oss-120b` |
| `COMPASS_EMBEDDING_MODEL` | fastembed model | `BAAI/bge-small-en-v1.5` |
| `COMPASS_TOP_K` | Fused chunks sent to the model per question | `5` |
| `COMPASS_HYBRID_CANDIDATES` | Cosine candidate pool that BM25 reranks | `50` |
| `COMPASS_RRF_K` | Reciprocal Rank Fusion constant | `60` |
| `COMPASS_RERANKER_MODEL` | fastembed cross-encoder for reranking | `jinaai/jina-reranker-v1-tiny-en` |
| `COMPASS_RERANK_CANDIDATES` | Fused candidates the reranker scores | `20` |
| `COMPASS_RERANK_THRESHOLD` | Reranker relevance floor (0 to 1) | `0.33` |
| `COMPASS_PER_DOCUMENT_CAP` | Max chunks from one document in the context | `3` |
| `COMPASS_HISTORY_MAX_EXCHANGES` | Recent exchanges kept per session for the rewrite | `6` |
| `COMPASS_SCORE_THRESHOLD` | Cosine similarity floor, cheap pre-gate | `0.45` |
| `COMPASS_CHUNK_SIZE` | Chunk size in characters | `2000` |
| `COMPASS_CHUNK_OVERLAP` | Overlap in characters | `300` |
| `COMPASS_VECTOR_DIR` | Chroma persistence directory | `./.chroma` |
| `COMPASS_SESSION_TTL_SECONDS` | Idle time before a session's documents are cleared | `1800` |
| `COMPASS_SESSION_SWEEP_SECONDS` | How often the inactivity sweep runs | `300` |
| `COMPASS_MAX_SESSIONS` | Cap on concurrent sessions (oldest idle is evicted past this) | `500` |
| `COMPASS_COOKIE_NAME` | Session cookie name | `compass_session` |
| `COMPASS_COOKIE_SAMESITE` | Cookie SameSite policy (`none` for cross-domain prod) | `lax` |
| `COMPASS_COOKIE_SECURE` | Send the cookie only over HTTPS (`true` in prod) | `false` |
| `COMPASS_COOKIE_MAX_AGE_SECONDS` | How long the browser keeps the session cookie | `86400` |

### Sessions

Each visitor is keyed by an opaque token in an HttpOnly cookie the backend
sets on first contact. There is no login. That token names the visitor's
own Chroma collection, so one visitor can never see another's documents or
answers. A background sweep clears any session idle past the TTL, and a
restart adopts the collections already on disk rather than wiping them.

For a public deployment where the frontend and API are on different
domains, set `COMPASS_COOKIE_SAMESITE=none` and `COMPASS_COOKIE_SECURE=true`
(both require HTTPS), and make sure `COMPASS_CORS_ORIGINS` lists the exact
frontend origin: credentialed requests cannot use a wildcard.
