# Compass frontend

The browser side of Compass: a chat thread where you drop in documents, ask
questions, and read answers with clickable citations. It is Next.js, React 19,
TypeScript, and Tailwind v4, with `react-markdown` rendering the answers.

It has no server of its own. `next.config.ts` sets `output: "export"`, so
`npm run build` writes a static site to `out/`. In the Docker image the
FastAPI backend serves that folder from the same origin as the API.

## Run it

Start the backend first (see the root `README.md`), then:

```bash
npm install
cp .env.example .env.local
npm run dev
```

Open http://localhost:3000. The page needs the backend at the address in
`.env.local`.

| Variable | Purpose | Default |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | Where the API lives. Empty means "the same origin", which is how the Docker image is built. | `http://localhost:8000` |

`NEXT_PUBLIC_` values are baked into the page at build time and visible to
anyone, so nothing secret goes here.

## Other commands

```bash
npm run lint    # eslint
npm run build   # static export into out/
```

## Where things are

```
src/app/page.tsx            the whole page: upload, sample set, chat, reset
src/app/fonts.ts            self-hosted Clash Display, Switzer, JetBrains Mono
src/components/DropZone     drag and drop upload
src/components/DocumentList the uploaded files and their chunk counts
src/components/QuestionBox  the input
src/components/ChatThread   the conversation, one turn per question
src/components/AnswerPanel  one answer: markdown, citation chips, source cards
src/lib/api.ts              every call to the backend, and the response types
```

`src/lib/api.ts` is the only file that knows the backend's address. Every
request sends credentials so the session cookie the backend sets comes back
with it. That cookie is what keeps one visitor's documents apart from
another's. We keep no data in `localStorage` or `sessionStorage`.

When a request fails, the backend's `detail` message is shown in the thread
as written, so a rate limit or a Groq outage reads as a sentence rather than a
status code.
