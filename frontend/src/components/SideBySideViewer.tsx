"use client";

import { useState } from "react";
import { DiscrepancyFlag, FlagStatementExcerpt, ReviewStatus } from "@/lib/api";

interface Props {
  flag: DiscrepancyFlag;
  index: number;
  canReview?: boolean;
  onSaveReview: (
    flagId: number,
    status: Exclude<ReviewStatus, "unreviewed">,
    notes: string,
  ) => Promise<void>;
}

const PRIORITY_STYLES: Record<string, string> = {
  high: "border-secondary bg-secondary text-on-secondary",
  medium: "border-tertiary bg-tertiary-container text-on-tertiary-container",
  low: "border-primary bg-surface-variant text-primary",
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
    <div className="flex flex-col gap-gutter-xs rounded-sm border border-on-surface bg-surface-container-highest p-gutter-md">
      <div className="flex items-center justify-between gap-2">
        <span
          className={`font-mono text-[12px] font-medium uppercase tracking-wide ${
            side === "A" ? "text-primary" : "text-secondary"
          }`}
        >
          Statement {side} · {doc.statement_key}
        </span>
        <span className="font-mono text-[12px] tabular-nums text-on-surface">
          chars {safeStart}–{safeEnd}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
        <span
          className={`rounded-sm border px-1.5 py-0.5 font-label text-[12px] font-semibold ${
            side === "A"
              ? "border-primary/50 bg-surface-variant text-primary"
              : "border-secondary/50 bg-secondary-container text-on-secondary-container"
          }`}
        >
          {doc.title}
        </span>
        <span className="font-mono text-[11px] text-outline">·</span>
        <span
          className={`font-label text-[12px] font-semibold ${
            side === "A" ? "text-primary" : "text-secondary"
          }`}
        >
          {doc.author}
        </span>
      </div>
      <p className="max-h-56 overflow-y-auto pt-1 font-body text-[13px] leading-[19px] text-on-surface">
        <span>{before}</span>
        <mark className="border-b-2 border-secondary bg-tertiary-container px-1 font-semibold text-on-tertiary-container">
          {match || doc.excerpt}
        </mark>
        <span>{after}</span>
      </p>
    </div>
  );
}

