"use client";

import type { DocumentSummary } from "@/lib/api";

export default function DocumentList({
  documents,
}: {
  documents: DocumentSummary[];
}) {
  if (documents.length === 0) {
    return (
      <p className="px-1 text-sm text-text-subtle">
        No documents yet. Add one above to get started.
      </p>
    );
  }

  return (
    <ul className="space-y-2">
      {documents.map((doc) => (
        <li
          key={doc.filename}
          className="flex items-center justify-between gap-3 rounded-md border border-border bg-surface px-4 py-2.5 text-sm"
        >
          <span className="flex min-w-0 items-center gap-2.5">
            <span
              aria-hidden
              className="h-1.5 w-1.5 shrink-0 bg-accent"
              style={{ clipPath: "polygon(12% 0, 100% 0, 88% 100%, 0 100%)" }}
            />
            <span className="truncate text-text">{doc.filename}</span>
          </span>
          <span className="shrink-0 font-mono text-[0.6875rem] uppercase tracking-wider text-text-subtle">
            {doc.chunks} {doc.chunks === 1 ? "chunk" : "chunks"}
          </span>
        </li>
      ))}
    </ul>
  );
}
