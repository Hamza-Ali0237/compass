# Compass API

The backend for Compass, a RAG document Q&A app. Upload documents, ask
questions, and get answers grounded in the source with citations. When the
documents do not support an answer, we say so.

## How it works

1. Upload a document. We parse it (PDF, TXT, Markdown), split it into
   overlapping chunks, embed each chunk locally with fastembed (BGE), and
   store the vectors and metadata in Chroma.
2. Ask a question. We embed it, retrieve the most similar chunks, and keep
   only those above a cosine similarity threshold.
3. We send those chunks to a Groq model with instructions to answer only
   from them and cite sources inline. The answer comes back with citations.

Honesty has two layers. If nothing clears the similarity threshold, we
answer "we don't know" without calling the model. If chunks clear the
threshold but do not actually contain the answer, the model is instructed
to say it does not know, and an answer that cites no source is reported as
not grounded.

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
| `COMPASS_TOP_K` | Chunks retrieved per question | `5` |
| `COMPASS_SCORE_THRESHOLD` | Cosine similarity floor | `0.45` |
| `COMPASS_CHUNK_SIZE` | Chunk size in characters | `2000` |
| `COMPASS_CHUNK_OVERLAP` | Overlap in characters | `300` |
| `COMPASS_VECTOR_DIR` | Chroma persistence directory | `./.chroma` |