export function SideBySideViewer({ flag, index, canReview = true, onSaveReview }: Props) {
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
  const flagNum = String(index + 1).padStart(2, "0");
  const nliPart =
    flag.nli_contradiction_score !== null
      ? ` · NLI ${(flag.nli_contradiction_score * 100).toFixed(0)}%`
      : "";
  const cleanModelLabel = (flag.model_id || "Qwen2.5-7B-Instruct-4bit")
    .split("/")
    .pop()
    ?.replace(/^mlx-community__/, "") || "Qwen2.5-7B-Instruct-4bit";

  return (
    <article className="relative flex flex-col gap-gutter-md rounded-sm border border-on-surface bg-surface-container-low p-gutter-lg shadow-[3px_3px_0px_#1E1B17]">
      {/* Header Row matching Stitch FLAG #01 · DATE · NLI 99% */}
      <div className="flex flex-wrap items-center justify-between gap-gutter-sm border-b border-on-surface pb-gutter-sm">
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <span className="rounded-sm border border-secondary bg-secondary-container px-gutter-sm py-gutter-xs font-mono text-[12px] font-medium uppercase text-on-secondary-container">
            FLAG #{flagNum} · {flag.category}
            {nliPart}
          </span>
          <span className="font-mono text-[12px] text-on-surface">
            CONF: {(flag.confidence * 100).toFixed(0)}%
          </span>
          <span
            className={`rounded-sm border px-2 py-0.5 font-mono text-[11px] font-semibold uppercase ${
              PRIORITY_STYLES[flag.severity] ||
              "border-outline-variant bg-surface-container-lowest text-outline"
            }`}
          >
            {flag.severity} priority
          </span>
        </div>
        <span className="font-mono text-[11px] font-medium text-primary">
          {cleanModelLabel} · {flag.adapter_version}
        </span>
      </div>

      {/* Side-by-Side Excerpts */}
      <div className="grid grid-cols-1 gap-gutter-md md:grid-cols-2">
        <HighlightedDocument side="A" doc={flag.statement_a} />
        <HighlightedDocument side="B" doc={flag.statement_b} />
      </div>

      {/* Neutral Analysis + Symbolic Checks + Benign Alternatives */}
      <div className="grid grid-cols-1 gap-gutter-md rounded-sm border border-outline-variant bg-surface-container-lowest p-gutter-md md:grid-cols-2">
        <div className="space-y-2">
          <p className="font-mono text-[11px] font-medium uppercase tracking-wider text-primary">
            Neutral Forensic Summary
          </p>
          <p className="font-body text-[13px] leading-[19px] text-on-surface">
            {flag.neutral_explanation}
          </p>
          {symbolicEntries.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {symbolicEntries.map(([key, val]) => (
                <span
                  key={key}
                  className="rounded-sm border border-outline-variant bg-surface-container px-2 py-0.5 font-mono text-[11px] text-on-surface"
                >
                  {key}: {String(val.status ?? "")}
                  {val.delta ? ` (${String(val.delta)})` : ""}
                  {val.cycle_detected ? " (cycle)" : ""}
                  {val.unit_mismatch ? " (unit mismatch)" : ""}
                </span>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-2">
          <p className="font-mono text-[11px] font-medium uppercase tracking-wider text-tertiary">
            Plausible Benign Explanations
          </p>
          <ul className="list-disc space-y-1 pl-4 font-body text-[13px] leading-[19px] text-on-surface">
            {flag.benign_explanations.map((reason, idx) => (
              <li key={idx}>{reason}</li>
            ))}
          </ul>
        </div>
      </div>

      {/* Detective Human-in-the-Loop Sign-Off */}
      <div className="rounded-sm border border-on-surface bg-surface-container p-gutter-md">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono text-[11px] font-medium uppercase tracking-wider text-on-surface">
            Detective Sign-Off (Required for Brief Export)
          </span>
          <span className="rounded-sm border border-outline-variant bg-surface-container-lowest px-2 py-0.5 font-mono text-[11px] text-primary">
            {flag.review_status}
            {flag.reviewer_id ? ` · ${flag.reviewer_id}` : ""}
          </span>
        </div>

        {canReview ? (
          <>
            <div className="grid gap-2 md:grid-cols-3">
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as Exclude<ReviewStatus, "unreviewed">)}
                className="rounded-sm border border-on-surface bg-surface-container-lowest px-2.5 py-1.5 font-body text-[13px] text-on-surface outline-none focus:border-primary"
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
                className="rounded-sm border border-on-surface bg-surface-container-lowest px-2.5 py-1.5 font-body text-[13px] text-on-surface outline-none focus:border-primary md:col-span-2"
              />
            </div>

            <div className="mt-2.5 flex items-center justify-end gap-3">
              {savedMsg && (
                <span className="font-mono text-[11px] text-primary">
                  ✓ Saved to forensic audit trail
                </span>
              )}
              <button
                type="button"
                onClick={handleSave}
                disabled={saving}
                className="rounded-sm border border-on-surface bg-primary px-3 py-1 font-label text-[12px] font-semibold text-on-primary shadow-[2px_2px_0px_#1E1B17] transition-colors hover:bg-primary-container active:translate-x-[1px] active:translate-y-[1px] active:shadow-none disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save Review Decision"}
              </button>
            </div>
          </>
        ) : (
          <p className="font-mono text-[11px] text-outline">
            Read-only Auditor access: only Detective, Supervisor, or Admin roles can modify sign-off decisions.
            {flag.reviewer_notes ? ` Notes: "${flag.reviewer_notes}"` : ""}
          </p>
        )}
      </div>
    </article>
  );
}
