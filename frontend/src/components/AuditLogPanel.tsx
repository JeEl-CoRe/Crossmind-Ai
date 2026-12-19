"use client";

import { useEffect, useState } from "react";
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
      <div className="flex items-start gap-3 rounded-sm border border-secondary bg-secondary-container p-gutter-md text-on-secondary-container">
        <span className="material-symbols-outlined text-[20px] shrink-0" aria-hidden="true">
          lock
        </span>
        <div>
          <p className="font-label text-[13px] font-semibold">
            Supervisor / Auditor Role Required (RBAC Enforced)
          </p>
          <p className="mt-0.5 font-body text-[12px]">
            Immutable forensic audit trails are restricted to Supervisor, Auditor, and Admin accounts. Sign in as{" "}
            <code className="font-mono font-medium">supervisor1</code> or{" "}
            <code className="font-mono font-medium">auditor1</code> to inspect.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-sm border border-on-surface bg-surface-container-lowest p-gutter-md">
      <div className="mb-2 flex items-center justify-between border-b border-outline-variant pb-2">
        <span className="font-mono text-[12px] font-medium uppercase text-primary">
          Immutable Forensic Audit Trail
        </span>
        <span className="font-mono text-[12px] tabular-nums text-outline">{entries.length} events</span>
      </div>
      {error && <p className="mb-2 font-body text-[12px] text-secondary">{error}</p>}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-[12px]">
          <thead className="border-b border-outline-variant font-mono text-[11px] uppercase text-outline">
            <tr>
              <th className="py-1.5 pr-3">Timestamp (UTC)</th>
              <th className="py-1.5 pr-3">Actor</th>
              <th className="py-1.5 pr-3">Action</th>
              <th className="py-1.5 pr-3">Target</th>
              <th className="py-1.5">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-outline-variant/60 font-body text-on-surface">
            {entries.map((e) => (
              <tr key={e.id}>
                <td className="py-2 pr-3 font-mono text-[11px] text-outline">{e.created_at}</td>
                <td className="py-2 pr-3 font-mono font-medium text-primary">{e.actor_id}</td>
                <td className="py-2 pr-3 font-mono text-[11px] text-tertiary">{e.action}</td>
                <td className="py-2 pr-3 font-mono text-[11px]">
                  {e.target_type}:{e.target_id}
                </td>
                <td className="py-2 font-mono text-[11px] text-outline">{JSON.stringify(e.details)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
