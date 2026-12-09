export type Stage =
  | "READY_L1" | "L1_SCHEDULED" | "READY_L2" | "L2_SCHEDULED"
  | "READY_HR" | "HR_SCHEDULED" | "CLOSED_SELECTED" | "CLOSED_REJECTED";

export interface Match {
  jd_line: number;
  jd_text: string;
  jd_section: string;
  jd_scoring_section: string;
  resume_line: number;
  resume_text: string;
  resume_section: string;
  similarity_score: number;
  semantic_match: boolean;
  reuse_count: number;
}

export type Suitability = "STRONG" | "GOOD" | "PARTIAL" | "WEAK";

/** Section scores are null when the JD has no lines in that section. */
export interface Scores {
  overall: number;
  skills: number | null;
  experience: number | null;
  education: number | null;
}

export interface MissingRequirement {
  jd_line: number;
  jd_text: string;
  jd_scoring_section: string;
  closest_resume_line: number;
  closest_resume_text: string;
  similarity_score: number;
}

export interface Report {
  scores: Scores;
  suitability: Suitability;
  missing_requirements: MissingRequirement[];
  threshold: number;
  semantic_score: number;
  matched_jd: number;
  total_jd: number;
  core_score: number;
  core_matched: number;
  core_total: number;
  sections: { section: string; matched: number; total: number; percentage: number }[];
  top_evidence: Match[];
  reuse: {
    unique_resume_lines_used: number;
    reused_resume_lines: number;
    max_reuse: number;
    details: { resume_line: number; resume_text: string; reuse_count: number; jd_lines: { jd_line: number; jd_text: string }[] }[];
  };
}

export interface Metadata {
  jd_min_experience: number | null;
  candidate_experience: number | null;
  experience_status: "MEETS_MINIMUM" | "BELOW_MINIMUM" | "REVIEW_REQUIRED";
  candidate_email: string | null;
  candidate_name: string | null;
  job_title: string | null;
}

export interface InviteDetails {
  candidate_name: string;
  candidate_email: string;
  panel_emails: string[];
  interview_date: string;
  interview_time: string;
  interview_round: string;
  duration_minutes: number;
}

export interface HistoryEntry {
  type: "invite" | "invite_cancelled" | "feedback" | "candidature_closed";
  at?: string;
  round?: string;
  stage?: string;
  decision?: string;
  note?: string;
  details?: InviteDetails;
  event?: { event_id: string; meet_link: string | null; calendar_link: string | null };
}

export interface Case {
  job_id?: number | null;
  id: string;
  created_at: string;
  updated_at: string;
  jd_filename: string;
  resume_filename: string;
  jd_doc_id: string;
  resume_doc_id: string;
  candidate_name: string | null;
  stage: Stage;
  metadata: Metadata;
  report: Report;
  matches: Match[];
  history: HistoryEntry[];
  pending_invite: { draft: InviteDetails; send_failed: boolean } | null;
  candidature_closed?: CandidatureClosure;
}

/** Saved when the recruiter closes a decided candidature; the case itself is kept in full. */
export interface CandidatureClosure {
  at: string;
  final_decision: "SELECTED" | "REJECTED";
  note: string;
  interviews: number;
  evaluation: { overall: number; suitability: Suitability | null; matched_jd: number; total_jd: number };
}

export interface JobJD {
  jd_doc_id: string;
  filename: string;
  uploaded_at: string;
}

export interface JobOpening {
  slot: number;
  title: string | null;
  jd: JobJD | null;
  previous_jds: (JobJD & { replaced_at: string })[];
  updated_at: string | null;
  status: "ACTIVE" | "NO_JD";
  candidates: number;
  candidates_current_jd: number;
  last_evaluated: string | null;
}

export interface CaseSummary {
  job_id: number | null;
  id: string;
  created_at: string;
  updated_at: string;
  jd_filename: string;
  resume_filename: string;
  candidate_name: string | null;
  candidate_email: string | null;
  job_title: string | null;
  jd_doc_id: string;
  stage: Stage;
  experience_status: Metadata["experience_status"];
  closed_at: string | null;
  semantic_score: number;
  matched_jd: number;
  total_jd: number;
  scores: Scores;
  suitability: Suitability;
}

