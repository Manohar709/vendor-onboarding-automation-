export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type CaseStatus = "PROCESSING" | "APPROVED" | "PENDING" | "REJECTED";
export type CheckResult = "PASS" | "WARN" | "FAIL" | "SKIP";
export type StepStatus = "QUEUED" | "RUNNING" | "PASSED" | "WARNING" | "ISSUES" | "ERROR";

export interface CaseSummary {
  id: number;
  ref: string;
  legal_name: string;
  status: CaseStatus;
  pending_owner: "VENDOR" | "REVIEW" | null;
  decision_reason: string | null;
  source: "web-form" | "demo-scenario";
  scenario_key: string | null;
  created_at: string;
  completed_at: string | null;
  processing_ms: number | null;
  review_state: "NONE" | "REVIEWED";
  city: string | null;
  state: string | null;
}

export interface Step {
  seq: number;
  key: string;
  name: string;
  status: StepStatus;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  summary: string | null;
  output: Record<string, unknown> | null;
}

export interface Compare {
  a_label: string;
  a_value: string | null;
  b_label: string;
  b_value: string | null;
  verdict: string;
  score?: number;
  normalized?: string[];
}

export interface Check {
  id?: number;
  seq: number;
  stage: string;
  code: string;
  category: string;
  title: string;
  result: CheckResult;
  outcome: "PENDING_VENDOR" | "PENDING_REVIEW" | "REJECT" | "NONE";
  message: string;
  details: ({ compare?: Compare } & Record<string, unknown>) | null;
  rationale: string | null;
}

export interface DocumentInfo {
  id: number;
  slot: string;
  slot_label: string;
  original_filename: string;
  mime: string | null;
  size_bytes: number;
  status: string;
  detected_type: string | null;
  extraction_method: string | null;
  ocr_confidence: number | null;
  text_chars: number | null;
  pages: number | null;
  upload_error: string | null;
  error: string | null;
  has_file: boolean;
  sha256: string | null;
}

export interface FieldInfo {
  document_id: number;
  slot: string | null;
  field: string;
  value: string;
  confidence: number;
  method: string;
  page: number;
  snippet: string | null;
}

export interface Cell {
  value: string;
  confidence: number;
  method: string;
  page: number;
}

export interface ComparisonRow {
  field: string;
  form: string | null;
  COI: Cell | null;
  GST_CERT: Cell | null;
  BANK_PROOF: Cell | null;
  status: CheckResult;
  checks: string[];
}

export interface FollowUp {
  subject: string;
  body: string;
  items: string[];
  generated_by: string;
  status: string;
  requires_reviewer_approval: boolean;
}

export interface AuditEvent {
  id: number;
  at: string;
  actor: string;
  event: string;
  details: Record<string, unknown> | null;
}

export interface ReviewInfo {
  id: number;
  reviewer: string;
  action: string;
  note: string;
  created_at: string;
}

export interface CaseDetail extends CaseSummary {
  decision_codes: string[];
  policy_version: string | null;
  llm_used: boolean;
  form: Record<string, string>;
  documents: DocumentInfo[];
  fields: FieldInfo[];
  checks: Check[];
  steps: Step[];
  comparison: ComparisonRow[];
  reviewer_summary: string | null;
  follow_up: FollowUp | null;
  audit: AuditEvent[];
  reviews: ReviewInfo[];
}

export interface Stats {
  total: number;
  approved: number;
  pending: number;
  rejected: number;
  processing: number;
  pending_vendor: number;
  pending_review: number;
  avg_processing_ms: number | null;
  today: number;
  top_issues: { code: string; title: string; count: number }[];
  recent_cases: CaseSummary[];
  activity: {
    at: string;
    actor: string;
    event: string;
    details: Record<string, unknown> | null;
    case_id: number;
    ref: string;
    legal_name: string;
  }[];
  vendor_master_size: number;
}

export interface Scenario {
  key: string;
  title: string;
  summary: string;
  expected_status: CaseStatus;
  demonstrates: string;
  documents: string[];
  scanned: string[];
}

export interface Health {
  status: string;
  database: string;
  llm: string;
  llm_extraction_assist: boolean;
  ocr: string;
  policy_version: string;
}

export interface PolicyInfo {
  version: string;
  required_documents: { type: string; label: string }[];
  required_fields: Record<string, string>;
  thresholds: Record<string, number>;
  checks: { code: string; title: string; category: string; on_fail: string; rationale: string }[];
  decision_rules: string[];
}

export interface VendorRecord {
  vendor_code: string;
  legal_name: string;
  gstin: string;
  bank_account: string;
  bank_ifsc: string;
  city: string;
  status: string;
  onboarded_on: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { cache: "no-store", ...init });
  } catch {
    throw new ApiError(0, `Cannot reach the VendorGate API at ${API_URL}. Is the backend running?`);
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {}
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<Health>("/api/health"),
  policy: () => request<PolicyInfo>("/api/policy"),
  stats: () => request<Stats>("/api/stats"),
  scenarios: () => request<Scenario[]>("/api/scenarios"),
  scenarioForm: (key: string) => request<Record<string, string>>(`/api/scenarios/${key}/form`),
  runScenario: (key: string) => request<{ id: number; ref: string }>(`/api/scenarios/${key}/run`, { method: "POST" }),
  cases: (params: { status?: string; q?: string } = {}) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.q) qs.set("q", params.q);
    return request<CaseSummary[]>(`/api/cases?${qs.toString()}`);
  },
  case: (id: number | string) => request<CaseDetail>(`/api/cases/${id}`),
  submit: (form: Record<string, string>, files: Record<string, File | null>) => {
    const fd = new FormData();
    fd.set("data", JSON.stringify(form));
    if (files.COI) fd.set("coi", files.COI);
    if (files.GST_CERT) fd.set("gst_cert", files.GST_CERT);
    if (files.BANK_PROOF) fd.set("bank_proof", files.BANK_PROOF);
    return request<{ id: number; ref: string }>("/api/cases", { method: "POST", body: fd });
  },
  review: (id: number, body: { reviewer: string; action: string; note: string }) =>
    request<CaseDetail>(`/api/cases/${id}/reviews`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    }),
  vendors: () => request<VendorRecord[]>("/api/vendors"),
  documentUrl: (docId: number) => `${API_URL}/api/documents/${docId}/file`,
  streamUrl: (caseId: number | string) => `${API_URL}/api/cases/${caseId}/stream`,
  scenarioFileUrl: (key: string, slot: string) => `${API_URL}/api/scenarios/${key}/documents/${slot}`,
};
