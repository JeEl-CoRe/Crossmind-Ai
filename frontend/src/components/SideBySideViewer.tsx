"use client";

import { useState } from "react";
import { CheckCircle2, Cpu, FileText, Scale } from "lucide-react";
import { DiscrepancyFlag, FlagStatementExcerpt, ReviewStatus } from "@/lib/api";

interface Props {
  flag: DiscrepancyFlag;
  onSaveReview: (
    flagId: number,
    status: Exclude<ReviewStatus, "unreviewed">,
    notes: string,
  ) => Promise<void>;
}

const CATEGORY_COLORS: Record<string, string> = {
  DATE: "bg-sky-500/15 text-sky-300 ring-sky-500/40",
  LOCATION: "bg-violet-500/15 text-violet-300 ring-violet-500/40",
  QUANTITY: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/40",
  SEQUENCE: "bg-amber-500/15 text-amber-300 ring-amber-500/40",
};

const SEVERITY_COLORS: Record<string, string> = {
  high: "bg-rose-500/15 text-rose-300 ring-rose-500/40",
  medium: "bg-amber-500/15 text-amber-300 ring-amber-500/40",
  low: "bg-slate-700/50 text-slate-300 ring-slate-600",
};

const REVIEW_OPTIONS: { value: Exclude<ReviewStatus, "unreviewed">; label: string }[] = [
  { value: "confirmed_discrepancy", label: "Confirmed Discrepancy" },
  { value: "needs_follow_up", label: "Needs Follow-Up" },
  { value: "explained_benign", label: "Explained / Benign" },
  { value: "dismissed", label: "Dismissed (False Positive)" },
];

function HighlightedDocument({
  side,
  doc,
}: {
  side: "A" | "B";
  doc: FlagStatementExcerpt;
}) {
  const safeStart = Math.max(0, Math.min(doc.char_start, doc.raw_text.length));
  const safeEnd = Math.max(safeStart, Math.min(doc.char_end, doc.raw_text.length));
  const before = doc.raw_text.slice(0, safeStart);
  const match = doc.raw_text.slice(safeStart, safeEnd);
  const after = doc.raw_text.slice(safeEnd);

  return (
    <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-950/70">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
        <div className="flex items-center gap-2">
          <FileText className="h-4 w-4 text-sky-400" />
          <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-sky-300">
            Statement {side} · {doc.statement_key}
          </span>
          <span className="truncate text-xs font-medium text-slate-200">{doc.title}</span>
        </div>
        <span className="font-mono text-[11px] text-slate-500">
          chars {safeStart}–{safeEnd}
        </span>
      </div>
      <div className="px-4 py-2 text-[11px] text-slate-400">Author: {doc.author}</div>
      <div className="max-h-64 overflow-y-auto px-4 pb-4 text-sm leading-relaxed text-slate-300">
        <span>{before}</span>
        <mark className="rounded bg-amber-400/25 px-1 py-0.5 text-amber-100 ring-1 ring-amber-400/60">
          {match || doc.excerpt}
        </mark>
        <span>{after}</span>
      </div>
    </div>
  );
}

export function SideBySideViewer({ flag, onSaveReview }: Props) {
  const [status, setStatus] = useState<Exclude<ReviewStatus, "unreviewed">>(
    flag.review_status === "unreviewed" ? "needs_follow_up" : flag.review_status,
  );
  const [notes, setNotes] = useState(flag.reviewer_notes || "");
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState(false);

  async function handleSave() {
    setSaving(true);
    setSavedMsg(false);
    try {
      await onSaveReview(flag.id, status, notes);
      setSavedMsg(true);
    } finally {
      setSaving(false);
    }
  }

  const symbolicEntries = Object.entries(flag.symbolic_evidence || {});

  return (
    <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5">
      {/* Header Badges */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`rounded-md px-2.5 py-1 text-xs font-semibold ring-1 ${
              CATEGORY_COLORS[flag.category] || "bg-slate-800 text-slate-200"
            }`}
          >
            {flag.category}
          </span>
          <span
            className={`rounded-md px-2 py-1 text-xs font-medium uppercase ring-1 ${
              SEVERITY_COLORS[flag.severity] || "bg-slate-800 text-slate-300"
            }`}
          >
            {flag.severity} priority
          </span>
          <span className="rounded-md bg-slate-800 px-2 py-1 font-mono text-xs text-slate-300">
            Conf: {(flag.confidence * 100).toFixed(0)}%
          </span>
          {flag.nli_contradiction_score !== null && (
            <span className="rounded-md bg-slate-800 px-2 py-1 font-mono text-xs text-slate-300">
              NLI: {(flag.nli_contradiction_score * 100).toFixed(0)}%
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
          <Cpu className="h-3.5 w-3.5 text-sky-400" />
          <span className="font-mono">
            {flag.model_id} · {flag.adapter_version}
          </span>
        </div>
      </div>

      {/* Side-by-Side Original Excerpts */}
      <div className="grid gap-4 lg:grid-cols-2">
        <HighlightedDocument side="A" doc={flag.statement_a} />
        <HighlightedDocument side="B" doc={flag.statement_b} />
      </div>

      {/* Neutral Forensic Analysis + Symbolic Proof + Benign Alternatives */}
      <div className="grid gap-4 rounded-lg border border-slate-800 bg-slate-950/60 p-4 lg:grid-cols-2">
        <div className="space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-sky-300">
            <Scale className="h-3.5 w-3.5" />
            Neutral Forensic Summary
          </div>
          <p className="text-sm text-slate-200">{flag.neutral_explanation}</p>

          {symbolicEntries.length > 0 && (
            <div className="pt-2">
              <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Deterministic Symbolic Checks
              </p>
              <div className="flex flex-wrap gap-1.5">
                {symbolicEntries.map(([key, val]) => (
                  <span
                    key={key}
                    className="rounded border border-slate-700 bg-slate-900 px-2 py-1 font-mono text-[11px] text-slate-300"
                  >
                    {key}: {String(val.status ?? "")}
                    {val.delta ? ` (${String(val.delta)})` : ""}
                    {val.cycle_detected ? " (cycle detected)" : ""}
                    {val.unit_mismatch ? " (unit mismatch)" : ""}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wider text-amber-300">
            Plausible Benign Explanations (Review Before Concluding)
          </p>
          <ul className="list-disc space-y-1 pl-4 text-sm text-slate-300">
            {flag.benign_explanations.map((reason, idx) => (
              <li key={idx}>{reason}</li>
            ))}
          </ul>
        </div>
      </div>

      {/* Detective Human-in-the-Loop Sign-Off */}
      <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Detective Sign-Off (Required for Court-Safe Brief Export)
          </span>
          <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-xs text-slate-300">
            Current: <strong className="text-sky-300">{flag.review_status}</strong>
            {flag.reviewer_id ? ` · ${flag.reviewer_id}` : ""}
          </span>
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as Exclude<ReviewStatus, "unreviewed">)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
          >
            {REVIEW_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <input
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Detective notes (e.g., verify CAD console / re-interview witness)..."
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500 md:col-span-2"
          />
        </div>

        <div className="mt-3 flex items-center justify-end gap-3">
          {savedMsg && (
            <span className="flex items-center gap-1 text-xs text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5" /> Logged to forensic audit trail
            </span>
          )}
          <button
            type="button"
            onClick={handleSave}
            disabled={saving}
            className="rounded-lg bg-sky-600 px-4 py-1.5 text-xs font-semibold text-white transition hover:bg-sky-500 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save Review Decision"}
          </button>
        </div>
      </div>
    </div>
  );
}
