# Compass

A RAG document Q&A app. Upload documents, ask questions, and get answers
grounded in the source with citations. When the documents do not support an
answer, we say so.

This repository is the scaffold. Both halves run and talk to each other. The
upload and question flow comes next.

## Layout

```
compass/
  frontend/   Next.js + TypeScript + Tailwind
  backend/    Python + FastAPI
```

## Stack

- Frontend: Next.js, TypeScript, Tailwind.
- Backend: Python, FastAPI.
- RAG: a vector store plus an LLM, with retrieval-grounded answers and
  citations. Added during feature work.

## Running it

Two processes. Start the backend first, then the frontend.

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Confirm: `curl http://localhost:8000/health` returns `{"status":"ok",...}`.

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000`. The status pill reads "API online" once the
frontend reaches the backend.

## Configuration

All configuration is environment based. Each half has its own `.env.example`
documenting every variable. Nothing sensitive is committed.

| Variable | Where | Purpose |
| --- | --- | --- |
| `COMPASS_CORS_ORIGINS` | backend | Origins allowed to call the API |
| `NEXT_PUBLIC_API_BASE_URL` | frontend | Base URL of the Compass API |
