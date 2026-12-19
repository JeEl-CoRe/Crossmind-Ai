"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Download,
  FolderPlus,
  LogOut,
  Play,
  Shield,
  Sparkles,
  Upload,
} from "lucide-react";
import {
  api,
  CaseDetail,
  CaseSummary,
  DiscrepancyFlag,
  ReviewStatus,
  UserProfile,
} from "@/lib/api";
import { AdvisoryBanner } from "@/components/AdvisoryBanner";
import { AuditLogPanel } from "@/components/AuditLogPanel";
import { LoginView } from "@/components/LoginView";
import { RagChatPanel } from "@/components/RagChatPanel";
import { SideBySideViewer } from "@/components/SideBySideViewer";
import { TimelineFactMatrix } from "@/components/TimelineFactMatrix";

const DEMO_CASES = [
  { slug: "case_01_harbor_warehouse", label: "Demo 1: Harbor Warehouse" },
  { slug: "case_02_express_freight", label: "Demo 2: Express Freight" },
  { slug: "case_03_evidence_locker", label: "Demo 3: Evidence Locker" },
];

type TabKey = "discrepancies" | "evidence" | "chat" | "audit";

export default function HomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [flags, setFlags] = useState<DiscrepancyFlag[]>([]);
  const [tab, setTab] = useState<TabKey>("discrepancies");

  // Filters
  const [catFilter, setCatFilter] = useState<string>("ALL");
  const [reviewFilter, setReviewFilter] = useState<string>("ALL");

  // UI status
  const [busyMsg, setBusyMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Upload statement form
  const [showUpload, setShowUpload] = useState(false);
  const [stmtTitle, setStmtTitle] = useState("");
  const [stmtAuthor, setStmtAuthor] = useState("");
  const [stmtDocType, setStmtDocType] = useState("WITNESS_STATEMENT");
  const [stmtText, setStmtText] = useState("");
  const [stmtFile, setStmtFile] = useState<File | null>(null);

  // Create case form
  const [showCreateCase, setShowCreateCase] = useState(false);
  const [newCaseNum, setNewCaseNum] = useState("");
  const [newCaseTitle, setNewCaseTitle] = useState("");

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
      setTab("discrepancies");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not load demo case.");
    } finally {
      setBusyMsg(null);
    }
  }

  async function handleCreateCase(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setBusyMsg("Creating case...");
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
    setBusyMsg("Ingesting statement & computing SHA-256...");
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
      setErrorMsg(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setBusyMsg(null);
    }
  }

  async function handleAnalyze() {
    if (!token || selectedId === null) return;
    setBusyMsg("Running 5-node LangGraph Agent (RAG + Symbolic Checkers + Local for07-v2 LLM)...");
    setErrorMsg(null);
    try {
      await api.analyzeCase(token, selectedId);
      await refreshCaseDetail(token, selectedId);
      await refreshCases(token);
      setTab("discrepancies");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Analysis failed. Is the local MLX/Ollama server running on port 8080?");
    } finally {
      setBusyMsg(null);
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

  async function handleExportBrief(includeUnreviewed: boolean) {
    if (!token || selectedId === null || !detail) return;
    try {
      const md = await api.exportBriefMarkdown(token, selectedId, includeUnreviewed);
      const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${detail.case_number}_discrepancy_brief.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Export failed.");
    }
  }

  const filteredFlags = flags.filter((f) => {
    if (catFilter !== "ALL" && f.category !== catFilter) return false;
    if (reviewFilter !== "ALL" && f.review_status !== reviewFilter) return false;
    return true;
  });

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      <AdvisoryBanner />

      {/* Top Navigation */}
      <header className="flex items-center justify-between border-b border-slate-800 bg-slate-900/90 px-5 py-3">
        <div className="flex items-center gap-2.5">
          <Shield className="h-5 w-5 text-sky-400" />
          <span className="font-semibold tracking-tight">Contradiction Hunter</span>
          <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-sky-300">
            FOR07 · Local Air-Gapped
          </span>
        </div>
        <div className="flex items-center gap-4 text-xs">
          <div className="text-right">
            <p className="font-medium text-slate-200">{user.full_name}</p>
            <p className="font-mono text-[11px] text-slate-400">
              {user.role.toUpperCase()} · {user.badge_number}
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              setToken(null);
              setUser(null);
              setSelectedId(null);
              setDetail(null);
              setFlags([]);
            }}
            className="flex items-center gap-1 rounded-md border border-slate-700 px-2.5 py-1.5 text-slate-300 hover:border-slate-500 hover:text-white"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign Out
          </button>
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        {/* Left Sidebar: Cases & Demo Loader */}
        <aside className="flex w-72 shrink-0 flex-col border-r border-slate-800 bg-slate-900/50 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Case Files</h2>
            <button
              type="button"
              onClick={() => setShowCreateCase((v) => !v)}
              className="flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[11px] text-sky-300 hover:bg-slate-700"
            >
              <FolderPlus className="h-3.5 w-3.5" /> New
            </button>
          </div>

          {showCreateCase && (
            <form onSubmit={handleCreateCase} className="mb-4 space-y-2 rounded-lg border border-slate-800 bg-slate-950 p-3">
              <input
                value={newCaseNum}
                onChange={(e) => setNewCaseNum(e.target.value)}
                placeholder="Case # (e.g. CASE-2025-04)"
                className="w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
                required
              />
              <input
                value={newCaseTitle}
                onChange={(e) => setNewCaseTitle(e.target.value)}
                placeholder="Case title"
                className="w-full rounded border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
                required
              />
              <button type="submit" className="w-full rounded bg-sky-600 py-1.5 text-xs font-semibold text-white">
                Create Case
              </button>
            </form>
          )}

          <div className="flex-1 space-y-1.5 overflow-y-auto">
            {cases.length === 0 && (
              <p className="text-xs text-slate-500">No cases yet. Load a fictional demo case below or create a new one.</p>
            )}
            {cases.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setSelectedId(c.id)}
                className={`w-full rounded-lg border p-2.5 text-left transition ${
                  selectedId === c.id
                    ? "border-sky-500/60 bg-sky-950/40"
                    : "border-slate-800 bg-slate-950/40 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between font-mono text-[11px] text-sky-300">
                  <span>{c.case_number}</span>
                  <span className="text-slate-400">
                    {c.statement_count} docs · {c.flag_count} flags
                  </span>
                </div>
                <p className="mt-0.5 truncate text-xs font-medium text-slate-200">{c.title}</p>
              </button>
            ))}
          </div>

          <div className="mt-4 border-t border-slate-800 pt-3">
            <p className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              <Sparkles className="h-3.5 w-3.5 text-amber-400" />
              Fictional Police Demo Cases
            </p>
            <div className="space-y-1.5">
              {DEMO_CASES.map((d) => (
                <button
                  key={d.slug}
                  type="button"
                  onClick={() => handleLoadDemo(d.slug)}
                  className="w-full rounded-md border border-slate-800 bg-slate-950/70 px-2.5 py-1.5 text-left text-xs text-slate-300 hover:border-amber-500/40 hover:text-amber-200"
                >
                  {d.label}
                </button>
              ))}
            </div>
          </div>
        </aside>

        {/* Main Workspace */}
        <main className="flex-1 overflow-y-auto p-6">
          {busyMsg && (
            <div className="mb-4 rounded-lg border border-sky-500/40 bg-sky-950/40 px-4 py-2.5 text-xs text-sky-200">
              {busyMsg}
            </div>
          )}
          {errorMsg && (
            <div className="mb-4 rounded-lg border border-rose-500/40 bg-rose-950/40 px-4 py-2.5 text-xs text-rose-200">
              {errorMsg}
            </div>
          )}

          {!detail ? (
            <div className="flex h-full items-center justify-center text-sm text-slate-500">
              Select a case file or load one of the 3 fictional police demo cases on the left.
            </div>
          ) : (
            <div className="mx-auto max-w-6xl space-y-5">
              {/* Case Header & Action Bar */}
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="font-mono text-xs text-sky-400">{detail.case_number}</p>
                  <h1 className="text-xl font-semibold text-slate-100">{detail.title}</h1>
                  {detail.summary && <p className="mt-1 text-xs text-slate-400">{detail.summary}</p>}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowUpload((v) => !v)}
                    className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-500"
                  >
                    <Upload className="h-3.5 w-3.5" /> Add Statement
                  </button>
                  <button
                    type="button"
                    onClick={handleAnalyze}
                    className="flex items-center gap-1.5 rounded-lg bg-sky-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-sky-500"
                  >
                    <Play className="h-3.5 w-3.5" /> Run Forensic Analysis
                  </button>
                  <button
                    type="button"
                    onClick={() => handleExportBrief(false)}
                    className="flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-950/40 px-3 py-2 text-xs font-medium text-emerald-200 hover:bg-emerald-900/50"
                    title="Exports only detective-reviewed flags with SHA-256 chain of custody and legal disclaimer"
                  >
                    <Download className="h-3.5 w-3.5" /> Export Court-Safe Brief
                  </button>
                </div>
              </div>

              {/* Upload Statement Drawer */}
              {showUpload && (
                <form
                  onSubmit={handleUploadStatement}
                  className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/90 p-4"
                >
                  <div className="grid gap-3 md:grid-cols-3">
                    <input
                      value={stmtTitle}
                      onChange={(e) => setStmtTitle(e.target.value)}
                      placeholder="Statement Title (e.g. Witness B Statement)"
                      className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
                      required
                    />
                    <input
                      value={stmtAuthor}
                      onChange={(e) => setStmtAuthor(e.target.value)}
                      placeholder="Author / Badge / Camera ID"
                      className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
                      required
                    />
                    <select
                      value={stmtDocType}
                      onChange={(e) => setStmtDocType(e.target.value)}
                      className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
                    >
                      <option value="WITNESS_STATEMENT">WITNESS_STATEMENT</option>
                      <option value="OFFICER_INCIDENT_REPORT">OFFICER_INCIDENT_REPORT</option>
                      <option value="DISPATCH_CAD_LOG">DISPATCH_CAD_LOG</option>
                      <option value="CCTV_ACCESS_LOG">CCTV_ACCESS_LOG</option>
                      <option value="EVIDENCE_PROPERTY_RECEIPT">EVIDENCE_PROPERTY_RECEIPT</option>
                    </select>
                  </div>
                  <div className="flex items-center gap-3 text-xs text-slate-400">
                    <input
                      type="file"
                      accept=".txt,.md,.pdf,.docx"
                      onChange={(e) => setStmtFile(e.target.files?.[0] || null)}
                      className="text-xs text-slate-300"
                    />
                    <span>or paste statement text below:</span>
                  </div>
                  <textarea
                    value={stmtText}
                    onChange={(e) => setStmtText(e.target.value)}
                    rows={3}
                    placeholder="Paste raw statement text here..."
                    className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-xs text-slate-100"
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowUpload(false)}
                      className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="rounded-lg bg-sky-600 px-4 py-1.5 text-xs font-semibold text-white"
                    >
                      Ingest & Hash (SHA-256)
                    </button>
                  </div>
                </form>
              )}

              {/* Tabs */}
              <div className="flex gap-1 border-b border-slate-800">
                {(
                  [
                    ["discrepancies", `Side-by-Side Discrepancies (${flags.length})`],
                    ["evidence", `Evidence & Fact Matrix (${detail.statements.length} docs)`],
                    ["chat", "Investigator RAG Chat"],
                    ["audit", "Forensic Audit Trail"],
                  ] as [TabKey, string][]
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setTab(key)}
                    className={`border-b-2 px-4 py-2 text-xs font-semibold transition ${
                      tab === key
                        ? "border-sky-400 text-sky-300"
                        : "border-transparent text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {/* Tab 1: Side-by-Side Excerpt Comparator */}
              {tab === "discrepancies" && (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center gap-3">
                    <select
                      value={catFilter}
                      onChange={(e) => setCatFilter(e.target.value)}
                      className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-200"
                    >
                      <option value="ALL">All Categories</option>
                      <option value="DATE">DATE</option>
                      <option value="LOCATION">LOCATION</option>
                      <option value="QUANTITY">QUANTITY</option>
                      <option value="SEQUENCE">SEQUENCE</option>
                    </select>
                    <select
                      value={reviewFilter}
                      onChange={(e) => setReviewFilter(e.target.value)}
                      className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-200"
                    >
                      <option value="ALL">All Review Statuses</option>
                      <option value="unreviewed">Unreviewed</option>
                      <option value="confirmed_discrepancy">Confirmed Discrepancy</option>
                      <option value="needs_follow_up">Needs Follow-Up</option>
                      <option value="explained_benign">Explained / Benign</option>
                      <option value="dismissed">Dismissed</option>
                    </select>
                  </div>

                  {filteredFlags.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-400">
                      {flags.length === 0
                        ? "No discrepancy flags yet. Click 'Run Forensic Analysis' above to compare all statements."
                        : "No flags match the selected filters."}
                    </div>
                  ) : (
                    filteredFlags.map((flag) => (
                      <SideBySideViewer key={flag.id} flag={flag} onSaveReview={handleSaveReview} />
                    ))
                  )}
                </div>
              )}

              {/* Tab 2: Evidence & Extracted Facts */}
              {tab === "evidence" && <TimelineFactMatrix detail={detail} />}

              {/* Tab 3: Grounded RAG Chat */}
              {tab === "chat" && <RagChatPanel token={token} caseId={detail.id} />}

              {/* Tab 4: Immutable Audit Log */}
              {tab === "audit" && <AuditLogPanel token={token} caseId={detail.id} />}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
