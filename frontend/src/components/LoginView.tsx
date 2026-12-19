"use client";

import { useState } from "react";
import { api, UserProfile } from "@/lib/api";

interface Props {
  onSuccess: (token: string, user: UserProfile) => void;
}

const DEV_ACCOUNTS = [
  { label: "Det. R. Reyes (Detective · Badge #412)", user: "detective1", pass: "detective123" },
  { label: "Sgt. K. Holloway (Supervisor · Audit Access)", user: "supervisor1", pass: "supervisor123" },
  { label: "Internal Auditor (RBAC Audit Role)", user: "auditor1", pass: "auditor123" },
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
    <div className="flex min-h-screen flex-col bg-surface text-on-surface">
      <div className="relative flex flex-1 items-center justify-center overflow-hidden p-6">
        <img
          src="/images/detective_case_board_fullbleed.jpg"
          alt=""
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full select-none object-cover"
        />

        <div className="relative z-10 w-full max-w-md rounded-sm border border-on-surface bg-surface-container-low p-7 shadow-[4px_4px_0px_#1E1B17]">
          {/* Crimson push-pin */}
          <span
            className="absolute -top-1.5 left-1/2 h-3.5 w-3.5 -translate-x-1/2 rounded-full border border-on-surface bg-secondary shadow-[1px_1px_0px_#1E1B17]"
            aria-hidden="true"
          />

          <div className="mb-6 flex items-center gap-3 border-b border-outline-variant pb-4">
            <div className="flex h-10 w-10 items-center justify-center rounded-sm border border-on-surface bg-primary text-on-primary shadow-[2px_2px_0px_#1E1B17]">
              <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                shield
              </span>
            </div>
            <div>
              <h1 className="font-headline text-[20px] font-bold leading-tight text-on-surface">
                Crossmind AI
              </h1>
              <p className="font-mono text-[11px] uppercase tracking-wider text-outline">
                FOR07 · Forensic Command Hub
              </p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="mb-1 block font-mono text-[11px] uppercase tracking-wider text-outline">
                Username
              </label>
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-sm border border-on-surface bg-surface-container-lowest px-3 py-2 font-body text-[14px] text-on-surface outline-none focus:border-primary"
                required
              />
            </div>
            <div>
              <label className="mb-1 block font-mono text-[11px] uppercase tracking-wider text-outline">
                Password
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-sm border border-on-surface bg-surface-container-lowest px-3 py-2 font-body text-[14px] text-on-surface outline-none focus:border-primary"
                required
              />
            </div>

            {error && (
              <div className="rounded-sm border border-secondary bg-secondary-container px-3 py-2 font-body text-[13px] text-on-secondary-container">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-sm border border-on-surface bg-primary px-4 py-2.5 font-label text-[13px] font-semibold text-on-primary shadow-[3px_3px_0px_#1E1B17] transition-colors hover:bg-primary-container active:translate-x-[1px] active:translate-y-[1px] active:shadow-none disabled:opacity-50"
            >
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                lock
              </span>
              {loading ? "Authenticating..." : "Sign In to Crossmind AI"}
            </button>
          </form>

          <div className="mt-6 border-t border-outline-variant pt-4">
            <p className="mb-2 font-mono text-[11px] uppercase tracking-wider text-outline">
              Local Dev Accounts (RBAC)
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
                  className="flex items-center justify-between rounded-sm border border-outline-variant bg-surface-container-lowest px-3 py-1.5 text-left text-[12px] text-on-surface transition-colors hover:border-on-surface hover:bg-surface-container"
                >
                  <span className="font-body">{acc.label}</span>
                  <span className="font-mono text-[11px] text-primary">{acc.user}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
