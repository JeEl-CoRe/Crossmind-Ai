"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api,
  CaseDetail,
  CaseSummary,
  DiscrepancyFlag,
  ReviewStatus,
  UserProfile,
} from "@/lib/api";
import { AuditLogPanel } from "@/components/AuditLogPanel";
import { InvestigationScanner } from "@/components/InvestigationScanner";
import { LoginView } from "@/components/LoginView";
import { ChatTurn, RagChatPanel } from "@/components/RagChatPanel";
import { SideBySideViewer } from "@/components/SideBySideViewer";
import { TimelineFactMatrix } from "@/components/TimelineFactMatrix";

const DEMO_CASES = [
  { slug: "case_01_harbor_warehouse", label: "Demo 1: Harbor Warehouse" },
  { slug: "case_02_express_freight", label: "Demo 2: Express Freight" },
  { slug: "case_03_evidence_locker", label: "Demo 3: Evidence Locker" },
];

type ModeKey = "rag" | "discrepancies" | "matrix" | "audit";

function getInitials(fullName: string): string {
  const parts = fullName
    .replace(/^(Det\.|Sgt\.|Officer|Cpl\.)\s*/i, "")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "DH";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function getShortDetectiveName(fullName: string): string {
  const cleaned = fullName.trim();
  const tokens = cleaned.split(/\s+/);
  if (tokens.length >= 3 && /^(Det\.|Sgt\.|Officer|Cpl\.)$/i.test(tokens[0])) {
    return `${tokens[0]} ${tokens[tokens.length - 1]}`;
  }
  return cleaned;
}

export default function HomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [flags, setFlags] = useState<DiscrepancyFlag[]>([]);
  const [mode, setMode] = useState<ModeKey>("discrepancies");

  // Search / filters
  const [showCaseSearch, setShowCaseSearch] = useState(false);
  const [caseSearch, setCaseSearch] = useState("");
  const [showDemoDrawer, setShowDemoDrawer] = useState(false);
  const [catFilter, setCatFilter] = useState<string>("ALL");
  const [reviewFilter, setReviewFilter] = useState<string>("ALL");

  // Centered RAG Query bar
  const [ragQuery, setRagQuery] = useState("");
  const [chatTurns, setChatTurns] = useState<ChatTurn[]>([]);
  const [chatLoading, setChatLoading] = useState(false);

  // Status & errors
  const [analyzing, setAnalyzing] = useState(false);
  const [busyMsg, setBusyMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // New Investigation form
  const [showCreateCase, setShowCreateCase] = useState(false);
  const [newCaseNum, setNewCaseNum] = useState("");
  const [newCaseTitle, setNewCaseTitle] = useState("");

  // Upload statement card
  const [showUpload, setShowUpload] = useState(false);
  const [stmtTitle, setStmtTitle] = useState("");
  const [stmtAuthor, setStmtAuthor] = useState("");
  const [stmtDocType, setStmtDocType] = useState("WITNESS_STATEMENT");
  const [stmtText, setStmtText] = useState("");
  const [stmtFile, setStmtFile] = useState<File | null>(null);

  const refreshCases = useCallback(async (tok: string) => {
    const list = await api.listCases(tok);
    setCases(list);
    return list;
  }, []);

  const refreshCaseDetail = useCallback(async (tok: string, cid: number) => {
    const [d, f] = await Promise.all([api.getCase(tok, cid), api.listFlags(tok, cid)]);
    setDetail(d);
    setFlags(f.flags);
  }, []);

  useEffect(() => {
    if (!token) return;
    refreshCases(token)
      .then((list) => {
        if (list.length > 0 && selectedId === null) {
          setSelectedId(list[0].id);
        }
      })
      .catch((err) => setErrorMsg(err instanceof Error ? err.message : "Failed to load cases."));
  }, [token, refreshCases, selectedId]);

  useEffect(() => {
    if (!token || selectedId === null) return;
    setChatTurns([]);
    refreshCaseDetail(token, selectedId).catch((err) =>
      setErrorMsg(err instanceof Error ? err.message : "Failed to load case."),
    );
  }, [token, selectedId, refreshCaseDetail]);

  if (!token || !user) {
    return (
      <LoginView
        onSuccess={(tok, usr) => {
          setToken(tok);
          setUser(usr);
        }}
      />
    );
  }

  async function handleLoadDemo(slug: string) {
    if (!token) return;
    setBusyMsg(`Loading ${slug}...`);
    setErrorMsg(null);
    try {
      const created = await api.loadDemo(token, slug);
      await refreshCases(token);
      setSelectedId(created.id);
      await refreshCaseDetail(token, created.id);
      setShowDemoDrawer(false);
      setMode("discrepancies");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not load demo case.");
    } finally {
      setBusyMsg(null);
    }
  }

  async function handleCreateCase(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setBusyMsg("Creating investigation...");
    setErrorMsg(null);
    try {
      const c = await api.createCase(token, {
        case_number: newCaseNum.trim(),
        title: newCaseTitle.trim(),
        summary: "",
      });
      await refreshCases(token);
      setSelectedId(c.id);
      setShowCreateCase(false);
      setNewCaseNum("");
      setNewCaseTitle("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not create case.");
    } finally {
      setBusyMsg(null);
    }
  }

  async function handleUploadStatement(e: React.FormEvent) {
    e.preventDefault();
    if (!token || selectedId === null) return;
    setBusyMsg("Ingesting statement & computing SHA-256 digest...");
    setErrorMsg(null);
    try {
      const fd = new FormData();
      fd.append("title", stmtTitle.trim() || "Uploaded Statement");
      fd.append("author", stmtAuthor.trim() || "Unknown");
      fd.append("doc_type", stmtDocType);
      if (stmtFile) {
        fd.append("file", stmtFile);
      } else {
        fd.append("raw_text", stmtText);
      }
      await api.uploadStatement(token, selectedId, fd);
      await refreshCaseDetail(token, selectedId);
      await refreshCases(token);
      setShowUpload(false);
      setStmtTitle("");
      setStmtAuthor("");
      setStmtText("");
      setStmtFile(null);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Statement upload failed.");
    } finally {
      setBusyMsg(null);
    }
  }

  async function handleAnalyze() {
    if (!token || selectedId === null) {
      setErrorMsg("Select or load a case file first.");
      return;
    }
    setAnalyzing(true);
    setMode("discrepancies");
    setErrorMsg(null);
    try {
      await api.analyzeCase(token, selectedId);
      await refreshCaseDetail(token, selectedId);
      await refreshCases(token);
      setMode("discrepancies");
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Investigation failed. Verify the local MLX/Ollama server is running on port 8080.",
      );
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleSubmitRagQuery(e: React.FormEvent) {
    e.preventDefault();
    const q = ragQuery.trim();
    if (!token || selectedId === null || !q) return;
    setMode("rag");
    setChatLoading(true);
    setErrorMsg(null);
    try {
      const res = await api.chat(token, selectedId, q);
      setChatTurns((prev) => [{ question: q, answer: res.answer, citations: res.citations }, ...prev]);
      setRagQuery("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Grounded RAG query failed.");
    } finally {
      setChatLoading(false);
    }
  }

  async function handleSaveReview(
    flagId: number,
    reviewStatus: Exclude<ReviewStatus, "unreviewed">,
    notes: string,
  ) {
    if (!token || selectedId === null) return;
    await api.reviewFlag(token, selectedId, flagId, reviewStatus, notes);
    await refreshCaseDetail(token, selectedId);
  }

  async function handleExportBrief() {
    if (!token || selectedId === null || !detail) return;
    setErrorMsg(null);
    try {
      const md = await api.exportBriefMarkdown(token, selectedId, false);
      const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${detail.case_number}_discrepancy_brief.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Brief export failed.");
    }
  }

  const visibleCases = cases.filter((c) => {
    if (!caseSearch.trim()) return true;
    const q = caseSearch.toLowerCase();
    return c.case_number.toLowerCase().includes(q) || c.title.toLowerCase().includes(q);
  });

  const filteredFlags = flags.filter((f) => {
    if (catFilter !== "ALL" && f.category !== catFilter) return false;
    if (reviewFilter !== "ALL" && f.review_status !== reviewFilter) return false;
    return true;
  });

  const activeCaseSummary = cases.find((c) => c.id === selectedId);
  const canWrite = user.role !== "auditor";
  const canViewAudit = user.role === "supervisor" || user.role === "auditor" || user.role === "admin";
  const statusBannerText = analyzing
    ? "INVESTIGATION IN PROGRESS · SCANNING EVIDENCE"
    : mode === "discrepancies"
      ? `INVESTIGATION FINDINGS · ${flags.length} FLAG${flags.length === 1 ? "" : "S"}`
      : mode === "rag"
        ? `CONVERSATIONS · ${chatTurns.length} TURN${chatTurns.length === 1 ? "" : "S"}`
        : mode === "matrix"
          ? `EVIDENCE & FACT MATRIX · ${detail?.facts.length ?? 0} FACTS`
          : "IMMUTABLE FORENSIC AUDIT TRAIL";

  return (
    <div className="flex min-h-screen flex-col bg-surface text-on-surface lg:h-screen lg:overflow-hidden">
      <div className="grid min-h-0 flex-1 grid-cols-1 items-stretch lg:grid-cols-[260px_minmax(0,1fr)]">
        {/* Left Sidebar (Forensic Broadsheet Navigation + Case Files Rail) */}
        <aside className="flex flex-col justify-between gap-gutter-xl border-b border-on-surface bg-surface-container-low p-gutter-lg lg:overflow-y-auto lg:border-b-0 lg:border-r">
          <div className="flex flex-col gap-gutter-lg">
            {/* Brand Header & Search Icon */}
            <div className="flex items-center justify-between gap-gutter-sm">
              <div className="flex items-center gap-gutter-sm">
                <div className="h-9 w-9 shrink-0 overflow-hidden rounded-sm border border-on-surface bg-on-surface shadow-[2px_2px_0px_#1E1B17]">
                  <img
                    src="/images/crossmind-logo.jpg"
                    alt="Crossmind AI"
                    className="h-full w-full object-cover"
                  />
                </div>
                <span className="font-headline text-[16px] font-semibold leading-[22px] tracking-[-0.1px] text-on-surface">
                  Crossmind AI
                </span>
              </div>
              <button
                type="button"
                onClick={() => setShowCaseSearch((v) => !v)}
                aria-label="Search case files"
                title="Search case files"
                className="rounded-sm p-gutter-xs text-outline transition-colors hover:text-on-surface"
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  search
                </span>
              </button>
            </div>

            {showCaseSearch && (
              <input
                value={caseSearch}
                onChange={(e) => setCaseSearch(e.target.value)}
                placeholder="Filter case # or title..."
                className="w-full rounded-sm border border-on-surface bg-surface-container-lowest px-2.5 py-1.5 font-body text-[12px] text-on-surface outline-none focus:border-primary"
              />
            )}

            {/* + New Investigation */}
            {canWrite ? (
              <button
                type="button"
                onClick={() => setShowCreateCase((v) => !v)}
                className="inline-flex w-full items-center gap-gutter-sm rounded-sm border border-on-surface bg-surface-container-lowest px-gutter-md py-gutter-sm text-on-surface shadow-[2px_2px_0px_#1E1B17] transition-colors hover:bg-surface-container"
              >
                <span className="material-symbols-outlined text-[18px] text-primary" aria-hidden="true">
                  edit_square
                </span>
                <span className="font-label text-[13px] font-semibold">New Investigation</span>
              </button>
            ) : (
              <div className="rounded-sm border border-tertiary bg-tertiary-container px-gutter-sm py-gutter-xs font-mono text-[11px] text-on-tertiary-container">
                AUDITOR MODE · READ-ONLY + AUDIT
              </div>
            )}

            {showCreateCase && (
              <form
                onSubmit={handleCreateCase}
                className="space-y-2 rounded-sm border border-on-surface bg-surface-container-lowest p-gutter-sm shadow-[2px_2px_0px_#1E1B17]"
              >
                <input
                  value={newCaseNum}
                  onChange={(e) => setNewCaseNum(e.target.value)}
                  placeholder="Case # (e.g. CASE-2025-04)"
                  className="w-full rounded-sm border border-outline-variant bg-surface px-2 py-1 font-mono text-[12px] text-on-surface outline-none focus:border-primary"
                  required
                />
                <input
                  value={newCaseTitle}
                  onChange={(e) => setNewCaseTitle(e.target.value)}
                  placeholder="Investigation title"
                  className="w-full rounded-sm border border-outline-variant bg-surface px-2 py-1 font-body text-[12px] text-on-surface outline-none focus:border-primary"
                  required
                />
                <button
                  type="submit"
                  className="w-full rounded-sm border border-on-surface bg-primary py-1 font-label text-[12px] font-semibold text-on-primary"
                >
                  Create Case File
                </button>
              </form>
            )}

            {/* Primary Forensic Views Nav */}
            <nav
              aria-label="Forensic workspace sections"
              className="flex flex-col gap-gutter-xs border-b border-outline-variant pb-gutter-md"
            >
              <button
                type="button"
                onClick={() => setMode("discrepancies")}
                className={`flex items-center gap-gutter-sm rounded-sm px-gutter-sm py-gutter-xs text-left transition-colors ${
                  mode === "discrepancies"
                    ? "border border-primary bg-surface-variant text-on-surface-variant font-label text-[12px] font-semibold"
                    : "border border-transparent text-on-surface hover:bg-surface-container font-body text-[13px]"
                }`}
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  compare_arrows
                </span>
                <span>Discrepancy Hunter</span>
              </button>

              <button
                type="button"
                onClick={() => setMode("matrix")}
                className={`flex items-center gap-gutter-sm rounded-sm px-gutter-sm py-gutter-xs text-left transition-colors ${
                  mode === "matrix"
                    ? "border border-primary bg-surface-variant text-on-surface-variant font-label text-[12px] font-semibold"
                    : "border border-transparent text-on-surface hover:bg-surface-container font-body text-[13px]"
                }`}
              >
                <span
                  className={`material-symbols-outlined text-[18px] ${
                    mode === "matrix" ? "" : "text-outline"
                  }`}
                  aria-hidden="true"
                >
                  fact_check
                </span>
                <span>Evidence &amp; Fact Matrix</span>
              </button>

              <button
                type="button"
                onClick={() => setMode("audit")}
                className={`flex items-center justify-between gap-gutter-sm rounded-sm px-gutter-sm py-gutter-xs text-left transition-colors ${
                  mode === "audit"
                    ? "border border-primary bg-surface-variant text-on-surface-variant font-label text-[12px] font-semibold"
                    : "border border-transparent text-on-surface hover:bg-surface-container font-body text-[13px]"
                }`}
              >
                <span className="flex items-center gap-gutter-sm">
                  <span
                    className={`material-symbols-outlined text-[18px] ${
                      mode === "audit" ? "" : "text-outline"
                    }`}
                    aria-hidden="true"
                  >
                    verified_user
                  </span>
                  <span>Forensic Audit Trail</span>
                </span>
                {!canViewAudit && (
                  <span className="material-symbols-outlined text-[14px] text-outline" aria-hidden="true">
                    lock
                  </span>
                )}
              </button>

              <button
                type="button"
                onClick={() => setShowDemoDrawer((v) => !v)}
                className={`flex items-center justify-between gap-gutter-sm rounded-sm px-gutter-sm py-gutter-xs text-left transition-colors ${
                  showDemoDrawer
                    ? "border border-primary bg-surface-variant text-on-surface-variant font-label text-[12px] font-semibold"
                    : "border border-transparent text-on-surface hover:bg-surface-container font-body text-[13px]"
                }`}
              >
                <span className="flex items-center gap-gutter-sm">
                  <span
                    className={`material-symbols-outlined text-[18px] ${
                      showDemoDrawer ? "" : "text-outline"
                    }`}
                    aria-hidden="true"
                  >
                    folder_open
                  </span>
                  <span>Police Demo Cases</span>
                </span>
                <span className="font-mono text-[11px] text-outline">3</span>
              </button>

              {showDemoDrawer && (
                <div className="mt-1 flex flex-col gap-1 rounded-sm border border-outline-variant bg-surface-container p-1.5">
                  {DEMO_CASES.map((d) => (
                    <button
                      key={d.slug}
                      type="button"
                      onClick={() => handleLoadDemo(d.slug)}
                      className="rounded-sm border border-transparent bg-surface-container-lowest px-2 py-1.5 text-left font-body text-[12px] text-on-surface transition-colors hover:border-on-surface hover:bg-surface-variant"
                    >
                      {d.label}
                    </button>
                  ))}
                </div>
              )}
            </nav>

            {/* Case Files Rail */}
            <div className="flex flex-col gap-gutter-xs">
              <div className="flex items-center justify-between px-gutter-xs pb-gutter-xs">
                <span className="font-mono text-[12px] uppercase text-outline">Case Files</span>
                <span className="font-mono text-[12px] tabular-nums text-outline">
                  {visibleCases.length}
                </span>
              </div>

              {visibleCases.length === 0 && (
                <div className="rounded-sm border border-dashed border-outline-variant p-2.5 text-[12px] text-outline">
                  No cases loaded yet. Click <strong>Police Demo Cases</strong> above to load a fictional case file.
                </div>
              )}

              <div className="flex max-h-[340px] flex-col gap-gutter-xs overflow-y-auto pr-0.5">
                {visibleCases.map((c) => {
                  const isActive = selectedId === c.id;
                  return (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => setSelectedId(c.id)}
                      className={`flex flex-col gap-gutter-xs rounded-sm px-gutter-sm py-gutter-sm text-left transition-colors ${
                        isActive
                          ? "border border-on-surface bg-surface-container-lowest shadow-[2px_2px_0px_#1E1B17]"
                          : "border border-transparent hover:border-outline-variant hover:bg-surface-container"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-gutter-xs">
                        <span
                          className={`font-mono text-[12px] ${
                            isActive ? "font-medium text-primary" : "text-outline"
                          }`}
                        >
                          {c.case_number}
                        </span>
                        <span
                          className={`font-mono text-[12px] tabular-nums ${
                            isActive && c.flag_count > 0 ? "text-secondary" : "text-outline"
                          }`}
                        >
                          {c.flag_count} flags
                        </span>
                      </div>
                      <span
                        className={`text-balance text-on-surface ${
                          isActive
                            ? "font-label text-[12px] font-semibold"
                            : "font-body text-[13px]"
                        }`}
                      >
                        {c.title}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Bottom User Profile */}
          <div className="flex items-center justify-between gap-gutter-sm border-t border-outline-variant pt-gutter-md">
            <div className="flex items-center gap-gutter-sm">
              <div className="flex h-8 w-8 items-center justify-center rounded-full border border-on-surface bg-primary font-mono text-[12px] text-on-primary">
                {getInitials(user.full_name)}
              </div>
              <div>
                <div className="font-label text-[12px] font-semibold text-on-surface">
                  {user.full_name}
                </div>
                <div className="font-mono text-[11px] tabular-nums text-outline">
                  {user.badge_number} · {user.role.toUpperCase()}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setMode("audit")}
              aria-label="Forensic audit settings"
              title="Forensic Audit Trail"
              className="rounded-sm p-gutter-xs text-outline hover:text-on-surface"
            >
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                settings
              </span>
            </button>
          </div>
        </aside>

        {/* Right Main Stage (Detective Corkboard + Centered Broadsheet Command Hub) */}
        <div className="relative flex min-h-0 min-w-0 flex-col overflow-hidden">
          <img
            src="/images/detective_case_board_fullbleed.jpg"
            alt=""
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 h-full w-full select-none object-cover object-center"
          />

          {/* Top Utility Bar */}
          <header className="relative z-10 flex flex-wrap items-center justify-between gap-gutter-md border-b border-on-surface bg-surface-container-low px-gutter-xl py-gutter-md">
            <div className="flex flex-wrap items-center gap-gutter-sm">
              {detail && (
                <>
                  <span className="rounded-sm border border-on-surface bg-surface-container-lowest px-2 py-0.5 font-mono text-[12px] font-medium text-primary">
                    {detail.case_number}
                  </span>
                  <span className="font-label text-[13px] font-semibold text-on-surface">
                    {detail.title}
                  </span>
                  <span className="font-mono text-[11px] text-outline">
                    {detail.statements.length} docs · {flags.length} flags
                  </span>
                </>
              )}
            </div>

            <div className="flex items-center gap-gutter-sm">
              <button
                type="button"
                disabled={!detail}
                onClick={handleExportBrief}
                title="Exports detective-reviewed flags with SHA-256 chain of custody and legal disclaimer"
                className="inline-flex items-center gap-gutter-xs rounded-sm border border-primary bg-surface-container-high px-gutter-md py-gutter-xs text-primary shadow-[2px_2px_0px_#1E1B17] transition-colors hover:bg-surface-variant disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  description
                </span>
                <span className="font-label text-[12px] font-semibold">Export Court-Safe Brief</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setToken(null);
                  setUser(null);
                  setSelectedId(null);
                  setDetail(null);
                  setFlags([]);
                  setChatTurns([]);
                }}
                className="inline-flex items-center gap-gutter-xs rounded-sm border border-on-surface bg-surface-container-high px-gutter-md py-gutter-xs text-on-surface shadow-[2px_2px_0px_#1E1B17] transition-colors hover:bg-surface-container-highest"
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  logout
                </span>
                <span className="font-label text-[12px] font-semibold">Sign Out</span>
              </button>
            </div>
          </header>

          {/* Centered Main Stage */}
          <main className="relative z-10 flex min-h-0 flex-1 flex-col items-center overflow-y-auto px-gutter-lg py-section lg:px-gutter-xl">
            <div className="my-auto flex w-full max-w-[1220px] flex-col items-center gap-gutter-lg">
              {/* Greeting Headline Pinned to Board */}
              <div className="relative flex flex-col items-center gap-gutter-sm text-center">
                <span
                  className="z-20 -mb-2 h-3 w-3 rounded-full border border-on-surface bg-secondary shadow-[1px_1px_0px_#1E1B17]"
                  aria-hidden="true"
                />
                <h1 className="rounded-sm border border-on-surface bg-surface-container-high px-gutter-xl py-gutter-md font-display text-[28px] font-bold leading-[34px] tracking-[-0.5px] text-on-surface text-balance shadow-[3px_3px_0px_#1E1B17] md:text-[36px] md:leading-[40px] md:tracking-[-0.75px]">
                  Whose story breaks first, {getShortDetectiveName(user.full_name)}
                </h1>
              </div>

              {/* Centered Search / Prompt Bar Pinned to Board */}
              <form
                onSubmit={handleSubmitRagQuery}
                className="relative flex w-full max-w-4xl flex-col gap-gutter-md rounded-sm border border-on-surface bg-surface-container-high p-gutter-md shadow-[3px_3px_0px_#1E1B17]"
              >
                <span
                  className="absolute -top-1.5 left-6 h-3 w-3 rounded-full border border-on-surface bg-secondary shadow-[1px_1px_0px_#1E1B17]"
                  aria-hidden="true"
                />
                <span
                  className="absolute -top-1.5 right-6 h-3 w-3 rounded-full border border-on-surface bg-secondary shadow-[1px_1px_0px_#1E1B17]"
                  aria-hidden="true"
                />
                <div className="flex items-center gap-gutter-sm">
                  <button
                    type="button"
                    onClick={() => canWrite && setShowUpload((v) => !v)}
                    disabled={!canWrite}
                    aria-label="Add statement"
                    title={canWrite ? "Add Statement (TXT / MD / PDF / DOCX or paste)" : "Read-only Auditor role cannot upload statements"}
                    className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-on-surface bg-surface-container-highest text-on-surface transition-colors hover:bg-surface-dim disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                      add
                    </span>
                  </button>
                  <input
                    id="rag-query-input"
                    type="text"
                    value={ragQuery}
                    onChange={(e) => setRagQuery(e.target.value)}
                    placeholder="Ask Crossmind AI across case statements, or click + to add testimony..."
                    className="flex-1 border-none bg-transparent px-gutter-sm py-gutter-xs font-body text-[15px] leading-[24px] text-on-surface placeholder:text-outline focus:outline-none focus:ring-0"
                  />
                  <button
                    type="submit"
                    disabled={!detail || chatLoading}
                    aria-label="Submit forensic query"
                    className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm bg-on-surface text-surface transition-colors hover:bg-primary disabled:opacity-50"
                  >
                    <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                      arrow_upward
                    </span>
                  </button>
                </div>
              </form>

              {/* Action Row Right Under Search: Run Investigation + Mode Chips */}
              <div className="flex flex-wrap items-center justify-center gap-gutter-md">
                <button
                  type="button"
                  onClick={handleAnalyze}
                  disabled={!detail || !canWrite || analyzing || Boolean(busyMsg)}
                  title={canWrite ? "Run Crossmind AI 5-node investigation" : "Read-only Auditor role cannot run new analyses"}
                  className="inline-flex items-center justify-center gap-gutter-sm rounded-sm border border-on-surface bg-primary px-gutter-lg py-gutter-sm text-on-primary shadow-[3px_3px_0px_#1E1B17] transition-colors hover:bg-primary-container active:translate-x-[1px] active:translate-y-[1px] active:shadow-none disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                    play_arrow
                  </span>
                  <span className="font-label text-[13px] font-semibold">
                    {analyzing ? "Investigating..." : "Run Investigation"}
                  </span>
                </button>

                <div className="inline-flex items-center gap-gutter-xs rounded-sm border border-on-surface bg-surface-container-high p-gutter-xs shadow-[3px_3px_0px_#1E1B17]">
                  <button
                    type="button"
                    onClick={() => setMode("rag")}
                    className={`rounded-sm px-gutter-md py-gutter-xs font-label text-[12px] font-semibold transition-colors ${
                      mode === "rag"
                        ? "border border-on-surface bg-surface-container-lowest text-on-surface"
                        : "text-on-surface hover:bg-surface-container-highest"
                    }`}
                  >
                    Conversations
                  </button>
                  <button
                    type="button"
                    onClick={() => setMode("discrepancies")}
                    className={`rounded-sm px-gutter-md py-gutter-xs font-label text-[12px] font-semibold transition-colors ${
                      mode === "discrepancies"
                        ? "border border-on-surface bg-surface-container-lowest text-on-surface"
                        : "text-on-surface hover:bg-surface-container-highest"
                    }`}
                  >
                    Discrepancies ({flags.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setMode("matrix")}
                    className={`rounded-sm px-gutter-md py-gutter-xs font-label text-[12px] font-semibold transition-colors ${
                      mode === "matrix"
                        ? "border border-on-surface bg-surface-container-lowest text-on-surface"
                        : "text-on-surface hover:bg-surface-container-highest"
                    }`}
                  >
                    Fact Matrix
                  </button>
                </div>
              </div>

              {/* Busy / Error Alerts */}
              {busyMsg && (
                <div className="w-full rounded-sm border border-primary bg-surface-variant px-gutter-md py-gutter-sm font-mono text-[12px] text-on-surface-variant shadow-[2px_2px_0px_#1E1B17]">
                  {busyMsg}
                </div>
              )}
              {errorMsg && (
                <div className="w-full rounded-sm border border-secondary bg-secondary-container px-gutter-md py-gutter-sm font-body text-[13px] text-on-secondary-container shadow-[2px_2px_0px_#1E1B17]">
                  {errorMsg}
                </div>
              )}

              {/* Pinned Statement Upload Card (toggled by + button) */}
              {showUpload && detail && (
                <form
                  onSubmit={handleUploadStatement}
                  className="relative w-full space-y-3 rounded-sm border border-on-surface bg-surface-container-low p-gutter-lg shadow-[3px_3px_0px_#1E1B17]"
                >
                  <span
                    className="absolute -top-1.5 left-1/2 h-3 w-3 -translate-x-1/2 rounded-full border border-on-surface bg-secondary shadow-[1px_1px_0px_#1E1B17]"
                    aria-hidden="true"
                  />
                  <div className="flex items-center justify-between border-b border-outline-variant pb-2">
                    <span className="font-mono text-[12px] font-medium uppercase text-primary">
                      Ingest New Statement · {detail.case_number}
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowUpload(false)}
                      className="font-mono text-[11px] text-outline hover:text-on-surface"
                    >
                      CLOSE
                    </button>
                  </div>
                  <div className="grid gap-2 md:grid-cols-3">
                    <input
                      value={stmtTitle}
                      onChange={(e) => setStmtTitle(e.target.value)}
                      placeholder="Statement Title (e.g. Witness B)"
                      className="rounded-sm border border-on-surface bg-surface-container-lowest px-2.5 py-1.5 font-body text-[13px]"
                      required
                    />
                    <input
                      value={stmtAuthor}
                      onChange={(e) => setStmtAuthor(e.target.value)}
                      placeholder="Author / Badge / Camera ID"
                      className="rounded-sm border border-on-surface bg-surface-container-lowest px-2.5 py-1.5 font-body text-[13px]"
                      required
                    />
                    <select
                      value={stmtDocType}
                      onChange={(e) => setStmtDocType(e.target.value)}
                      className="rounded-sm border border-on-surface bg-surface-container-lowest px-2.5 py-1.5 font-mono text-[12px]"
                    >
                      <option value="WITNESS_STATEMENT">WITNESS_STATEMENT</option>
                      <option value="OFFICER_INCIDENT_REPORT">OFFICER_INCIDENT_REPORT</option>
                      <option value="DISPATCH_CAD_LOG">DISPATCH_CAD_LOG</option>
                      <option value="CCTV_ACCESS_LOG">CCTV_ACCESS_LOG</option>
                      <option value="EVIDENCE_PROPERTY_RECEIPT">EVIDENCE_PROPERTY_RECEIPT</option>
                    </select>
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    <label className="inline-flex cursor-pointer items-center gap-2 rounded-sm border border-on-surface bg-primary px-3.5 py-2 font-label text-[12px] font-semibold text-on-primary shadow-[2px_2px_0px_#1E1B17] transition-colors hover:bg-primary-container active:translate-x-[1px] active:translate-y-[1px] active:shadow-none">
                      <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
                        upload_file
                      </span>
                      <span>Choose File</span>
                      <input
                        type="file"
                        accept=".txt,.md,.pdf,.docx"
                        onChange={(e) => setStmtFile(e.target.files?.[0] || null)}
                        className="sr-only"
                      />
                    </label>
                    <span className="rounded-sm border border-outline-variant bg-surface-container-lowest px-2.5 py-1.5 font-mono text-[12px] text-on-surface">
                      {stmtFile ? stmtFile.name : "No file chosen (TXT, MD, PDF, DOCX)"}
                    </span>
                    <span className="font-body text-[12px] text-outline">or paste statement text below:</span>
                  </div>
                  <textarea
                    value={stmtText}
                    onChange={(e) => setStmtText(e.target.value)}
                    rows={3}
                    placeholder="Paste verbatim statement text here..."
                    className="w-full rounded-sm border border-on-surface bg-surface-container-lowest p-2.5 font-body text-[13px]"
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowUpload(false)}
                      className="rounded-sm border border-on-surface bg-surface-container-high px-3 py-1.5 font-label text-[12px]"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="rounded-sm border border-on-surface bg-primary px-4 py-1.5 font-label text-[12px] font-semibold text-on-primary shadow-[2px_2px_0px_#1E1B17]"
                    >
                      Ingest &amp; Hash (SHA-256)
                    </button>
                  </div>
                </form>
              )}

              {/* Pinned Interactive Result Board */}
              <section
                id="analysis-result-panel"
                className="relative mt-gutter-sm flex w-full flex-col gap-gutter-md rounded-sm border border-on-surface bg-surface-container-high p-gutter-lg shadow-[3px_3px_0px_#1E1B17]"
              >
                <span
                  className="absolute -top-1.5 left-1/2 h-3 w-3 -translate-x-1/2 rounded-full border border-on-surface bg-secondary shadow-[1px_1px_0px_#1E1B17]"
                  aria-hidden="true"
                />

                {/* Result Board Header */}
                <div className="flex flex-wrap items-center justify-between gap-gutter-sm border-b border-on-surface pb-gutter-sm">
                  <div className="flex flex-wrap items-center gap-gutter-sm">
                    <span className="font-mono text-[12px] font-medium uppercase text-primary">
                      {statusBannerText}
                    </span>
                    {activeCaseSummary && (
                      <span className="font-mono text-[11px] text-outline">
                        · {activeCaseSummary.case_number}
                      </span>
                    )}
                  </div>

                  {mode === "discrepancies" && flags.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        value={catFilter}
                        onChange={(e) => setCatFilter(e.target.value)}
                        className="rounded-sm border border-on-surface bg-surface-container-lowest px-2 py-1 font-mono text-[11px] text-on-surface"
                      >
                        <option value="ALL">ALL CATEGORIES</option>
                        <option value="DATE">DATE</option>
                        <option value="LOCATION">LOCATION</option>
                        <option value="QUANTITY">QUANTITY</option>
                        <option value="SEQUENCE">SEQUENCE</option>
                      </select>
                      <select
                        value={reviewFilter}
                        onChange={(e) => setReviewFilter(e.target.value)}
                        className="rounded-sm border border-on-surface bg-surface-container-lowest px-2 py-1 font-mono text-[11px] text-on-surface"
                      >
                        <option value="ALL">ALL REVIEW STATES</option>
                        <option value="unreviewed">UNREVIEWED</option>
                        <option value="confirmed_discrepancy">CONFIRMED</option>
                        <option value="needs_follow_up">NEEDS FOLLOW-UP</option>
                        <option value="explained_benign">EXPLAINED / BENIGN</option>
                        <option value="dismissed">DISMISSED</option>
                      </select>
                    </div>
                  )}
                </div>

                {/* Result Board Body */}
                {!detail ? (
                  <div className="flex flex-col items-center gap-3 rounded-sm border border-dashed border-outline bg-surface-container-low p-6 text-center">
                    <p className="font-body text-[14px] text-on-surface">
                      Select an existing case file in the sidebar or load one of the 3 fictional police demo cases:
                    </p>
                    <div className="flex flex-wrap justify-center gap-2">
                      {DEMO_CASES.map((d) => (
                        <button
                          key={d.slug}
                          type="button"
                          onClick={() => handleLoadDemo(d.slug)}
                          className="rounded-sm border border-on-surface bg-surface-container-lowest px-3 py-1.5 font-label text-[12px] font-semibold text-on-surface shadow-[2px_2px_0px_#1E1B17] hover:bg-surface-variant"
                        >
                          {d.label}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : analyzing ? (
                  <InvestigationScanner
                    statements={detail.statements}
                    caseNumber={detail.case_number}
                  />
                ) : mode === "discrepancies" ? (
                  filteredFlags.length === 0 ? (
                    <div className="rounded-sm border border-outline-variant bg-surface-container-lowest p-6 text-center font-body text-[13px] text-outline">
                      {flags.length === 0
                        ? "No discrepancies flagged yet for this case. Click 'Run Investigation' above to compare all statements."
                        : "No discrepancy flags match the selected filters."}
                    </div>
                  ) : (
                    <div className="flex flex-col gap-gutter-lg">
                      {filteredFlags.map((flag, idx) => (
                        <SideBySideViewer
                          key={flag.id}
                          flag={flag}
                          index={idx}
                          canReview={canWrite}
                          onSaveReview={handleSaveReview}
                        />
                      ))}
                    </div>
                  )
                ) : mode === "rag" ? (
                  <RagChatPanel turns={chatTurns} loading={chatLoading} />
                ) : mode === "matrix" ? (
                  <TimelineFactMatrix detail={detail} />
                ) : (
                  <AuditLogPanel token={token} caseId={detail.id} />
                )}
              </section>
            </div>
          </main>
        </div>
      </div>
    </div>
  );
}
