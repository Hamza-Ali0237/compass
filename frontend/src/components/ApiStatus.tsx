"use client";

import { useEffect, useState } from "react";
import { getHealth } from "@/lib/api";

type Status = "checking" | "online" | "offline";

// A small live indicator that confirms the frontend can reach the API.
// It proves the two halves are wired together. Nothing is persisted.
export default function ApiStatus() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    let active = true;
    getHealth()
      .then(() => active && setStatus("online"))
      .catch(() => active && setStatus("offline"));
    return () => {
      active = false;
    };
  }, []);

  const label = {
    checking: "Checking the API",
    online: "API online",
    offline: "API offline",
  }[status];

  const dot = {
    checking: "bg-amber-400",
    online: "bg-emerald-500",
    offline: "bg-red-500",
  }[status];

  return (
    <div className="inline-flex items-center gap-2 rounded-full border border-zinc-200 px-3 py-1 text-sm text-zinc-600 dark:border-zinc-800 dark:text-zinc-400">
      <span className={`h-2 w-2 rounded-full ${dot}`} aria-hidden />
      {label}
    </div>
  );
}
