# Architecture

Compass is one container with two halves: a static Next.js page and a FastAPI
service that also serves that page. This page shows how the parts connect and
how a question moves through them. `WALKTHROUGH.md` walks the same path in
words, with file and function names.

## Components

```mermaid
flowchart LR
    subgraph Browser
        UI["Next.js page<br/>chat, upload, citations"]
    end

    subgraph Container["One container (FastAPI, one worker)"]
        API["FastAPI routes<br/>app/main.py"]
        SESS["Sessions and limits<br/>sessions.py, limits.py"]
        PIPE["Pipeline<br/>rag/pipeline.py"]
        EMB["fastembed<br/>BGE small, local ONNX"]
        STORE[("Chroma<br/>one collection per session")]
        BM["BM25<br/>rank_bm25"]
        RR["fastembed cross-encoder<br/>Jina tiny reranker"]
        STATIC["Static frontend export"]
    end

    GROQ["Groq API<br/>openai/gpt-oss-120b"]

    UI -->|"fetch, session cookie"| API
    API --> SESS
    API --> PIPE
    PIPE --> EMB
    PIPE --> STORE
    PIPE --> BM
    PIPE --> RR
    PIPE -->|"rewrite and answer calls"| GROQ
    API -.->|"serves"| STATIC
    STATIC -.-> UI
```

Only the Groq calls leave the container. Embedding, search, BM25 and
reranking all run locally on CPU.

## Ingest: a document going in

```mermaid
flowchart LR
    A["Upload<br/>PDF, TXT or Markdown"] --> B["Checks<br/>type, size, rate, count"]
    B --> C["Parse<br/>text per page"]
    C --> D["Chunk<br/>2000 chars, 300 overlap,<br/>split at headings"]
    D --> E["Embed<br/>BGE small"]
    E --> F[("Chroma<br/>this session only")]
```

## Ask: a question coming out

```mermaid
sequenceDiagram
    participant U as Browser
    participant M as main.ask
    participant P as pipeline.answer
    participant L as Groq
    participant S as Chroma, BM25, reranker

    U->>M: POST /ask question
    M->>M: per-session rate check
    M->>P: question and recent history
    opt there is chat history
        P->>L: rewrite follow-up as a standalone question
    end
    P->>S: embed, search top 50 by cosine
    P->>P: cosine pre-gate, refuse if too low
    P->>S: fuse with BM25 (RRF), rerank top 20
    P->>P: rerank gate, refuse if too low
    P->>P: pick final chunks, per-document cap
    P->>L: answer from numbered context, cite as [n]
    L-->>P: answer text
    P->>P: keep only the sources the answer cites
    P-->>M: answer, grounded flag, citations
    M-->>U: JSON response
```

A refusal at either gate returns "we don't know" without a Groq call. The
global model-call ceiling is charged inside `llm.generate`, so a refusal
costs nothing against it. Groq errors become a 429 or 503 with a plain
message the page shows as written.
