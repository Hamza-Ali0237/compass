# Walkthrough: how a question travels through Compass

This is a tour you can give out loud. It follows one question from the
browser to the answer, then one document from upload to storage. Every step
names the file and function, so you can open the code while you talk. Paths
are under `backend/app/` unless they start with `frontend/`.

## The 60-second version

"You upload documents and ask questions. We split each document into chunks
and store them with a numeric fingerprint of their meaning. When you ask,
we find the chunks that match the question two ways, by meaning and by exact
words, then a second model reads the best candidates against your question
and re-sorts them. If nothing matches well we say we don't know, without
calling the language model at all. Otherwise we hand the best chunks to the
language model with strict instructions to answer only from them and to
cite each one by number. We then show only the sources it actually cited.
Each visitor gets a private set of documents."

## Part 1: a document goes in

1. **The browser sends a file.** `frontend/src/app/page.tsx` calls
   `uploadDocument` in `frontend/src/lib/api.ts`, which posts the file to
   `POST /documents`.
2. **The route checks it.** `upload_document` in `main.py` first calls
   `_enforce_upload_limits`: the per-session upload rate (`limits.check_upload`),
   the file type (`parsing.is_supported`: PDF, TXT, Markdown), and the
   per-session document cap. Then `_read_within_limit` reads at most the size
   cap plus one byte, so an oversized file is rejected without being loaded.
3. **Parse.** `pipeline.ingest` calls `parse` in `rag/parsing.py`. A PDF becomes
   one text block per page (via pypdf), so we can cite page numbers. Text and
   Markdown are one block with no page.
4. **Chunk.** `chunk_pages` in `rag/chunking.py` splits each page into pieces of
   about 2000 characters with 300 characters of overlap. It splits on the
   biggest natural break it can find: blank lines, then lines, then sentences,
   then words. For Markdown it first cuts at headings, so a chunk never
   crosses two sections and carries its heading as the `section`.
5. **Embed.** `embeddings.embed_documents` in `rag/embeddings.py` turns each
   chunk into a vector of numbers with a small local model
   (BAAI/bge-small-en-v1.5, run through ONNX, no GPU, no API call).
6. **Store.** `store.add_chunks` in `rag/store.py` writes the text, page, section,
   filename and vector into Chroma. If the same filename is uploaded again, the
   old copy is deleted first, so a shorter re-upload leaves nothing stale.

**Who can see it?** Only the uploader. `get_session` in `sessions.py` hands
every visitor a random 32-character cookie. `store._collection_name` makes
the Chroma collection name from that cookie. Every store function takes the
session id and opens only that collection, so there is no code path that
searches across visitors. A background sweep (`sessions.sweep_loop`) deletes a
session after 30 idle minutes.

## Part 2: a question comes out

Take the question: "How many days of sick leave can I use for a funeral?"

1. **The browser asks.** `runAsk` in `frontend/src/app/page.tsx` calls `ask`
   in `frontend/src/lib/api.ts`, which posts `{question}` to `POST /ask`.
2. **Basic checks.** `ask` in `main.py` rejects an empty question, one over
   2000 characters, and a session asking too fast (`limits.check_ask_session`,
   10 a minute). It then reads this session's recent chat history
   (`sessions.get_history`) and calls `pipeline.answer`.
3. **Rewrite a follow-up (only if there is history).**
   `conversation.rewrite_query` in `rag/conversation.py` asks the model to turn
   "what about contractors?" into a standalone question, using the last few
   exchanges. The first question of a session skips this, and if the rewrite
   fails we quietly use the original question. When the rewrite changes the
   question, the response carries it as `interpreted_question` so the page can
   show how we read it.
4. **Search by meaning.** `embeddings.embed_query` turns the question into a
   vector. `store.search` asks Chroma for the 50 closest chunks by cosine
   similarity.
5. **First honesty gate.** If even the closest chunk scores under 0.45 cosine
   similarity, nothing is remotely related. We return "we don't know" now,
   with no reranking and no model call. (Setting: `COMPASS_SCORE_THRESHOLD`.)
6. **Search by exact words, then combine.** `retrieval.fuse` in `rag/retrieval.py`
   scores the same 50 chunks with BM25, a classic keyword ranker, so exact
   terms like a form number or an acronym count. It then merges the two
   rankings with Reciprocal Rank Fusion: a chunk near the top of either list
   rises. The best 20 go on.
7. **Re-read the candidates.** `rerank.rerank` in `rag/rerank.py` runs a small
   cross-encoder (Jina tiny) that reads the question together with each
   candidate and scores how well that chunk answers it. Unlike the embedding,
   it sees both texts at once. The score is squashed into 0 to 1.
