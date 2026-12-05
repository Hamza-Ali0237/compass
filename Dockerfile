# syntax=docker/dockerfile:1

# Single-container Compass: the FastAPI backend serves the API and the built
# Next.js frontend from one origin. One image, one URL, same-origin, so the
# session cookie is first-party and there is no cross-domain CORS.

# --- Stage 1: build the Next.js static export ---------------------------
FROM node:20.20.2-slim AS frontend

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
# npm install, not npm ci: the lock file is generated on macOS and omits the
# Linux-only optional dependencies (@emnapi, swc, sharp) this build needs, so
# we let npm resolve platform packages for the build environment.
RUN npm install

COPY frontend/ ./
# NEXT_PUBLIC_* is inlined at build time. An empty base URL makes the client
# call the API on its own origin (relative paths like /ask), which is what
# makes the same-origin session cookie work.
ENV NEXT_PUBLIC_API_BASE_URL=""
RUN npm run build

# --- Stage 2: Python runtime that serves API + frontend -----------------
FROM python:3.12.16-slim AS runtime

# onnxruntime (via fastembed) needs libgomp at runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Hugging Face Spaces runs the container as uid 1000. Create that user and a
# home it owns, and keep every path the app reads or writes under it.
RUN useradd --create-home --uid 1000 user
ENV HOME=/home/user
WORKDIR /home/user/app

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    # Large wheels (grpcio via chromadb) can time out on a slow connection.
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=8 \
    # fastembed reads this; we bake the weights here so the running
    # container never downloads them (see the warm step below).
    FASTEMBED_CACHE_PATH=/home/user/.cache/fastembed \
    COMPASS_FRONTEND_DIST=/home/user/app/frontend_dist \
    COMPASS_VECTOR_DIR=/home/user/app/.chroma

COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/app ./app

# Bake the embedder and reranker weights into an image layer, so the first
# request loads them from disk, not over the network. Model names match the
# defaults in app/config.py.
RUN python -c "from fastembed import TextEmbedding; from fastembed.rerank.cross_encoder import TextCrossEncoder; TextEmbedding('BAAI/bge-small-en-v1.5'); TextCrossEncoder('jinaai/jina-reranker-v1-tiny-en')"

# The built frontend from stage 1.
COPY --from=frontend /frontend/out ./frontend_dist

# Everything under the home must be owned by the runtime user.
RUN chown -R 1000:1000 /home/user

USER 1000

EXPOSE 7860

# Liveness probe against /health, using the interpreter we already have (the
# slim image has no curl). The long start period covers loading the models.
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/health', timeout=4)"

# Single worker, always. The abuse limits, the global Groq ceiling, and the
# session registry are per-process in-memory, so the service must never run
# more than one worker or instance.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
