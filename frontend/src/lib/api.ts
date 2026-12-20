/** Typed API client for Crossmind AI (FOR07) FastAPI backend (same-origin /api proxy). */

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "/api";

export type UserRole = "detective" | "supervisor" | "auditor" | "admin";

export interface UserProfile {
  id: number;
  username: string;
  badge_number: string;
  full_name: string;
  department?: string;
  role: UserRole;
  permissions?: string[];
}

export interface CaseSummary {
  id: number;
  case_number: string;
  title: string;
  summary: string;
  created_by: string;
  statement_count: number;
  flag_count: number;
}

export interface StatementRecord {
  id: number;
  statement_key: string;
  doc_type: string;
  title: string;
  author: string;
  reported_date: string;
  file_sha256: string;
  raw_text: string;
  char_count: number;
}

export interface FactRecord {
  id: number;
  statement_id: number;
  category: "DATE" | "LOCATION" | "QUANTITY" | "SEQUENCE";
  entity: string;
  claim_summary: string;
  raw_value: string;
  exact_quote: string;
  char_start: number;
  char_end: number;
}

export interface CaseDetail {
  id: number;
  case_number: string;
  title: string;
  summary: string;
  advisory_notice: string;
  statements: StatementRecord[];
  facts: FactRecord[];
}

export interface FlagStatementExcerpt {
  id: number;
  statement_key: string;
  title: string;
  author: string;
  raw_text: string;
  excerpt: string;
  char_start: number;
  char_end: number;
}

export type ReviewStatus =
  | "unreviewed"
  | "confirmed_discrepancy"
  | "needs_follow_up"
  | "explained_benign"
  | "dismissed";

export interface DiscrepancyFlag {
  id: number;
  category: "DATE" | "LOCATION" | "QUANTITY" | "SEQUENCE";
  status: string;
  severity: "low" | "medium" | "high";
  confidence: number;
  review_status: ReviewStatus;
  reviewer_id: string | null;
  reviewer_notes: string;
  reviewed_at: string | null;
  neutral_explanation: string;
  benign_explanations: string[];
  symbolic_evidence: Record<string, Record<string, unknown>>;
  nli_contradiction_score: number | null;
  model_id: string;
  adapter_version: string;
  statement_a: FlagStatementExcerpt;
  statement_b: FlagStatementExcerpt;
}

export interface ChatCitation {
  statement_id: number;
  statement_key: string;
  statement_title: string;
  excerpt: string;
  char_start: number;
  char_end: number;
  rrf_score: number;
}

export interface ChatResponse {
  answer: string;
  citations: ChatCitation[];
  advisory_notice: string;
}

export interface AuditEntry {
  id: number;
  actor_id: string;
  action: string;
  target_type: string;
  target_id: string;
  details: Record<string, unknown>;
  created_at: string;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function apiFetch<T>(
  path: string,
  token: string | null,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(res.status, msg);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export const api = {
  login: (username: string, password: string) =>
    apiFetch<{ access_token: string; user: UserProfile }>("/auth/login", null, {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),

  register: (body: {
    username: string;
    password: string;
    full_name: string;
    role: UserRole;
    badge_number?: string;
    department?: string;
  }) =>
    apiFetch<{ access_token: string; user: UserProfile }>("/auth/register", null, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  me: (token: string) => apiFetch<UserProfile>("/auth/me", token),

  listCases: (token: string) => apiFetch<CaseSummary[]>("/cases", token),

  createCase: (token: string, body: { case_number: string; title: string; summary: string }) =>
    apiFetch<CaseSummary>("/cases", token, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  loadDemo: (token: string, slug: string) =>
    apiFetch<{ id: number; case_number: string; title: string }>(`/cases/load-demo/${slug}`, token, {
      method: "POST",
    }),

  getCase: (token: string, caseId: number) => apiFetch<CaseDetail>(`/cases/${caseId}`, token),

  uploadStatement: (token: string, caseId: number, form: FormData) =>
    apiFetch<{ id: number; statement_key: string; file_sha256: string }>(
      `/cases/${caseId}/statements`,
      token,
      { method: "POST", body: form },
    ),

  analyzeCase: (token: string, caseId: number) =>
    apiFetch<{
      facts_extracted: number;
      flags_created: number;
      candidate_pairs_evaluated: number;
      errors: string[];
    }>(`/cases/${caseId}/analyze`, token, { method: "POST" }),

  listFlags: (token: string, caseId: number) =>
    apiFetch<{ case_id: number; advisory_notice: string; flags: DiscrepancyFlag[] }>(
      `/cases/${caseId}/flags`,
      token,
    ),

  reviewFlag: (
    token: string,
    caseId: number,
    flagId: number,
    review_status: Exclude<ReviewStatus, "unreviewed">,
    reviewer_notes: string,
  ) =>
    apiFetch<{ id: number; review_status: ReviewStatus; reviewer_id: string }>(
      `/cases/${caseId}/flags/${flagId}/review`,
      token,
      {
        method: "PATCH",
        body: JSON.stringify({ review_status, reviewer_notes }),
      },
    ),

  chat: (token: string, caseId: number, question: string) =>
    apiFetch<ChatResponse>(`/cases/${caseId}/chat`, token, {
      method: "POST",
      body: JSON.stringify({ question, top_k: 5 }),
    }),

  auditLog: (token: string, caseId: number) =>
    apiFetch<AuditEntry[]>(`/cases/${caseId}/audit`, token),

  exportBriefMarkdown: (token: string, caseId: number, includeUnreviewed: boolean) =>
    apiFetch<string>(
      `/cases/${caseId}/brief?fmt=markdown&include_unreviewed=${includeUnreviewed}`,
      token,
    ),
};
