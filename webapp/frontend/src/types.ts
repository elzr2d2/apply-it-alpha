// TS mirror of the backend Pydantic models (webapp/backend/app/models.py).

export interface DocReadiness {
  analysis: boolean;
  cv: boolean;
  audit: boolean;
  letter: boolean;
  approved: boolean;
}

export interface BoardJob {
  id: string;
  company: string;
  role: string;
  location: string | null;
  match_score: number | null;
  decision: string | null;
  status: string;
  column: string;
  next_action: string;
  next_action_date: string | null;
  readiness: DocReadiness;
  truth_audit: string | null;
}

export interface Claim {
  claim_text: string;
  master_cv_lines: string;
  verdict: "supported" | "unsupported";
}

export interface ReviewPayload {
  id: string;
  company: string;
  role: string;
  location: string | null;
  status: string;
  match_score: number | null;
  company_score: number | null;
  cv_score_before: number | null;
  cv_score_after: number | null;
  positioning_mode: string | null;
  positioning_why: string | null;
  truth_audit: string | null;
  job_summary: string;
  company_summary: string;
  matches: string[];
  lacking: string[];
  claims: Claim[];
  artifacts: Record<string, string | null>;
}

export type DiffOpKind = "equal" | "add" | "del" | "rewrite";
export interface DiffOp {
  op: DiffOpKind;
  before: string;
  after: string;
}
export interface DiffResult {
  job_id: string;
  kind: string;
  from_rev: number | null;
  to_rev: number | null;
  ops: DiffOp[];
  added: number;
  removed: number;
  rewritten: number;
}

export interface Revision {
  id: number;
  job_id: string;
  kind: string;
  rev_no: number;
  content_md: string;
  created_at: string | null;
  origin: string;
  truth_audit: string | null;
  applied: boolean;
}

export interface AdjustResponse {
  note: string;
  revision: Revision;
  diff: DiffResult;
  truth_audit: string;
}

export interface IntakeFilter {
  title: string | null;
  city: string | null;
  region: string | null;
  country: string | null;
  remote: string | null;
  min_score: number | null;
  keywords: string[];
  dealbreakers: string[];
}

export interface Suggestion {
  id: string;
  company: string;
  role: string;
  match_score: number | null;
  rank_score: number;
  status: string;
}

// SSE event streamed by POST /api/jobs/{id}/run/{stage} (one frame per `event: agent-step`).
// Mirrors webapp/backend/app/services/pipeline.py:run_stage_events — never write-affecting;
// these events only narrate mock/live pipeline progress or a proposed revision's verdict.
export interface RunEvent {
  step: number;
  agent: string;
  status: "running" | "done" | "failed";
  message: string;
}

export type ArtifactKind = "cv" | "cover_letter" | "personal_letter";
export const STATUSES = [
  "found", "to_apply", "applied", "waiting", "hr_contacted",
  "interview", "offer", "rejected", "follow_up_needed", "skipped",
];