export interface Analytics {
  kpis: {
    evaluations: number;
    avg_score: number | null;
    avg_skills: number | null;
    avg_experience: number | null;
    avg_education: number | null;
    strong_matches: number;
    in_interviews: number;
    selected: number;
    rejected: number;
    awaiting_approval: number;
    closed_candidatures: number;
    jobs: number;
  };
  stages: Partial<Record<Stage, number>>;
  suitability: Record<Suitability, number>;
  conversion: { from: string; to: string; count: number; rate: number | null }[];
  jobs: { job_title: string; candidates: number; avg_score: number; best_score: number }[];
  top_missing: { requirement: string; candidates: number; share: number }[];
  trend: {
    days: number;
    points: { date: string; evaluations: number; avg_score: number | null; round1: number; round2: number; hr: number; selected: number }[];
  };
  recent: CaseSummary[];
}

export interface Evidence {
  line: number;
  section: string;
  text: string;
  bge_similarity: number;
  reranker_score: number;
}

export interface QAResult {
  question: string;
  answer: string;
  provider: string;
  model: string;
  seconds: number;
  jd_evidence: Evidence[];
  resume_evidence: Evidence[];
}

export interface SettingsStatus {
  models_loaded: boolean;
  embedding_model: string;
  reranker_model: string;
  similarity_threshold: number;
  timezone: string;
  llm: {
    provider: string;
    key_present: boolean;
    ui_key_entry: boolean;
    fallbacks: { provider: string; key_present: boolean }[];
  };
  calendar: { client_configured: boolean; connected: boolean; redirect_uri: string };
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return body as T;
}

const json = (method: string, data: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});

/** Signed-in shared login ("admin" or "recruiter"); null when there is no password gate (local development). */
async function whoami(): Promise<string | null> {
  try {
    const response = await fetch("/api/whoami", { cache: "no-store" });
    if (!response.ok) return null;
    const body = await response.json();
    return typeof body.user === "string" && body.user ? body.user : null;
  } catch {
    return null;
  }
}

export const api = {
  whoami,
  settings: () => request<SettingsStatus>("/api/settings"),
  listCases: () => request<CaseSummary[]>("/api/cases"),
  analytics: (days = 30, jobId: number | null = null) =>
    request<Analytics>(`/api/analytics?days=${days}${jobId ? `&job_id=${jobId}` : ""}`),
  listJobs: () => request<JobOpening[]>("/api/jobs"),
  /** `replace` is the recruiter's confirmation to swap an existing JD. */
  uploadJobJd: (slot: number, jd: File, title: string, replace: boolean) => {
    const form = new FormData();
    form.append("jd", jd);
    form.append("title", title);
    form.append("replace", String(replace));
    return request<JobOpening>(`/api/jobs/${slot}/jd`, { method: "PUT", body: form });
  },
  evaluateForJob: (slot: number, resume: File) => {
    const form = new FormData();
    form.append("resume", resume);
    return request<Case>(`/api/jobs/${slot}/cases`, { method: "POST", body: form });
  },
  getCase: (id: string) => request<Case>(`/api/cases/${id}`),
  createCase: (jd: File, resume: File) => {
    const form = new FormData();
    form.append("jd", jd);
    form.append("resume", resume);
    return request<Case>("/api/cases", { method: "POST", body: form });
  },
  ask: (id: string, question: string) => request<QAResult>(`/api/cases/${id}/qa`, json("POST", { question })),
  draftInvite: (id: string, data: Omit<InviteDetails, "interview_round">) =>
    request<Case>(`/api/cases/${id}/invite/draft`, json("POST", data)),
  decideInvite: (id: string, approve: boolean) => request<Case>(`/api/cases/${id}/invite/decision`, json("POST", { approve })),
  closeCandidature: (id: string, note: string) => request<Case>(`/api/cases/${id}/close`, json("POST", { note })),
  feedback: (id: string, decision: "PASS" | "REJECT", note: string) =>
    request<Case>(`/api/cases/${id}/feedback`, json("POST", { decision, note })),
  uploadClientSecret: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<SettingsStatus["calendar"]>("/api/calendar/client-secret", { method: "POST", body: form });
  },
  saveLlmKey: (provider: string, api_key: string) => request<SettingsStatus>("/api/settings/llm", json("POST", { provider, api_key })),
  testLlm: () => request<{ provider: string; model: string; seconds: number; reply: string }>("/api/settings/llm/test", { method: "POST" }),
  calendarAuthUrl: () => request<{ url: string }>("/api/calendar/auth-url"),
  calendarDisconnect: () => request<SettingsStatus["calendar"]>("/api/calendar/disconnect", { method: "POST" }),
};
