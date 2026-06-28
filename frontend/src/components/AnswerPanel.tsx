"use client";

import { useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import type { AskResponse, Citation } from "@/lib/api";

// Minimal element styling so Markdown renders cleanly without pulling in
// the Tailwind typography plugin.
const markdownComponents = (
  onCite: (id: number) => void,
  cited: Set<number>,
): Components => ({
  p: ({ children }) => (
    <p className="mb-3 leading-7 text-zinc-800 dark:text-zinc-200">{children}</p>
  ),
  ul: ({ children }) => (
    <ul className="mb-3 list-disc space-y-1 pl-5 text-zinc-800 dark:text-zinc-200">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="mb-3 list-decimal space-y-1 pl-5 text-zinc-800 dark:text-zinc-200">
      {children}
    </ol>
  ),
  strong: ({ children }) => (
    <strong className="font-semibold text-zinc-900 dark:text-zinc-50">
      {children}
    </strong>
  ),
  code: ({ children }) => (
    <code className="rounded bg-zinc-100 px-1 py-0.5 text-sm dark:bg-zinc-800">
      {children}
    </code>
  ),
  a: ({ href, children }) => {
    // Inline citation markers were rewritten to #cite-N links upstream.
    const match = /^#cite-(\d+)$/.exec(href ?? "");
    if (!match) {
      return (
        <a
          href={href}
          target="_blank"
          rel="noreferrer"
          className="text-emerald-700 underline dark:text-emerald-400"
        >
          {children}
        </a>
      );
    }
    const id = Number(match[1]);
    const known = cited.has(id);
    return (
      <button
        type="button"
        disabled={!known}
        onClick={() => onCite(id)}
        title={known ? `Jump to source ${id}` : `Source ${id}`}
        className={`mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded px-1 align-text-top text-xs font-semibold ${
          known
            ? "cursor-pointer bg-emerald-100 text-emerald-800 hover:bg-emerald-200 dark:bg-emerald-900/50 dark:text-emerald-300 dark:hover:bg-emerald-900"
            : "bg-zinc-100 text-zinc-500 dark:bg-zinc-800"
        }`}
      >
        {id}
      </button>
    );
  },
});

function SourceCard({
  citation,
  active,
}: {
  citation: Citation;
  active: boolean;
}) {
  const location =
    citation.page !== null
      ? `${citation.filename}, page ${citation.page}`
      : citation.filename;
  return (
    <li
      id={`cite-${citation.id}`}
      className={`scroll-mt-24 rounded-lg border p-4 transition-colors ${
        active
          ? "border-emerald-400 bg-emerald-50 dark:border-emerald-500 dark:bg-emerald-950/30"
          : "border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-950"
      }`}
    >
      <div className="mb-2 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-5 min-w-5 items-center justify-center rounded bg-emerald-100 px-1 text-xs font-semibold text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300">
            {citation.id}
          </span>
          <span className="text-sm font-medium text-zinc-900 dark:text-zinc-100">
            {location}
          </span>
        </div>
        <span className="text-xs text-zinc-400 dark:text-zinc-500">
          match {(citation.score * 100).toFixed(0)}%
        </span>
      </div>
      <p className="text-sm leading-6 text-zinc-600 dark:text-zinc-400">
        {citation.snippet}
      </p>
    </li>
  );
}

export default function AnswerPanel({ response }: { response: AskResponse }) {
  const [activeId, setActiveId] = useState<number | null>(null);

  const citedIds = new Set(response.citations.map((c) => c.id));

  function handleCite(id: number) {
    setActiveId(id);
    document
      .getElementById(`cite-${id}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  // Rewrite inline [n] markers into links our custom renderer turns into
  // clickable citation chips.
  const linkedAnswer = response.answer.replace(
    /\[(\d+)\]/g,
    (_match, n) => `[${n}](#cite-${n})`,
  );

  return (
    <section className="rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-950">
      {!response.grounded && (
        <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          We could not ground this in your documents, so we are not citing any
          source.
        </div>
      )}

      <div className="text-[15px]">
        <ReactMarkdown components={markdownComponents(handleCite, citedIds)}>
          {linkedAnswer}
        </ReactMarkdown>
      </div>

      {response.citations.length > 0 && (
        <div className="mt-6 border-t border-zinc-100 pt-5 dark:border-zinc-800">
          <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
            Sources
          </h3>
          <ul className="space-y-3">
            {response.citations.map((citation) => (
              <SourceCard
                key={citation.id}
                citation={citation}
                active={activeId === citation.id}
              />
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
