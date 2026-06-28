"use client";

import { useCallback, useEffect, useState } from "react";
import AnswerPanel from "@/components/AnswerPanel";
import DocumentList from "@/components/DocumentList";
import DropZone from "@/components/DropZone";
import QuestionBox from "@/components/QuestionBox";
import {
  ask,
  getDocuments,
  uploadDocument,
  type AskResponse,
  type DocumentSummary,
} from "@/lib/api";

export default function Home() {
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [response, setResponse] = useState<AskResponse | null>(null);

  const refreshDocuments = useCallback(async () => {
    try {
      setDocuments(await getDocuments());
    } catch {
      // The status of the document list is non-critical. If the API is
      // down, uploading or asking will surface a clear error.
    }
  }, []);

  useEffect(() => {
    refreshDocuments();
  }, [refreshDocuments]);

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

  async function handleAsk() {
    const trimmed = question.trim();
    if (!trimmed) {
      return;
    }
    setAskError(null);
    setAsking(true);
    setResponse(null);
    try {
      setResponse(await ask(trimmed));
    } catch (err) {
      setAskError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setAsking(false);
    }
  }

  return (
    <main className="min-h-full bg-zinc-50 dark:bg-black">
      <div className="mx-auto w-full max-w-3xl px-6 py-12">
        <header className="mb-10">
          <h1 className="text-3xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
            Compass
          </h1>
          <p className="mt-2 text-zinc-600 dark:text-zinc-400">
            Ask questions of your documents and get answers grounded in the
            source. Every claim links to where it came from, and when the
            documents do not cover it, we say so.
          </p>
        </header>

        <section className="mb-8">
          <DropZone onUpload={handleUpload} uploading={uploading} />
          {uploadError && (
            <p className="mt-2 text-sm text-red-600 dark:text-red-400">
              {uploadError}
            </p>
          )}
          <div className="mt-4">
            <DocumentList documents={documents} />
          </div>
        </section>

        <section className="mb-8">
          <QuestionBox
            value={question}
            onChange={setQuestion}
            onSubmit={handleAsk}
            asking={asking}
            disabled={documents.length === 0}
          />
          {askError && (
            <p className="mt-2 text-sm text-red-600 dark:text-red-400">
              {askError}
            </p>
          )}
        </section>

        {asking && (
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Reading your documents and writing a grounded answer.
          </p>
        )}

        {response && !asking && <AnswerPanel response={response} />}
      </div>
    </main>
  );
}