8. **Second honesty gate.** If the best reranked chunk scores under the
   threshold (`COMPASS_RERANK_THRESHOLD`, currently 0.33), we return "we don't
   know" with no model call. Be straight about it: at 0.33 this gate catches
   off-topic questions but lets most in-domain questions the documents do not
   cover through to the model. In our evaluation the model itself declines most
   of those, which is why a stricter gate was not adopted: it also refuses
   natural questions the documents do cover. `DECISIONS.md` tells that story
   with the numbers.
9. **Choose the final chunks.** `retrieval.select_diverse` takes the top 8
   (`COMPASS_TOP_K`) but lets at most 2 chunks come from any one document
   (`COMPASS_PER_DOCUMENT_CAP`), so a question that spans documents is not
   crowded out by one long file. If the cap leaves it short, it backfills.
10. **Build the prompt.** `prompt.build_messages` in `rag/prompt.py` numbers the
    chunks [1], [2], and so on, with filename, section and page, then adds
    strict rules: answer only from this context, combine documents when the
    answer spans them, cite each claim as [n], and say you do not know if the
    context does not cover it.
11. **Call the model.** `llm.generate` in `rag/llm.py` sends it to Groq
    (`openai/gpt-oss-120b`). This is the only place a Groq call is made, so it
    is also where the global ceiling is charged (`limits.check_global_ask`).
    A refused question never gets here, so it costs nothing against it.
12. **Catch a refusal that cites.** The model sometimes writes "I do not
    know ... [1]". `refusal.is_refusal` in `rag/refusal.py` reads the answer's
    first sentence against a fixed list of refusal openings. If it matches,
    `pipeline.answer` returns the answer as `grounded: false` with no
    citations and the `[n]` markers removed, because citing something does not
    make "I do not know" an answer. Only the first sentence is read, so a real
    answer that says "I do not know" later stays grounded.
13. **Keep only what was cited.** Otherwise `_cited_numbers` pulls the [n]
    markers out of the answer, and we build a `Citation` for each one that
    exists (filename, page, section, a snippet, the score). An answer that
    cites nothing is marked `grounded: false`, whatever it says.
14. **Reply and remember.** `main.ask` stores the exchange in this session's
    history (`sessions.append_exchange`, the last 6 kept) and returns the JSON.
15. **The browser renders it.** `frontend/src/components/AnswerPanel.tsx` turns
    each [n] into a clickable chip that scrolls to its source card, and labels
    the answer "Grounded answer" or "No grounded answer". For an answer that
    is not grounded it shows no chips at all.

## When things go wrong

- **Too many requests.** A per-session limit or the global ceiling returns
  HTTP 429 with a `Retry-After` header and a plain message.
- **Groq says slow down.** `main.ask` catches `groq.RateLimitError` and returns
  429 with Groq's own wait time. Any other Groq failure becomes a 503. The
  page shows the message as written.
- **No API key.** A 503 that says so.
- **A wrong or missing cookie.** `get_session` ignores anything that is not
  exactly 32 lowercase hex characters and issues a fresh session.

## Where it is honest about its limits

- The two gates are weak against in-domain questions the documents do not
  cover. The model's own instruction to say "I don't know" is the backstop, and
  we measure it separately. The gate can also refuse a natural question whose
  wording misses the document's vocabulary.
- Multi-document questions get every required document into the context only
  some of the time. The cap helps, but it is not a guarantee.
- PDFs are text only: no tables, images, or OCR.
- Answers arrive all at once, not streamed.
- State is in memory and per process (sessions, limits), so the service must
  run as one worker.

## Questions a client might ask

**Why not just use the language model on its own?** It would answer from its
training, not from your documents, and it could not tell you where a claim
came from. Here every claim points to a numbered source you can open.

**Why two kinds of search?** Meaning-based search finds "time off" when you
ask about "vacation". Keyword search finds "Form 1099" exactly. Together they
catch more than either alone, and our measurements show it
(`backend/eval/RESULTS.md`).

**Where does my data go?** Embedding and search run inside the container. Only
the question and the selected chunks go to Groq for the answer.

**Can one user see another's files?** No. Each visitor has a separate
collection keyed by a random cookie, and the tests prove it
(`backend/tests/test_isolation.py`).

**How do you know it works?** We wrote 82 labelled questions over five public
documents, split them into a tuning half and a held-out half, and report the
held-out numbers, including the weak ones. See `backend/eval/`.
