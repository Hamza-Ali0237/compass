# Compass audit

Read from the code on branch `portfolio/polish` (cut from `master` at `8e8d781`). Nothing in the pipeline has been changed.

## 1. Session isolation

**The README is wrong, the code is right.** The README's Open list says "Single shared document store (no per-user or per-session isolation)". That was true before commit `cc45652` and was never updated. No code fix is needed.

What one visitor can see of another's data today:

- **Documents:** nothing. Every visitor gets an opaque cookie token (`uuid4().hex`, HttpOnly, validated against `^[0-9a-f]{32}$` in `app/sessions.py`). The token names a separate Chroma collection (`prefix + token`, `app/rag/store.py`). Every store call (`add_chunks`, `search`, `list_documents`, `drop_session`) takes the session id and opens only that collection. There is no query path that spans collections.
- **Answers and chat history:** nothing. History is an in-memory dict keyed by the same token and dropped with the session.
- **Rate limits:** per-session counters are keyed by token. Only the global ask ceiling is shared, by design.
- **Residual risks (not leaks between honest visitors):**
  - The token is a bearer secret. Anyone who obtains a cookie value acts as that session. 128 bits of randomness makes guessing infeasible. This is the normal trade-off for a no-login demo.
  - Chroma ids are `filename::chunk_index`. Within one session, uploading the same filename twice reuses ids. Behavior (skip, overwrite, or error) is unverified. I will pin it down with a test.
  - Eviction (`max_sessions`) drops the least recently active session, so a flood of new cookies can evict a real visitor's documents. This is a data-loss risk, not a read risk.

**Proposal:** do not implement the "tag chunks with a session id" fix. Collection-per-session is already stronger than a metadata filter, because a forgotten `where` clause cannot leak. Phase 2 should instead add the tests that prove isolation (two sessions, same filename, each sees only its own; clear in one does not touch the other), and fix the README.

## 2. Test surface

