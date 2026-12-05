"use client";

import { useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import type { AskResponse, Citation } from "@/lib/api";
import { Eyebrow } from "@/components/ui/Eyebrow";
import { ForgeCardAccent } from "@/components/ui/ForgeCardAccent";
import { cn } from "@/lib/cn";

// Minimal element styling so Markdown renders cleanly on the dark canvas
// without pulling in the Tailwind typography plugin.
const markdownComponents = (
  onCite: (id: number) => void,
  cited: Set<number>,
  anchorId: (id: number) => string,
): Components => ({
  p: ({ children }) => (
    <p className="mb-3 leading-7 text-text last:mb-0">{children}</p>
  ),
  ul: ({ children }) => (
    <ul className="mb-3 list-disc space-y-1.5 pl-5 text-text marker:text-text-subtle">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="mb-3 list-decimal space-y-1.5 pl-5 text-text marker:text-text-subtle">
      {children}
    </ol>
  ),
  strong: ({ children }) => (
    <strong className="font-semibold text-text">{children}</strong>
  ),
  code: ({ children }) => (
    <code className="rounded-sm bg-surface-2 px-1.5 py-0.5 font-mono text-[0.85em] text-text">
      {children}
    </code>
  ),
  a: ({ href, children }) => {
    // Inline citation markers were rewritten to #<prefix>-cite-N links
    // upstream. We match the trailing -cite-N so each panel's anchors stay
    // unique to its own turn in the thread.
    const match =
      href && href.startsWith("#") ? /-cite-(\d+)$/.exec(href) : null;
    if (!match) {
      return (
        <a
          href={href}
          target="_blank"
          rel="noreferrer"
          className="text-accent-bright underline decoration-accent/40 underline-offset-2 hover:decoration-accent-bright"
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
        className={cn(
          "mx-0.5 inline-flex h-[1.15rem] min-w-[1.15rem] translate-y-[1px] items-center justify-center rounded-sm px-1 font-mono text-[0.7rem] font-medium tabular-nums transition-colors duration-150",
          known
            ? "cursor-pointer bg-accent/15 text-accent-bright ring-1 ring-inset ring-accent/40 hover:bg-accent/25 hover:text-text"
            : "bg-surface-2 text-text-subtle",
        )}
      >
        {id}
      </button>
    );
  },
});

function SourceCard({
  citation,
  anchorId,
  active,
}: {
  citation: Citation;
  anchorId: string;
  active: boolean;
}) {
  // Build the source label from what we have: filename, then the section
  // heading when the document had one, then a page number for PDFs.
  const location = [
    citation.filename,
    citation.section,
    citation.page !== null ? `p.${citation.page}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <li
      id={anchorId}
      className={cn(
        "group relative scroll-mt-24 overflow-hidden rounded-md border p-4 transition-colors duration-200 ease-forge",
        active
          ? "border-accent-bright bg-surface-2"
          : "border-border bg-surface hover:border-accent-bright hover:bg-surface-2",
      )}
    >
      <ForgeCardAccent />
      <div className="mb-2 flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-sm bg-accent/15 px-1 font-mono text-[0.7rem] font-medium text-accent-bright ring-1 ring-inset ring-accent/40">
            {citation.id}
          </span>
          <span className="truncate font-mono text-xs text-text-muted">
            {location}
          </span>
        </div>
        <span className="shrink-0 font-mono text-[0.6875rem] uppercase tracking-wider text-text-subtle">
          {(citation.score * 100).toFixed(0)}% match
        </span>
      </div>
      <p className="text-sm leading-6 text-text-muted">{citation.snippet}</p>
    </li>
  );
}

export default function AnswerPanel({
  response,
  prefix,
}: {
  response: AskResponse;
  // Unique per thread turn, so citation anchors and jump targets never
  // collide across the multiple panels a conversation renders.
  prefix: string;
}) {
  const [activeId, setActiveId] = useState<number | null>(null);

  const citedIds = new Set(response.citations.map((c) => c.id));
  const anchorId = (id: number) => `${prefix}-cite-${id}`;

  function handleCite(id: number) {
    setActiveId(id);
    document
      .getElementById(anchorId(id))
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  // Rewrite inline [n] markers into links our custom renderer turns into
  // clickable citation chips, namespaced to this turn.
  // An answer we could not ground cites nothing, so any [n] marker in it
  // would be a chip pointing nowhere. Drop them.
  const answerText = response.grounded
    ? response.answer
    : response.answer.replace(/\s*\[\d+\]/g, "");
  const linkedAnswer = answerText.replace(
    /\[(\d+)\]/g,
    (_match, n) => `[${n}](#${prefix}-cite-${n})`,
  );

  return (
    <section className="group relative overflow-hidden rounded-lg border border-border bg-surface p-6 sm:p-8">
      <ForgeCardAccent />

      <Eyebrow className="mb-5">
        {response.grounded ? "Grounded answer" : "No grounded answer"}
      </Eyebrow>

      {!response.grounded && (
        <p className="mb-4 border-l-2 border-border pl-4 text-sm text-text-subtle">
          We could not ground this in your documents, so we are not citing any
          source.
        </p>
      )}

      <div className="text-[15px]">
        <ReactMarkdown
          components={markdownComponents(handleCite, citedIds, anchorId)}
        >
          {linkedAnswer}
        </ReactMarkdown>
      </div>

      {response.citations.length > 0 && (
        <div className="mt-7 border-t border-border pt-6">
          <Eyebrow className="mb-4">Sources</Eyebrow>
          <ul className="space-y-3">
            {response.citations.map((citation) => (
              <SourceCard
                key={citation.id}
                citation={citation}
                anchorId={anchorId(citation.id)}
                active={activeId === citation.id}
              />
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
