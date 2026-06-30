"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ChatThread, { type Turn } from "@/components/ChatThread";
import DocumentList from "@/components/DocumentList";
import DropZone from "@/components/DropZone";
import QuestionBox from "@/components/QuestionBox";
import { Eyebrow } from "@/components/ui/Eyebrow";
import {
  ask,
  clearDocuments,
  getDocuments,
  loadSample,
  uploadDocument,
  type DocumentSummary,
} from "@/lib/api";

// The prepared sample set, kept in step with the backend so we can tell
// when a visitor is working with it and show questions tuned to it.
const SAMPLE_FILENAMES = [
  "employee-handbook.md",
  "information-security-policy.md",
  "onboarding-sop.md",
];

const SAMPLE_QUESTIONS = [
  "How many vacation days do I get, and how much notice do I need for time off?",
  "What are the password and MFA rules for a new hire?",
  "How do I report a security incident?",
  "Can I work from another country, and for how long?",
];

export default function Home() {
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [uploading, setUploading] = useState(false);
  const [loadingSample, setLoadingSample] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [confirmingClear, setConfirmingClear] = useState(false);
  const [clearing, setClearing] = useState(false);

  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  // A monotonic id per turn, used to namespace each answer's citation
  // anchors so they never collide across the thread.
  const turnId = useRef(0);

  const refreshDocuments = useCallback(async () => {
    try {
      setDocuments(await getDocuments());
    } catch {
      // The document list is non-critical. If the API is down, uploading
      // or asking will surface a clear error.
    }
  }, []);

  useEffect(() => {
    // Load the document list once on mount. We fetch inside the effect and
    // set state from the async result, guarded so we never set state after
    // unmount, rather than calling a state-setting callback synchronously.
    let active = true;
    (async () => {
      try {
        const docs = await getDocuments();
        if (active) {
          setDocuments(docs);
        }
      } catch {
        // The document list is non-critical. If the API is down, uploading
        // or asking will surface a clear error.
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  async function handleUpload(file: File) {
    setUploadError(null);
    setUploading(true);
    try {
      await uploadDocument(file);
      await refreshDocuments();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleLoadSample() {
    setUploadError(null);
    setLoadingSample(true);
    try {
      await loadSample();
      await refreshDocuments();
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : "Could not load the sample.",
      );
    } finally {
      setLoadingSample(false);
    }
  }

  async function handleClear() {
    setClearing(true);
    setUploadError(null);
    try {
      await clearDocuments();
      await refreshDocuments();
      // Clearing the documents also ends the conversation: the answers
      // referenced documents that are now gone.
      setTurns([]);
      setQuestion("");
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Could not clear.");
    } finally {
      setClearing(false);
      setConfirmingClear(false);
    }
  }

  async function runAsk(raw: string) {
    const trimmed = raw.trim();
    if (!trimmed || asking) {
      return;
    }
    const id = `turn-${turnId.current++}`;
    setTurns((prev) => [
      ...prev,
      { id, question: trimmed, response: null, error: null },
    ]);
    setQuestion("");
    setAsking(true);
    try {
      const response = await ask(trimmed);
      setTurns((prev) =>
        prev.map((turn) => (turn.id === id ? { ...turn, response } : turn)),
      );
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Something went wrong.";
      setTurns((prev) =>
        prev.map((turn) =>
          turn.id === id ? { ...turn, error: message } : turn,
        ),
      );
    } finally {
      setAsking(false);
    }
  }

  const hasDocuments = documents.length > 0;
  const sampleLoaded = documents.some((doc) =>
    SAMPLE_FILENAMES.includes(doc.filename),
  );

  return (
    <main className="relative isolate flex-1">
      {/* Quiet cool glow, the brand's inner-page hero treatment. */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[28rem] bg-[radial-gradient(60%_70%_at_70%_0%,rgba(62,111,176,0.14),transparent_70%)]"
      />

      <div className="mx-auto w-full max-w-3xl px-5 py-16 sm:px-8 sm:py-24">
        <header className="mb-14">
          <Eyebrow>Struoware · RAG demo</Eyebrow>
          <h1 className="mt-5 font-display text-display-xl text-text">Compass</h1>
          <p className="mt-6 max-w-2xl text-lg leading-8 text-text-muted">
            Ask questions of your internal policies and procedures and get
            answers grounded in the source. Every claim links to the exact
            section it came from, and when the documents do not cover it, we
            say so instead of guessing.
          </p>
        </header>

        <section className="mb-12">
          <div className="mb-4 flex items-center justify-between gap-4">
            <Eyebrow>Documents</Eyebrow>
            {hasDocuments &&
              (confirmingClear ? (
                <span className="flex items-center gap-3 font-mono text-[0.6875rem] uppercase tracking-wider">
                  <span className="text-text-subtle">Clear all?</span>
                  <button
                    type="button"
                    onClick={handleClear}
                    disabled={clearing}
                    className="text-accent-bright transition-colors hover:text-text disabled:opacity-50"
                  >
                    {clearing ? "Clearing" : "Confirm"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmingClear(false)}
                    disabled={clearing}
                    className="text-text-subtle transition-colors hover:text-text"
                  >
                    Cancel
                  </button>
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmingClear(true)}
                  className="font-mono text-[0.6875rem] uppercase tracking-wider text-text-subtle transition-colors hover:text-text"
                >
                  Clear documents
                </button>
              ))}
          </div>

          <DropZone onUpload={handleUpload} uploading={uploading} />

          {!sampleLoaded && (
            <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5">
              <span className="text-sm text-text-subtle">
                No documents handy? Try it with our sample policy set.
              </span>
              <button
                type="button"
                onClick={handleLoadSample}
                disabled={loadingSample || uploading}
                className="font-mono text-[0.6875rem] uppercase tracking-wider text-accent-bright transition-colors hover:text-text disabled:opacity-50"
              >
                {loadingSample ? "Loading sample" : "Load sample documents"}
              </button>
            </div>
          )}

          {uploadError && (
            <p className="mt-2 text-sm text-danger">{uploadError}</p>
          )}
          <div className="mt-4">
            <DocumentList documents={documents} />
          </div>
        </section>

        <section className="mb-12">
          <Eyebrow className="mb-4">Ask</Eyebrow>

          {turns.length > 0 && (
            <div className="mb-6">
              <ChatThread turns={turns} />
            </div>
          )}

          <QuestionBox
            value={question}
            onChange={setQuestion}
            onSubmit={() => runAsk(question)}
            asking={asking}
            disabled={!hasDocuments}
          />

          {sampleLoaded && (
            <div className="mt-4">
              <p className="mb-2 font-mono text-[0.6875rem] uppercase tracking-wider text-text-subtle">
                {turns.length > 0 ? "Or try a follow-up" : "Try asking"}
              </p>
              <div className="flex flex-wrap gap-2">
                {SAMPLE_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => runAsk(q)}
                    disabled={asking}
                    className="rounded-md border border-border bg-surface px-3 py-1.5 text-left text-sm text-text-muted transition-colors duration-200 ease-forge hover:border-accent-bright hover:text-text disabled:opacity-50"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
