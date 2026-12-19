"use client";

import { ShieldAlert } from "lucide-react";

export function AdvisoryBanner() {
  return (
    <div
      role="banner"
      className="flex items-center gap-3 border-b border-amber-500/30 bg-amber-950/50 px-4 py-2 text-xs text-amber-200"
    >
      <ShieldAlert className="h-4 w-4 shrink-0 text-amber-400" />
      <p>
        <strong className="font-semibold text-amber-100">ADVISORY TOOL ONLY:</strong>{" "}
        Flagged inconsistencies highlight excerpts that merit human comparison and are{" "}
        <span className="underline decoration-amber-400/70">not proof of wrongdoing, deception, or intent</span>.
        All analysis runs 100% locally with zero external AI API calls.
      </p>
    </div>
  );
}
