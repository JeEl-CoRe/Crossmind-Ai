"use client";

import { ChatCitation } from "@/lib/api";

export interface ChatTurn {
  question: string;
  answer: string;
  citations: ChatCitation[];
}

export function RagChatPanel({
  turns,
  loading,
}: {
  turns: ChatTurn[];
  loading: boolean;
}) {
  return (
    <div className="space-y-3">
      {turns.length === 0 && !loading && (
        <div className="rounded-sm border border-outline-variant bg-surface-container-lowest p-gutter-md font-body text-[13px] text-outline">
          Use the pinned forensic search bar above to ask grounded questions across all statements in this case — e.g.,{" "}
          <span className="font-semibold text-on-surface">
            &ldquo;What did each statement say about the arrival time, gate location, and pallet count?&rdquo;
          </span>
        </div>
      )}

      {loading && (
        <div className="rounded-sm border border-primary bg-surface-variant p-gutter-md font-mono text-[12px] text-on-surface-variant">
          Searching case statements and generating grounded conversation response...
        </div>
      )}

      {turns.map((turn, i) => (
        <div
          key={i}
          className="space-y-2 rounded-sm border border-on-surface bg-surface-container-lowest p-gutter-md"
        >
          <p className="font-mono text-[12px] font-medium text-primary">
            QUERY: {turn.question}
          </p>
          <p className="whitespace-pre-wrap font-body text-[14px] leading-[21px] text-on-surface">
            {turn.answer}
          </p>
          {turn.citations.length > 0 && (
            <div className="space-y-1.5 border-t border-outline-variant pt-2">
              <p className="font-mono text-[11px] uppercase tracking-wider text-outline">
                Verbatim Source Citations
              </p>
              {turn.citations.map((c, j) => (
                <div
                  key={j}
                  className="rounded-sm border border-outline-variant bg-surface-container-low px-2.5 py-1.5 text-[12px] text-on-surface"
                >
                  <span className="font-mono font-medium text-secondary">
                    [{c.statement_key}: {c.statement_title} · chars {c.char_start}–{c.char_end}]
                  </span>{" "}
                  <span className="font-body italic">&ldquo;{c.excerpt}&rdquo;</span>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
