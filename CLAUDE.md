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

- Frontend: Next.js + TypeScript + Tailwind.
- Backend: Python + FastAPI.
- RAG: a vector store plus an LLM, with retrieval-grounded answers and citations.
