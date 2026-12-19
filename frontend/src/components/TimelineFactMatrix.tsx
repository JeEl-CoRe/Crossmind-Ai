"use client";

import { FileCheck2, Hash } from "lucide-react";
import { CaseDetail } from "@/lib/api";

export function TimelineFactMatrix({ detail }: { detail: CaseDetail }) {
  const stmtMap = new Map(detail.statements.map((s) => [s.id, s]));

  return (
    <div className="space-y-6">
      {/* Chain of Custody Evidence Table */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-300">
          <Hash className="h-4 w-4" />
          Evidence Chain of Custody ({detail.statements.length} Statements)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Key</th>
                <th className="py-2 pr-3">Document</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Author</th>
                <th className="py-2">SHA-256 Digest</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70 text-slate-300">
              {detail.statements.map((s) => (
                <tr key={s.id}>
                  <td className="py-2.5 pr-3 font-mono font-semibold text-sky-300">{s.statement_key}</td>
                  <td className="py-2.5 pr-3 font-medium text-slate-200">{s.title}</td>
                  <td className="py-2.5 pr-3 font-mono text-[11px] text-slate-400">{s.doc_type}</td>
                  <td className="py-2.5 pr-3">{s.author}</td>
                  <td className="py-2.5 font-mono text-[11px] text-emerald-400/90" title={s.file_sha256}>
                    {s.file_sha256.slice(0, 20)}...
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Extracted Atomic Facts Matrix */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-300">
          <FileCheck2 className="h-4 w-4" />
          Extracted Atomic Facts ({detail.facts.length})
        </div>
        {detail.facts.length === 0 ? (
          <p className="text-xs text-slate-400">
            No facts extracted yet. Click <strong>Run Forensic Analysis</strong> to extract atomic DATE, LOCATION, QUANTITY, and SEQUENCE facts.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Stmt</th>
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Entity</th>
                  <th className="py-2 pr-3">Extracted Value</th>
                  <th className="py-2">Verbatim Source Quote</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-300">
                {detail.facts.map((f) => {
                  const st = stmtMap.get(f.statement_id);
                  return (
                    <tr key={f.id}>
                      <td className="py-2 pr-3 font-mono text-sky-300">{st?.statement_key || f.statement_id}</td>
                      <td className="py-2 pr-3">
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-amber-300">
                          {f.category}
                        </span>
                      </td>
                      <td className="py-2 pr-3 font-medium text-slate-200">{f.entity}</td>
                      <td className="py-2 pr-3 text-slate-200">{f.raw_value}</td>
                      <td className="py-2 italic text-slate-400">&ldquo;{f.exact_quote}&rdquo;</td>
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
