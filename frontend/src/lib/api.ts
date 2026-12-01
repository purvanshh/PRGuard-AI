export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:7860").replace(/\/+$/, "");

export type Severity = "high" | "medium" | "low";
export type StageStatus = "pending" | "running" | "done" | "failed" | "skipped";
export type StageName = "fetch" | "security" | "logic" | "style" | "coordinator" | "arbitrator";

export interface Finding {
  line: number;
  severity: Severity | string;
  message: string;
  evidence: string;
  confidence_source: string;
  file_path: string | null;
  verified: boolean;
  rule_id: string | null;
  agent: string;
}

export interface AgentSummary {
  agent: string;
  confidence: number;
  issues: number;
  seconds: number | null;
  llm_skipped: boolean;
  error: string | null;
}

export interface ReviewResult {
  pr_id: string;
  model: string;
  files_changed: string[];
  overall_confidence: number;
  tier: "high" | "medium" | "low";
  tier_breakdown: Record<string, number>;
  stats: Record<Severity, number>;
  issues: Finding[];
  agents: AgentSummary[];
  disagreements: string[];
  coordinator_notes: string[];
  markdown: string;
  duration_seconds: number;
}

export interface PullMeta {
  title: string | null;
  url: string | null;
  author: string | null;
  state: string | null;
  additions: number | null;
  deletions: number | null;
  changed_files: number | null;
}

export interface ReviewJob {
  id: string;
  status: "queued" | "running" | "done" | "failed";
  source: "url" | "diff";
  label: string;
  stages: Record<StageName, { status: StageStatus; issues?: number; seconds?: number }>;
  pr: PullMeta | null;
  result: ReviewResult | null;
  error: { code: string; message: string } | null;
}

export class ApiError extends Error {
  constructor(public code: string, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    });
  } catch {
    throw new ApiError("offline", "We couldn't reach the review server. It may be waking up; try again in a minute.");
  }
  const body = await resp.json().catch(() => null);
  if (!resp.ok) {
    const detail = body?.detail;
    if (detail && typeof detail === "object" && "message" in detail) {
      throw new ApiError(detail.code ?? "error", detail.message);
    }
    if (resp.status === 422) throw new ApiError("invalid", "Add a pull request link or paste a diff.");
    throw new ApiError("error", `The server answered with an error (${resp.status}).`);
  }
  return body as T;
}

export function startReview(input: { pr_url: string } | { diff: string }): Promise<ReviewJob> {
  return request<ReviewJob>("/api/reviews", { method: "POST", body: JSON.stringify(input) });
}

export function getReview(id: string): Promise<ReviewJob> {
  return request<ReviewJob>(`/api/reviews/${id}`);
}
