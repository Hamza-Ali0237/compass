"use client";

import { useEffect, useRef } from "react";
import AnswerPanel from "@/components/AnswerPanel";
import type { AskResponse } from "@/lib/api";

// One exchange in the conversation. response and error stay null while the
// request is in flight, which is how we render the pending state.
export type Turn = {
  id: string;
  question: string;
  response: AskResponse | null;
  error: string | null;
};

export default function ChatThread({ turns }: { turns: Turn[] }) {
  const endRef = useRef<HTMLDivElement | null>(null);

  // Keep the latest turn in view as the conversation grows.
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);

  if (turns.length === 0) {
    return null;
  }

  return (
    <div className="space-y-8">
      {turns.map((turn) => {
        const interpreted = turn.response?.interpreted_question ?? null;
        const pending = turn.response === null && turn.error === null;
        return (
          <div key={turn.id} className="space-y-4">
            {/* The visitor's question. */}
            <div className="flex flex-col items-end">
              <div className="max-w-[85%] rounded-lg rounded-br-sm border border-border bg-surface-2 px-4 py-3">
                <p className="text-[15px] leading-7 text-text">
                  {turn.question}
                </p>
              </div>
              {interpreted && (
                <p className="mt-1.5 max-w-[85%] text-right font-mono text-[0.6875rem] leading-5 text-text-subtle">
                  We read this as: {interpreted}
                </p>
              )}
            </div>

            {/* Our answer, or a pending or error state. */}
            {pending && (
              <p className="font-mono text-[0.6875rem] uppercase tracking-wider text-text-subtle">
                Reading your documents and writing a grounded answer
              </p>
            )}
            {turn.error && (
              <p className="border-l-2 border-danger pl-4 text-sm text-danger">
                {turn.error}
              </p>
            )}
            {turn.response && (
              <AnswerPanel response={turn.response} prefix={turn.id} />
            )}
          </div>
        );
      })}
      <div ref={endRef} />
    </div>
  );
}
