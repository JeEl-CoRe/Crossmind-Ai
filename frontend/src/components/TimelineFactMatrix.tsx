"use client";

import { CaseDetail } from "@/lib/api";

export function TimelineFactMatrix({ detail }: { detail: CaseDetail }) {
  const stmtMap = new Map(detail.statements.map((s) => [s.id, s]));

  return (
    <div className="space-y-4">
      {/* Chain of Custody Evidence Table */}
      <div className="rounded-sm border border-on-surface bg-surface-container-lowest p-gutter-md">
        <div className="mb-2 flex items-center justify-between border-b border-outline-variant pb-2">
          <span className="font-mono text-[12px] font-medium uppercase text-primary">
            Evidence Chain of Custody (SHA-256)
          </span>
          <span className="font-mono text-[12px] tabular-nums text-outline">
            {detail.statements.length} statements
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[12px]">
            <thead className="border-b border-outline-variant font-mono text-[11px] uppercase text-outline">
              <tr>
                <th className="py-1.5 pr-3">Key</th>
                <th className="py-1.5 pr-3">Document</th>
                <th className="py-1.5 pr-3">Type</th>
                <th className="py-1.5 pr-3">Author</th>
                <th className="py-1.5">SHA-256 Digest</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-outline-variant/60 font-body text-on-surface">
              {detail.statements.map((s) => (
                <tr key={s.id}>
                  <td className="py-2 pr-3 font-mono font-medium text-primary">{s.statement_key}</td>
                  <td className="py-2 pr-3 font-semibold">{s.title}</td>
                  <td className="py-2 pr-3 font-mono text-[11px] text-outline">{s.doc_type}</td>
                  <td className="py-2 pr-3">{s.author}</td>
                  <td className="py-2 font-mono text-[11px] text-primary" title={s.file_sha256}>
                    {s.file_sha256.slice(0, 20)}...
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Extracted Atomic Facts Matrix */}
      <div className="rounded-sm border border-on-surface bg-surface-container-lowest p-gutter-md">
        <div className="mb-2 flex items-center justify-between border-b border-outline-variant pb-2">
          <span className="font-mono text-[12px] font-medium uppercase text-primary">
            Extracted Atomic Facts Matrix
          </span>
          <span className="font-mono text-[12px] tabular-nums text-outline">
            {detail.facts.length} facts
          </span>
        </div>
        {detail.facts.length === 0 ? (
          <p className="py-2 font-body text-[13px] text-outline">
            No facts extracted yet. Click <strong>Run Investigation</strong> above to extract DATE, LOCATION, QUANTITY, and SEQUENCE facts.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="border-b border-outline-variant font-mono text-[11px] uppercase text-outline">
                <tr>
                  <th className="py-1.5 pr-3">Stmt</th>
                  <th className="py-1.5 pr-3">Category</th>
                  <th className="py-1.5 pr-3">Entity</th>
                  <th className="py-1.5 pr-3">Value</th>
                  <th className="py-1.5">Verbatim Quote</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-outline-variant/60 font-body text-on-surface">
                {detail.facts.map((f) => {
                  const st = stmtMap.get(f.statement_id);
                  return (
                    <tr key={f.id}>
                      <td className="py-2 pr-3 font-mono text-primary">{st?.statement_key || f.statement_id}</td>
                      <td className="py-2 pr-3">
                        <span className="rounded-sm border border-tertiary bg-tertiary-container px-1.5 py-0.5 font-mono text-[11px] font-medium text-on-tertiary-container">
                          {f.category}
                        </span>
                      </td>
                      <td className="py-2 pr-3 font-semibold">{f.entity}</td>
                      <td className="py-2 pr-3">{f.raw_value}</td>
                      <td className="py-2 italic text-outline">&ldquo;{f.exact_quote}&rdquo;</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
