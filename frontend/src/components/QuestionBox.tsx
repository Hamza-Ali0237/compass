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
    <div className="rounded-lg border border-border bg-surface p-4 transition-colors duration-200 ease-forge focus-within:border-accent-bright">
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
        className="w-full resize-none bg-transparent text-[15px] text-text outline-none placeholder:text-text-subtle disabled:cursor-not-allowed"
      />
      <div className="mt-2 flex items-center justify-between gap-3">
        <span className="font-mono text-[0.6875rem] uppercase tracking-wider text-text-subtle">
          Enter to ask · Shift+Enter for a new line
        </span>
        <button
          type="button"
          onClick={onSubmit}
          disabled={!canSubmit}
          className="inline-flex h-11 items-center justify-center rounded-md bg-text px-5 text-sm font-medium tracking-tight text-bg shadow-sm transition duration-200 ease-forge hover:-translate-y-px hover:bg-white active:translate-y-0 disabled:pointer-events-none disabled:opacity-40"
        >
          {asking ? "Thinking" : "Ask"}
        </button>
      </div>
    </div>
  );
}
