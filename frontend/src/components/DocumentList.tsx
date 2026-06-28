"use client";

import type { DocumentSummary } from "@/lib/api";

export default function DocumentList({
  documents,
}: {
  documents: DocumentSummary[];
}) {
  if (documents.length === 0) {
    return (
      <p className="px-1 text-sm text-zinc-500 dark:text-zinc-500">
        No documents yet. Add one above to get started.
      </p>
    );
  }

  return (
    <ul className="space-y-2">
      {documents.map((doc) => (
        <li
          key={doc.filename}
          className="flex items-center justify-between rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm dark:border-zinc-800 dark:bg-zinc-950"
        >
          <span className="truncate text-zinc-800 dark:text-zinc-200">
            {doc.filename}
          </span>
          <span className="ml-3 shrink-0 text-xs text-zinc-400 dark:text-zinc-500">
            {doc.chunks} {doc.chunks === 1 ? "chunk" : "chunks"}
          </span>
        </li>
      ))}
    </ul>
  );
}
