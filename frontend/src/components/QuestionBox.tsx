"use client";

type Props = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  asking: boolean;
  disabled: boolean;
};

export default function QuestionBox({
  value,
  onChange,
  onSubmit,
  asking,
  disabled,
}: Props) {
  const canSubmit = value.trim().length > 0 && !asking && !disabled;

  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-950">
      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            if (canSubmit) {
              onSubmit();
            }
          }
        }}
        rows={3}
        placeholder={
          disabled
            ? "Add a document first, then ask a question"
            : "Ask a question about your documents"
        }
        disabled={disabled}
        className="w-full resize-none bg-transparent text-[15px] text-zinc-900 outline-none placeholder:text-zinc-400 disabled:cursor-not-allowed dark:text-zinc-100"
      />
      <div className="mt-2 flex items-center justify-between">
        <span className="text-xs text-zinc-400 dark:text-zinc-500">
          Enter to ask, Shift and Enter for a new line
        </span>
        <button
          type="button"
          onClick={onSubmit}
          disabled={!canSubmit}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-zinc-300 dark:disabled:bg-zinc-700"
        >
          {asking ? "Thinking" : "Ask"}
        </button>
      </div>
    </div>
  );
}
