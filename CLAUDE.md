# CLAUDE.md — Compass (Struoware demo)

Standing rules for this repo. Read at the start of every session and follow without being re-told. These override defaults where they conflict.

## Git and attribution (important)

- This is a Struoware **demo project repo**. Do NOT add Claude as a co-author or contributor on any commit. No `Co-Authored-By: Claude` trailer, no "Generated with Claude Code" line, no attribution in commits, code, comments, or files. Commits are authored solely by the user.
- Keep commits scoped, one logical change at a time.

## Voice and copy

- First person plural ("we") in any user-facing copy.
- No em dashes anywhere. Use commas, colons, parentheses, or split sentences.
- Plain, direct, confident tone. No corporate filler, no buzzwords. Reads like a competent engineer.
- Write real copy, never lorem ipsum.

## Build discipline

- Work one step at a time. After each step, stop and show the result for review before continuing.
- State the plan and reasoning before writing significant code.
- Ask before adding any dependency not already agreed.
- No hardcoded secrets. Everything sensitive is an environment variable, documented in the README.
- No browser storage (localStorage/sessionStorage).

## What this is

Compass: a RAG document-Q&A demo. Upload documents, ask questions, get answers grounded in those documents with citations to the source. Says "I don't know" when the documents do not support an answer. It is a focused, impressive demo, not a full product: no auth, no multi-user, one clean flow. The defensible features (grounded answers, citations, honest "I don't know") are the point, not feature count.

## Stack

- Frontend: Next.js + TypeScript + Tailwind v4, react-markdown. Styled in the Struoware brand, with the design tokens and self-hosted fonts (Clash Display, Switzer, JetBrains Mono) lifted from the main struoware-site.
- Backend: Python 3.12 + FastAPI. Python 3.12 is required, not 3.13: Intel macOS has no onnxruntime wheel for 3.13, which fastembed needs.
- LLM: Groq, default `openai/gpt-oss-120b` (free tier). We avoid `llama-3.3-70b-versatile`, which Groq is deprecating on the free tier.
- Embeddings: fastembed running `BAAI/bge-small-en-v1.5` locally (ONNX, no PyTorch).
- Vector store: Chroma, persisted locally, cosine space.
- Lexical retrieval: rank_bm25 (BM25Okapi) over the cosine candidate pool, fused with the dense ranking.
- Reranker: fastembed TextCrossEncoder running `jinaai/jina-reranker-v1-tiny-en` locally (ONNX, no PyTorch), over the fused candidates.

## Progress

The demo works end to end. Keep this section current as the state changes.

Done:

- Scaffold: Next.js frontend and FastAPI backend, both running.
- RAG pipeline: parse (PDF, TXT, Markdown), chunk, embed, store, retrieve, generate. Inline citations to the source, with the document section named where the source has headings.
- Hybrid retrieval: a cosine candidate pool reranked by BM25 (rank_bm25) and fused with Reciprocal Rank Fusion, so exact terms (acronyms, form numbers, section labels) surface alongside semantic matches.
- Cross-encoder reranking: the fused pool is reranked by `jinaai/jina-reranker-v1-tiny-en` (fastembed TextCrossEncoder, ONNX), which reads each candidate against the question and reorders them before the top_k goes to the model.
- Multi-document reasoning: a per-document cap (default 3) picks the final top_k from the reranked pool so one file cannot crowd out the context, backfilling if the cap leaves it short (single-document questions unaffected), and the synthesis prompt makes the model combine and compare across sources and cite each document an answer draws on.
- Two-layer honesty: a cheap cosine pre-gate (default 0.45) short-circuits obviously unrelated questions before reranking, and the reranker's own sigmoid-normalised relevance score (default floor 0.33) is the primary gate, both answering "we don't know" without calling the model. The grounded prompt makes the model say it does not know when the context does not cover the question, and an answer that cites no source is reported as not grounded.
- Branded UI: drop zone, question box, polished answer panel with accent citation chips that link to source cards (filename, page, match score, snippet).
- Clear-documents control (`DELETE /documents`) to reset between demos.
- Per-session isolation: each visitor is keyed by an opaque HttpOnly cookie token (no login) that names their own Chroma collection, so no visitor sees another's documents or answers. A background sweep clears sessions idle past a TTL (default 30 min), with a cap on concurrent sessions and startup reconcile so a restart adopts on-disk collections rather than wiping them.
- Conversation memory: a session-scoped chat history (bounded to the most recent exchanges, default 6) rides the same session registry and is cleared on reset or expiry. A history-aware rewrite folds a follow-up and the recent thread into a standalone query before retrieval, so "what about contractors?" is answered as the question it means. When the rewrite changes the question, the response carries the standalone query and the UI shows it. The frontend is a chat thread.

- Abuse protection for the public demo: in-memory sliding-window limits (app/limits.py) enforced in the route layer. Per-session upload rate (default 20/min) and ask rate (default 10/min); per-file size cap (default 5 MB, the file is never read past the cap); type check (PDF, TXT, Markdown) before the read; per-session document cap (default 5); question length cap (default 2000 chars); and a process-wide ask ceiling (default 45/min) that bounds total Groq usage and cannot be bypassed by rotating cookies. Rate rejections return 429 with Retry-After. Per-session limiter state is dropped with the session. All limits are COMPASS_ env vars, documented in the READMEs and .env.example.
- Single-container deployment for Hugging Face Spaces (Docker SDK). Multi-stage Dockerfile: stage one builds the Next.js static export (next.config.ts output: "export", built with an empty NEXT_PUBLIC_API_BASE_URL so the client calls the API on its own origin); stage two runs FastAPI, which mounts that export at "/" after all API routes and serves it same-origin, so the session cookie is first-party (SameSite=Lax, Secure) with no cross-domain CORS. Model weights are baked into the image (FASTEMBED_CACHE_PATH) and warmed in the lifespan, so the first visitor hits no download or lazy-load stall. Container listens on 7860 and runs a single uvicorn worker (required by the per-process limits/sessions). Space secret GROQ_API_KEY plus cookie/CORS variables; link the direct .hf.space URL, not the iframe preview. Built but not yet pushed to a Space.

Open:

- No automated test suite.
- Answers are not streamed.
- PDF parsing is text only (no tables, images, or OCR).

## Run

- Backend: Python 3.12 venv, `pip install -r requirements.txt`, set `GROQ_API_KEY` in `backend/.env`, then `uvicorn app.main:app --reload --port 8000`.
- Frontend: `npm install`, then `npm run dev`, open `http://localhost:3000`.
- Full setup, env vars, and API are documented in `README.md` and `backend/README.md`.
