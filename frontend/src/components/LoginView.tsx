"use client";

import { useState } from "react";
import { Lock, Shield } from "lucide-react";
import { api, UserProfile } from "@/lib/api";
import { AdvisoryBanner } from "./AdvisoryBanner";

interface Props {
  onSuccess: (token: string, user: UserProfile) => void;
}

const DEV_ACCOUNTS = [
  { label: "Detective (Badge #412)", user: "detective1", pass: "detective123" },
  { label: "Supervisor (Audit Access)", user: "supervisor1", pass: "supervisor123" },
  { label: "Internal Auditor", user: "auditor1", pass: "auditor123" },
];

export function LoginView({ onSuccess }: Props) {
  const [username, setUsername] = useState("detective1");
  const [password, setPassword] = useState("detective123");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await api.login(username.trim(), password);
      onSuccess(res.access_token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-950">
      <AdvisoryBanner />
      <div className="flex flex-1 items-center justify-center p-6">
        <div className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-900/90 p-7 shadow-2xl">
          <div className="mb-6 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-sky-500/15 ring-1 ring-sky-400/30">
              <Shield className="h-6 w-6 text-sky-400" />
            </div>
            <div>
              <h1 className="text-lg font-semibold text-slate-100">Contradiction Hunter</h1>
              <p className="text-xs text-slate-400">FOR07 · Self-Hosted Forensic Workbench</p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Username</label>
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
                required
              />
            </div>

            {error && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-sky-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-sky-500 disabled:opacity-50"
            >
              <Lock className="h-4 w-4" />
              {loading ? "Signing in..." : "Sign In to Case Workbench"}
            </button>
          </form>

          <div className="mt-6 border-t border-slate-800 pt-4">
            <p className="mb-2 text-[11px] font-medium uppercase tracking-wider text-slate-400">
              Local Dev Accounts (RBAC Testing)
            </p>
            <div className="grid gap-1.5">
              {DEV_ACCOUNTS.map((acc) => (
                <button
                  key={acc.user}
                  type="button"
                  onClick={() => {
                    setUsername(acc.user);
                    setPassword(acc.pass);
                  }}
                  className="flex items-center justify-between rounded-md border border-slate-800 bg-slate-950/60 px-3 py-1.5 text-left text-xs text-slate-300 hover:border-sky-500/50 hover:text-sky-200"
                >
                  <span>{acc.label}</span>
                  <span className="font-mono text-[11px] text-slate-500">{acc.user}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
