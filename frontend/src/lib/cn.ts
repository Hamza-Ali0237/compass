/** Tiny class-name joiner. Keeps us off a runtime dependency for trivial merging. */
export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(" ");
}
