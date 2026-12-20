"use client";

import { useState } from "react";
import { api, UserProfile, UserRole } from "@/lib/api";

interface Props {
  onSuccess: (token: string, user: UserProfile) => void;
}

const DEV_ACCOUNTS = [
  { label: "Det. R. Reyes (Detective · Badge #412)", user: "detective1", pass: "detective123" },
  { label: "Sgt. K. Holloway (Supervisor · Audit Access)", user: "supervisor1", pass: "supervisor123" },
  { label: "Internal Auditor (Read-Only + Audit)", user: "auditor1", pass: "auditor123" },
];

const ROLE_CARDS: { value: Exclude<UserRole, "admin">; title: string; summary: string; badge: string }[] = [
  {
    value: "detective",
    title: "Detective",
    badge: "CASEWORK",
    summary: "Create cases, upload statements, run investigations, review flags & export briefs.",
  },
  {
    value: "supervisor",
    title: "Supervisor",
    badge: "CASEWORK + AUDIT",
    summary: "Full detective permissions plus access to the immutable Forensic Audit Trail.",
  },
  {
    value: "auditor",
    title: "Auditor",
    badge: "READ-ONLY + AUDIT",
    summary: "Inspect cases, discrepancies, court-safe briefs, and full Forensic Audit Trail.",
  },
];

