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
   capping how many come from any single document, to make room for a
   second document in the context. That helps, but it is not reliable: on
   held-out multi-document questions the context held every required
   document 3 times in 7.
3. We send those chunks to a Groq model with instructions to answer only
   from them, combine and compare across documents when the answer spans
   more than one, and cite each source inline. The answer comes back with
   citations.

Honesty has two layers, and the first is weaker than it sounds. A cheap
cosine pre-gate stops obviously unrelated questions, then the reranker's
relevance score is the primary gate: if even the best reranked chunk falls
below the floor, we answer "we don't know" without calling the model. At the
current floor (0.33) that gate catches off-topic questions and little else.
In-domain questions the documents do not cover reach the model, which is told
to say it does not know when the context does not cover the question. An answer
that opens with an explicit refusal is returned as not grounded, with no
citations, even if it cites a source (`app/rag/refusal.py`), and an answer that
cites nothing is reported as not grounded. The measured counts, original and
corrected, are in `eval/RESULTS_E2E_t033_rescored.md`, and the reasoning is in
`DECISIONS.md` at the repository root.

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

| Method | Path | Purpose | Status codes |
| --- | --- | --- | --- |
| `GET` | `/health` | Liveness probe | 200 |
| `POST` | `/documents` | Upload a document (multipart `file`) | 200; 400, 409, 413, 415, 422, 429 |
| `POST` | `/documents/sample` | Load the bundled sample documents | 200; 409, 429 |
| `GET` | `/documents` | List this session's documents and chunk counts | 200 |
| `DELETE` | `/documents` | Clear this session's documents and chat history | 200 |
| `POST` | `/ask` | Ask a question, get an answer with citations | 200; 400, 413, 429, 503 |

`/ask` returns 429 (with `Retry-After`) for a per-session rate limit, the global
model-call ceiling, or the model provider rate limiting us, and 503 when there is
no API key or the provider is unreachable. Each error has a plain `detail`.

A session is a cookie, so keep a cookie jar when you call the API from a
script. Without one, every call starts an empty session and `/ask` has nothing
to search:

```bash
curl -c jar.txt -b jar.txt -F "file=@handbook.pdf" http://localhost:8000/documents
curl -c jar.txt -b jar.txt -X POST http://localhost:8000/ask \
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
| `COMPASS_TOP_K` | Fused chunks sent to the model per question | `8` |
| `COMPASS_HYBRID_CANDIDATES` | Cosine candidate pool that BM25 reranks | `50` |
| `COMPASS_RRF_K` | Reciprocal Rank Fusion constant | `60` |
| `COMPASS_RERANKER_MODEL` | fastembed cross-encoder for reranking | `jinaai/jina-reranker-v1-tiny-en` |
| `COMPASS_RERANK_CANDIDATES` | Fused candidates the reranker scores | `20` |
| `COMPASS_RERANK_THRESHOLD` | Reranker relevance floor (0 to 1) | `0.33` |
| `COMPASS_PER_DOCUMENT_CAP` | Max chunks from one document in the context | `2` |
| `COMPASS_HISTORY_MAX_EXCHANGES` | Recent exchanges kept per session for the rewrite | `6` |
| `COMPASS_SCORE_THRESHOLD` | Cosine similarity floor, cheap pre-gate | `0.45` |
| `COMPASS_CHUNK_SIZE` | Chunk size in characters | `2000` |
| `COMPASS_CHUNK_OVERLAP` | Overlap in characters | `300` |
| `COMPASS_VECTOR_DIR` | Chroma persistence directory | `./.chroma` |
| `COMPASS_FRONTEND_DIST` | Built frontend served from the API origin (single-container deploy); ignored when absent | `./frontend_dist` |
| `COMPASS_SESSION_TTL_SECONDS` | Idle time before a session's documents are cleared | `1800` |
| `COMPASS_SESSION_SWEEP_SECONDS` | How often the inactivity sweep runs | `300` |
| `COMPASS_MAX_SESSIONS` | Cap on concurrent sessions (oldest idle is evicted past this) | `500` |
| `COMPASS_MAX_UPLOAD_MB` | Largest file accepted per upload | `5` |
| `COMPASS_MAX_DOCUMENTS_PER_SESSION` | Documents one session may hold | `5` |
| `COMPASS_UPLOAD_RATE_MAX` | Uploads allowed per session per window | `20` |
| `COMPASS_UPLOAD_RATE_WINDOW_SECONDS` | Upload rate window | `60` |
| `COMPASS_MAX_QUESTION_CHARS` | Longest question accepted | `2000` |
| `COMPASS_ASK_RATE_MAX` | Questions allowed per session per window | `10` |
| `COMPASS_ASK_RATE_WINDOW_SECONDS` | Per-session ask rate window | `60` |
| `COMPASS_GLOBAL_ASK_RATE_MAX` | Model calls allowed across all sessions per window (Groq ceiling) | `45` |
| `COMPASS_GLOBAL_ASK_WINDOW_SECONDS` | Global ask window | `60` |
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

### Abuse protection

Compass runs as a public demo with no login, so a few guards keep any one
visitor, or the endpoint as a whole, from running up unbounded work or Groq
cost. They are enforced in `app/limits.py` with in-memory sliding windows
(the demo is a single process) and return `429` with a `Retry-After` header
when a rate is exceeded.

- Uploads are capped by size (`413` over the limit, and the file is never
  read past the cap), by type (`415` for anything but PDF, TXT, and
  Markdown, checked before the read), by how many documents a session may
  hold (`409` at the cap), and by an upload rate per session.
- Questions are capped in length (`413`) and by an ask rate per session.
- A process-wide ceiling (`COMPASS_GLOBAL_ASK_RATE_MAX`) caps total Groq
  calls across every session, so cookie rotation cannot get past it. It
  counts model calls, charged at the single place they are made: a first
  question costs one, a follow-up costs two (query rewrite plus answer), and
  a question refused at an honesty gate costs none. Once tripped, `/ask`
  returns `429` with a `Retry-After` header.
- When Groq itself is unavailable, `/ask` returns `429` (Groq is rate
  limiting us, with Groq's own Retry-After) or `503` (Groq is unreachable or
  rejected the call), each with a plain `detail` message the UI shows.

Per-session limiter state is dropped when a session is cleared or swept, so
it never outlives the session it belongs to.
