import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/**
 * The forge-tick: a small slanted accent mark that echoes the faceted "S".
 * It precedes every eyebrow so each section opens the same way. Lifted from
 * the main struoware-site so the signature element stays consistent.
 */
export function ForgeTick({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn("h-[3px] w-5 shrink-0 bg-accent", className)}
      style={{ clipPath: "polygon(12% 0, 100% 0, 88% 100%, 0 100%)" }}
    />
  );
}

/** Mono uppercase kicker label, opened by the forge-tick. */
export function Eyebrow({
  children,
  className,
  tick = true,
}: {
  children: ReactNode;
  className?: string;
  tick?: boolean;
}) {
  return (
    <span
      className={cn(
        "flex items-center gap-2.5 font-mono text-eyebrow uppercase text-text-subtle",
        className,
      )}
    >
      {tick ? <ForgeTick /> : null}
      <span>{children}</span>
    </span>
  );
}