There is no test suite, no `tests/` directory, no ruff config, and no CI. `pytest` and `ruff` are not installed in the venv (only `httpx` is, which FastAPI's `TestClient` needs).

| Module | Behaviors worth testing | Needs |
| --- | --- | --- |
| `rag/chunking.py` | empty and whitespace pages; text shorter than size; one long unbroken string (hard split); overlap carried between chunks; no chunk exceeds `size`; heading becomes `section`; chunk never straddles two headings; text before first heading has `section=None`; page numbers preserved; overlap >= size does not loop forever | pure, no mocks |
| `rag/retrieval.py` | `fuse`: empty input; exact-term chunk that dense ranks low rises; ties keep dense order; returns `top_k`. `select_diverse`: per-document cap, backfill when cap leaves it short, output stays in rerank order | pure |
| `rag/pipeline.py` | cosine pre-gate returns `NO_ANSWER` without calling reranker or LLM; rerank gate does the same; uncited answer gives `grounded=False`; fullwidth brackets normalised; only cited sources become citations; out-of-range `[9]` ignored; `interpreted_question` only set when rewrite changed the text | fake embeddings, store, rerank, LLM |
| `rag/conversation.py` | no history skips the LLM; LLM exception falls back to the original question; quotes stripped | mock `generate` |
| `limits.py` | window allows N then blocks; Retry-After is at least 1; window expiry frees slots; `forget` clears; limit 0 blocks | injectable clock or small windows |
| `main.py` | 415 bad type (before read); 413 oversized (never reads past cap); 400 empty; 409 document cap; 429 with `Retry-After` for upload, ask, and global; 413 long question; 400 empty question; 503 when no key | `TestClient`, temp Chroma dir |
| `sessions.py` | malformed cookie replaced; history bounded; sweep drops idle sessions; cap evicts oldest; two sessions isolated | `TestClient` |
| `rag/parsing.py` | extension dispatch, unsupported type, PDF with no text | small fixtures |

Testing constraint: `limits.py` and `config.py` build their objects at import time from `settings`, so tests set `COMPASS_*` env vars before import (via `conftest.py`) or patch the module-level limiter objects. Embeddings and the reranker download ONNX weights, so tests must fake them, not call fastembed.

## 3. Failure modes

Traced through `main.ask` and `pipeline.answer`. Only `LLMNotConfigured` is caught.

| Situation | What happens | What the visitor sees |
| --- | --- | --- |
| Per-session ask limit (10/min) | 429 + `Retry-After` before any work | The API's message ("You are asking questions too quickly...") appears in the thread. Good. |
| Global ceiling (45/min) | 429 + `Retry-After` | "Compass is busy right now. Please try again in a moment." Good. |
| `GROQ_API_KEY` missing | `LLMNotConfigured` becomes 503 with a clear detail | That detail text. Acceptable. |
| **Groq rate-limited (429) or free-tier quota exhausted** | `groq.RateLimitError` is **not caught**. Uncaught exception, FastAPI returns 500 `Internal Server Error` (plain text, not JSON with `detail`). | `errorDetail()` in `frontend/src/lib/api.ts` finds no string `detail` and shows **"Request failed (500)"**. Nothing says the cause or when to retry. |
| **Groq down, timeout, 5xx, bad key** | Same: `APIConnectionError`, `APIStatusError`, `AuthenticationError` all become an unhandled 500 | "Request failed (500)" |
| Rewrite call fails | Swallowed in `rewrite_query`, falls back to the raw question | Works, but a follow-up is retrieved without context. Silent. |
| Answer call fails after the rewrite succeeded | 500, and `append_exchange` is skipped | Question is not added to history. Fine. |
| Gate short-circuits ("we don't know") | No Groq call, but a global ceiling slot and a per-session slot are still spent | No visible issue, but a refusal storm burns the ceiling for nothing. |
| Followup with history | Two Groq calls, one counted slot | The ceiling bounds requests, not Groq calls, so real Groq usage can reach about 2x the configured figure. |

**The gap that matters:** the Phase 4 UI fallback needs a backend change, because the frontend cannot tell "Groq is rate-limited" from any other 500. The smallest fix keeps the response shapes intact: catch `groq.RateLimitError` in `main.ask` and raise `HTTPException(429, detail=..., headers={"Retry-After": ...})`, and catch the other Groq errors as `503`. Errors already use `{"detail": str}`, which is the shape the client reads, so this does not alter the `/ask` success schema. Please confirm you accept this, since your rules say not to change `/ask`. The 200 response is untouched, only previously-500 paths gain a status and message.

## 4. Things that would embarrass you in front of a client

**Secrets: clean.** `backend/.env` exists locally but is gitignored and has never been committed (checked all 20 commits across all refs for `.env` paths and `gsk_` strings; none). `.env.example` has an empty `GROQ_API_KEY=`.

Problems found:

1. **Name mismatch.** Your rule is "Humza Ali" only. The git remote is `github.com/Hamza-Ali0237/compass`, and commit authorship (`humza_0237`, noreply `74483186+Hamza-Ali0237@...`) is public in the history and PR. "Hamza" vs "Humza" will look like a typo. I cannot fix history or the GitHub handle. Decide whether that is acceptable. I will use "Humza Ali" in all docs and never write the handle.
2. **Repo contains AI-tooling files.** `CLAUDE.md` and `frontend/AGENTS.md` / `frontend/CLAUDE.md` are tracked and public. `CLAUDE.md` says "Struoware demo project" and contains the no-attribution rule. A client browsing the repo will see them. They are also how I am following your standing rules, so I recommend leaving them, but you may want to move them out of the public repo.
3. **README is stale and inconsistent with the code:**
   - "Single shared document store (no per-user or per-session isolation)" (wrong, see section 1).
   - "No automated test suite yet" (true now, will be false after Phase 2).
   - Stack section omits BM25 and the reranker.
   - API table omits `POST /documents/sample`.
   - The Layout and Running sections are fine, but there is no outcome, no demo, no numbers, and the first screen is HF frontmatter followed by a generic paragraph.
4. **README frontmatter must survive the rewrite.** The `---` block with `sdk: docker` and `app_port: 7860` is required by Hugging Face. Phase 4 will edit below it only. It also carries the default 🌍 emoji and `colorFrom: gray`; harmless, but generic.
5. **Dead link risk.** The Space URL is not written anywhere in the README. The remote shows `huggingface.co/spaces/struoware/compass`, so the live link would be `https://struoware-compass.hf.space`. I have not verified it is up. I will check it before putting it in the README.
6. **Em dashes.** Your CLAUDE.md bans them. I did not find any in the Python and Markdown source I read, but I have not run a repo-wide scan. I will scan before opening the PR.
7. **Dockerfile and CI.** Not read in this pass. I will read the Dockerfile in Phase 2 so the CI workflow does not drift from it.
8. **No LICENSE file.** The frontmatter says `apache-2.0` but the repo has no `LICENSE` file. Add one.
9. **Eval harness caveat for your other project.** `/ask` needs a session cookie (the harness must keep a cookie jar and upload documents first), and defaults allow 10 asks per minute per session and 45 per minute globally. A batch run will hit 429. Set `COMPASS_ASK_RATE_MAX` and `COMPASS_GLOBAL_ASK_RATE_MAX` higher when running it locally. Also worth knowing: it will see `grounded` and `citations`, plus the `interpreted_question` field.

## Open questions for you

1. Isolation: agree to skip the fix and just add proving tests? (Recommended.)
2. Groq errors: OK to map `RateLimitError` to 429 and other Groq failures to 503 with a `detail` string? It leaves the 200 shape alone but changes error status codes on `/ask`.
3. Name: accept "Hamza" in the repo URL and commit author, or will you rename the handle first?
4. `CLAUDE.md` and `AGENTS.md`: leave in the public repo, or remove from tracking?
5. Evaluation LLM: Phase 3's retrieval metrics need no LLM, but the full `/ask` latency and false-refusal checks need a real `GROQ_API_KEY` run on your machine, so I will need you to supply one at that point.
