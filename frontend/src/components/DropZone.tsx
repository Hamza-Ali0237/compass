"use client";

import { useRef, useState } from "react";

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
      className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-center transition-colors ${
        dragging
          ? "border-emerald-500 bg-emerald-50 dark:bg-emerald-950/30"
          : "border-zinc-300 hover:border-zinc-400 dark:border-zinc-700 dark:hover:border-zinc-600"
      } ${uploading ? "pointer-events-none opacity-60" : ""}`}
    >
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={(e) => handleFiles(e.target.files)}
      />
      <p className="text-sm font-medium text-zinc-800 dark:text-zinc-200">
        {uploading ? "Adding your document" : "Drop a document here, or click to choose"}
      </p>
      <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-500">
        PDF, TXT, or Markdown
      </p>
    </div>
  );
}
