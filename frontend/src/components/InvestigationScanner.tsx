"use client";

import { StatementRecord } from "@/lib/api";

export function InvestigationScanner({
  statements,
  caseNumber,
}: {
  statements: StatementRecord[];
  caseNumber: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="relative overflow-hidden rounded-sm border border-on-surface bg-surface-container-low p-gutter-lg"
    >
      {/* Subtle sweeping forensic scan beam */}
      <div
        aria-hidden="true"
        className="animate-scan-line pointer-events-none absolute inset-x-0 top-0 z-10 h-14 bg-gradient-to-b from-transparent via-primary/20 to-transparent"
      />

      {/* Pre-loaded statement cards being examined */}
      <div className="relative grid grid-cols-1 gap-gutter-md md:grid-cols-2">
        {statements.slice(0, 4).map((stmt) => (
          <div
            key={stmt.id}
            className="rounded-sm border border-outline-variant bg-surface-container-lowest/90 p-gutter-md opacity-85"
          >
            <div className="mb-1 flex items-center justify-between gap-2">
              <span className="font-mono text-[11px] font-medium uppercase text-primary">
                {stmt.statement_key} · {stmt.doc_type}
              </span>
              <span className="font-mono text-[10px] text-outline">
                {stmt.char_count} chars
              </span>
            </div>
            <p className="mb-1 font-label text-[12px] font-semibold text-on-surface">
              {stmt.title}
            </p>
            <p className="line-clamp-3 font-body text-[12px] leading-[18px] text-outline">
              {stmt.raw_text}
            </p>
          </div>
        ))}

        {/* Animated Magnifying Glass Roaming Over Pre-Loaded Evidence */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center"
        >
          <div className="animate-magnify-roam flex items-center justify-center drop-shadow-[4px_4px_0px_rgba(30,27,23,0.45)]">
            <svg
              width="86"
              height="86"
              viewBox="0 0 86 86"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
            >
              {/* Lens tint */}
              <circle
                cx="35"
                cy="35"
                r="24"
                fill="#005D42"
                fillOpacity="0.16"
                stroke="#1E1B17"
                strokeWidth="4.5"
              />
              {/* Inner archival rim */}
              <circle
                cx="35"
                cy="35"
                r="19.5"
                stroke="#005D42"
                strokeWidth="2"
                strokeDasharray="4 3"
              />
              {/* Lens highlight glare */}
              <path
                d="M23 26C25.5 21.5 30 19 35 19"
                stroke="#FFFFFF"
                strokeWidth="3"
                strokeLinecap="round"
                strokeOpacity="0.85"
              />
              {/* Crosshair center dot */}
              <circle cx="35" cy="35" r="2.5" fill="#BB0112" />
              {/* Handle */}
              <line
                x1="53"
                y1="53"
                x2="75"
                y2="75"
                stroke="#1E1B17"
                strokeWidth="8"
                strokeLinecap="round"
              />
              <line
                x1="55"
                y1="55"
                x2="73"
                y2="73"
                stroke="#005D42"
                strokeWidth="3.5"
                strokeLinecap="round"
              />
            </svg>
          </div>
        </div>
      </div>

      {/* Caption Footer */}
      <div className="relative z-20 mt-gutter-md flex flex-wrap items-center justify-between gap-2 border-t border-outline-variant pt-gutter-sm">
        <div className="flex items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-primary" />
          <span className="font-mono text-[12px] font-medium uppercase text-on-surface">
            Crossmind AI is inspecting {statements.length} pre-loaded statements ({caseNumber})...
          </span>
        </div>
        <span className="font-mono text-[11px] text-outline">
          DATES · LOCATIONS · QUANTITIES · SEQUENCES
        </span>
      </div>
    </div>
  );
}