export function LoginView({ onSuccess }: Props) {
  const [authMode, setAuthMode] = useState<"signin" | "register">("signin");

  // Shared fields
  const [username, setUsername] = useState("detective1");
  const [password, setPassword] = useState("detective123");

  // Register-only fields
  const [fullName, setFullName] = useState("");
  const [badgeNumber, setBadgeNumber] = useState("");
  const [department, setDepartment] = useState("Forensics Division");
  const [role, setRole] = useState<UserRole>("detective");

  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  function switchMode(next: "signin" | "register") {
    setAuthMode(next);
    setError(null);
    if (next === "register" && username === "detective1") {
      setUsername("");
      setPassword("");
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (authMode === "signin") {
        const res = await api.login(username.trim(), password);
        onSuccess(res.access_token, res.user);
      } else {
        const res = await api.register({
          username: username.trim(),
          password,
          full_name: fullName.trim(),
          role,
          badge_number: badgeNumber.trim(),
          department: department.trim(),
        });
        onSuccess(res.access_token, res.user);
      }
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

        <div className="relative z-10 w-full max-w-lg rounded-sm border border-on-surface bg-surface-container-low p-7 shadow-[4px_4px_0px_#1E1B17]">
          {/* Crimson push-pin */}
          <span
            className="absolute -top-1.5 left-1/2 h-3.5 w-3.5 -translate-x-1/2 rounded-full border border-on-surface bg-secondary shadow-[1px_1px_0px_#1E1B17]"
            aria-hidden="true"
          />

          {/* Brand Header */}
          <div className="mb-5 flex items-center justify-between gap-3 border-b border-outline-variant pb-4">
            <div className="flex items-center gap-3">
              <div className="h-11 w-11 shrink-0 overflow-hidden rounded-sm border border-on-surface bg-on-surface shadow-[2px_2px_0px_#1E1B17]">
                <img
                  src="/images/crossmind-logo.jpg"
                  alt="Crossmind AI"
                  className="h-full w-full object-cover"
                />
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

            {/* Mode Toggle: Sign In | Create Account */}
            <div className="inline-flex rounded-sm border border-on-surface bg-surface-container-high p-0.5 shadow-[2px_2px_0px_#1E1B17]">
              <button
                type="button"
                onClick={() => switchMode("signin")}
                className={`rounded-sm px-2.5 py-1 font-label text-[12px] font-semibold transition-colors ${
                  authMode === "signin"
                    ? "border border-on-surface bg-surface-container-lowest text-on-surface"
                    : "text-outline hover:text-on-surface"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => switchMode("register")}
                className={`rounded-sm px-2.5 py-1 font-label text-[12px] font-semibold transition-colors ${
                  authMode === "register"
                    ? "border border-on-surface bg-primary text-on-primary"
                    : "text-outline hover:text-on-surface"
                }`}
              >
                Create Account
              </button>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {authMode === "register" && (
              <>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block font-mono text-[11px] uppercase tracking-wider text-outline">
                      Full Name *
                    </label>
                    <input
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Det. A. Vance"
                      className="w-full rounded-sm border border-on-surface bg-surface-container-lowest px-3 py-2 font-body text-[14px] text-on-surface outline-none focus:border-primary"
                      required
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-mono text-[11px] uppercase tracking-wider text-outline">
                      Badge / Officer ID
                    </label>
                    <input
                      value={badgeNumber}
                      onChange={(e) => setBadgeNumber(e.target.value)}
                      placeholder="BADGE-509 (optional)"
                      className="w-full rounded-sm border border-on-surface bg-surface-container-lowest px-3 py-2 font-mono text-[13px] text-on-surface outline-none focus:border-primary"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 block font-mono text-[11px] uppercase tracking-wider text-outline">
                    Department / Unit
                  </label>
                  <input
                    value={department}
                    onChange={(e) => setDepartment(e.target.value)}
                    placeholder="Forensics Division"
                    className="w-full rounded-sm border border-on-surface bg-surface-container-lowest px-3 py-2 font-body text-[13px] text-on-surface outline-none focus:border-primary"
                  />
                </div>
              </>
            )}

            <div className={authMode === "register" ? "grid gap-3 sm:grid-cols-2" : "space-y-3.5"}>
              <div>
                <label className="mb-1 block font-mono text-[11px] uppercase tracking-wider text-outline">
                  Username *
                </label>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="detective_vance"
                  className="w-full rounded-sm border border-on-surface bg-surface-container-lowest px-3 py-2 font-body text-[14px] text-on-surface outline-none focus:border-primary"
                  required
                />
              </div>
              <div>
                <label className="mb-1 block font-mono text-[11px] uppercase tracking-wider text-outline">
                  Password *
                </label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={authMode === "register" ? "Min 6 characters" : "Enter password"}
                  minLength={authMode === "register" ? 6 : 1}
                  className="w-full rounded-sm border border-on-surface bg-surface-container-lowest px-3 py-2 font-body text-[14px] text-on-surface outline-none focus:border-primary"
                  required
                />
              </div>
            </div>

            {authMode === "register" && (
              <div>
                <label className="mb-1.5 block font-mono text-[11px] uppercase tracking-wider text-outline">
                  Assign Account Role (Enforced on Every Sign-In) *
                </label>
                <div className="grid grid-cols-1 gap-2">
                  {ROLE_CARDS.map((card) => {
                    const selected = role === card.value;
                    return (
                      <button
                        key={card.value}
                        type="button"
                        onClick={() => setRole(card.value)}
                        className={`flex flex-col gap-1 rounded-sm border p-2.5 text-left transition-colors ${
                          selected
                            ? "border-primary bg-surface-variant shadow-[2px_2px_0px_#1E1B17]"
                            : "border-outline-variant bg-surface-container-lowest hover:border-on-surface"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-label text-[13px] font-semibold text-on-surface">
                            {card.title}
                          </span>
                          <span
                            className={`rounded-sm px-1.5 py-0.5 font-mono text-[10px] font-medium ${
                              selected
                                ? "bg-primary text-on-primary"
                                : "bg-surface-container text-outline"
                            }`}
                          >
                            {card.badge}
                          </span>
                        </div>
                        <p className="font-body text-[11px] leading-[15px] text-outline">
                          {card.summary}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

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
                {authMode === "signin" ? "lock" : "person_add"}
              </span>
              {loading
                ? authMode === "signin"
                  ? "Authenticating..."
                  : "Creating Account..."
                : authMode === "signin"
                  ? "Sign In to Crossmind AI"
                  : `Create ${role.charAt(0).toUpperCase() + role.slice(1)} Account`}
            </button>
          </form>

          {authMode === "signin" ? (
            <div className="mt-5 space-y-3 border-t border-outline-variant pt-4">
              <div className="flex items-center justify-between">
                <span className="font-body text-[12px] text-outline">New investigator or auditor?</span>
                <button
                  type="button"
                  onClick={() => switchMode("register")}
                  className="inline-flex items-center gap-1 rounded-sm border border-primary bg-surface-variant px-2.5 py-1 font-label text-[12px] font-semibold text-primary shadow-[2px_2px_0px_#1E1B17] hover:bg-primary hover:text-on-primary"
                >
                  <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                    person_add
                  </span>
                  Create Account
                </button>
              </div>

              <div>
                <p className="mb-2 font-mono text-[11px] uppercase tracking-wider text-outline">
                  Local Dev Accounts (Stored in Auth DB)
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
          ) : (
            <div className="mt-4 flex items-center justify-between border-t border-outline-variant pt-3 text-[12px]">
              <span className="font-body text-outline">Already have an account?</span>
              <button
                type="button"
                onClick={() => switchMode("signin")}
                className="font-label font-semibold text-primary underline hover:text-primary-container"
              >
                Back to Sign In
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
