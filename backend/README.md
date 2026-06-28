# Compass API

The backend for Compass, a RAG document Q&A app. This is the scaffold: it
runs, configures CORS, and serves a health check. Retrieval and grounded
answers come next.

## Requirements

- Python 3.11 or newer

## Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

## Run

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

The API is then at `http://localhost:8000`. Interactive docs are at
`http://localhost:8000/docs`.

Check it is up:

```bash
curl http://localhost:8000/health
```

## Configuration

All configuration is environment based. Copy `.env.example` to `.env` and
fill it in. Nothing sensitive is committed.

| Variable | Purpose | Default |
| --- | --- | --- |
| `COMPASS_CORS_ORIGINS` | Comma separated origins allowed to call the API | `http://localhost:3000` |
