"use client";

import { useEffect, useState } from "react";
import { ClipboardList, Lock } from "lucide-react";
import { api, ApiError, AuditEntry } from "@/lib/api";

export function AuditLogPanel({ token, caseId }: { token: string; caseId: number }) {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setForbidden(false);
    setError(null);
    api
      .auditLog(token, caseId)
      .then((data) => {
        if (active) setEntries(data);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 403) {
          setForbidden(true);
        } else {
          setError(err instanceof Error ? err.message : "Failed to load audit trail.");
        }
      });
    return () => {
      active = false;
    };
  }, [token, caseId]);

  if (forbidden) {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-amber-500/30 bg-amber-950/30 p-5 text-sm text-amber-200">
        <Lock className="h-5 w-5 shrink-0 text-amber-400" />
        <div>
          <p className="font-semibold">Supervisor / Auditor Role Required (RBAC Enforced)</p>
          <p className="text-xs text-amber-300/80">
            Immutable forensic audit trails are restricted to Supervisor, Auditor, and Admin accounts. Sign in as{" "}
            <code className="font-mono">supervisor1</code> or <code className="font-mono">auditor1</code> to inspect.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-300">
        <ClipboardList className="h-4 w-4" />
        Immutable Forensic Audit Trail ({entries.length} Events)
      </div>
      {error && <p className="text-xs text-rose-300">{error}</p>}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 text-slate-400">
            <tr>
              <th className="py-2 pr-3">Timestamp (UTC)</th>
              <th className="py-2 pr-3">Actor</th>
              <th className="py-2 pr-3">Action</th>
              <th className="py-2 pr-3">Target</th>
              <th className="py-2">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70 text-slate-300">
            {entries.map((e) => (
              <tr key={e.id}>
                <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">{e.created_at}</td>
                <td className="py-2 pr-3 font-semibold text-sky-300">{e.actor_id}</td>
                <td className="py-2 pr-3 font-mono text-[11px] text-amber-300">{e.action}</td>
                <td className="py-2 pr-3 font-mono text-[11px]">
                  {e.target_type}:{e.target_id}
                </td>
                <td className="py-2 font-mono text-[11px] text-slate-400">{JSON.stringify(e.details)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
