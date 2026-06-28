"use client";

import { useRef, useState } from "react";
import { cn } from "@/lib/cn";

type Props = {
  onUpload: (file: File) => void;
  uploading: boolean;
};

const ACCEPT = ".pdf,.txt,.md,.markdown";

// A drag-and-drop area that also opens a file picker on click. We accept
// one file at a time to keep the flow simple.
export default function DropZone({ onUpload, uploading }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  function handleFiles(files: FileList | null) {
    const file = files?.[0];
    if (file && !uploading) {
      onUpload(file);
    }
  }

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => !uploading && inputRef.current?.click()}
      onKeyDown={(e) => {
        if ((e.key === "Enter" || e.key === " ") && !uploading) {
          inputRef.current?.click();
        }
      }}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        handleFiles(e.dataTransfer.files);
      }}
      className={cn(
        "flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed px-6 py-12 text-center transition-colors duration-200 ease-forge",
        dragging
          ? "border-accent-bright bg-surface-2"
          : "border-border bg-surface hover:border-accent-bright hover:bg-surface-2",
        uploading && "pointer-events-none opacity-60",
      )}
    >
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={(e) => handleFiles(e.target.files)}
      />
      <p className="text-sm font-medium text-text">
        {uploading ? "Adding your document" : "Drop a document here, or click to choose"}
      </p>
      <p className="mt-2 font-mono text-[0.6875rem] uppercase tracking-wider text-text-subtle">
        PDF · TXT · Markdown
      </p>
    </div>
  );
}
