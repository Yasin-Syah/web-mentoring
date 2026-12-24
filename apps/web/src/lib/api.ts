export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export type UserRole = "master_admin" | "admin_sekolah" | "mentor" | "wali_siswa";

export type InstitutionType = "sd" | "smp" | "sma" | "sekolah_terpadu" | "kampus" | "umum";

export type YaumiyahMode = "paper" | "web_daily" | "hybrid";

export interface InstitutionBrief {
  id: string;
  code: string;
  name: string;
  type: InstitutionType | string;
  city?: string | null;
  yaumiyah_mode?: YaumiyahMode;
}

export interface AuthUser {
  id: string;
  full_name: string;
  email: string;
  role: UserRole;
  institution_id?: string | null;
  institution?: InstitutionBrief | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: AuthUser;
}

export interface AcademicWeek {
  id: string;
  academic_year: string;
  week_number: number;
  start_date: string;
  end_date: string;
}

export interface WeeklyMaterial {
  id: string;
  week_id: string;
  week_number?: number;
  grade_level: string;
  title: string;
  key_objectives: string;
  file_url?: string | null;
  created_at: string;
}

export interface StudentInfo {
  id: string;
  nis: string;
  full_name: string;
  aliases: string[];
  group_id?: string | null;
}

export interface MentoringGroup {
  id: string;
  name: string;
  grade_level: string;
  academic_year: string;
  mentor_id?: string | null;
  mentor_name?: string | null;
  students: StudentInfo[];
}

export interface AttendanceRecord {
  session_id: string;
  week_id: string;
  week_number: number;
  group_id: string;
  group_name: string;
  grade_level: string;
  mentor_id: string;
  mentor_name: string;
  session_date: string;
  location_note?: string | null;
  mentor_present: boolean;
  report_status: string;
}

export type CellStatus = "done" | "missed" | "ambiguous";

export interface YaumiyahCellItem {
  item_code: string;
  item_label: string;
  day_index: number;
  day_label: string;
  ai_status: CellStatus;
  ai_confidence: number;
  final_status: CellStatus;
}

export interface SubmissionSummary {
  id: string;
  student_id: string;
  week_id: string;
  status: string;
  warped_image_url?: string | null;
  cells: YaumiyahCellItem[];
}

export function resolveStorageUrl(path?: string | null): string | null {
  if (!path) return null;
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

export interface StudentProgressItem {
  id?: string | null;
  student_id: string | null;
  student_name: string;
  nis: string;
  mentioned_name?: string | null;
  mentioned_in_report?: boolean;
  attendance: "hadir" | "izin" | "sakit" | "alpa";
  comprehension_score: number | null;
  attitude_notes: string | null;
  sentiment: "positif" | "netral" | "butuh_perhatian";
  ambiguous_entity: boolean;
  candidate_student_ids?: string[];
  evidence_quote?: string;
  status: string;
}

export interface MentorSessionDetail {
  week: AcademicWeek;
  group: MentoringGroup;
  material: WeeklyMaterial | null;
  yaumiyah_mode?: YaumiyahMode;
  session_id: string | null;
  mentor_present: boolean;
  location_note: string | null;
  report_status: string;
  audio_file_url?: string | null;
  transcript_text: string | null;
  session_summary?: string | null;
  submissions: SubmissionSummary[];
  student_progress: StudentProgressItem[];
}

export interface OmrLayoutConfig {
  layout_version: string;
  grid: {
    rows: number;
    cols: number;
    days: string[];
    items: Array<{ code: string; label: string; category: string }>;
  };
}

export interface JobAcceptedResponse {
  job_id: string;
  reference_id: string;
  job_type: string;
  status: string;
  message: string;
}

export interface JobStatusResponse {
  id: string;
  job_type: string;
  reference_id: string;
  status: "queued" | "processing" | "needs_review" | "verified" | "failed";
  result?: Record<string, unknown> | null;
  error_message?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  created_at: string;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("mentoring_token");
}

const ACTIVE_INST_KEY = "mentoring_active_institution";

export function getStoredActiveInstitution(): InstitutionBrief | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(ACTIVE_INST_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as InstitutionBrief;
  } catch {
    return null;
  }
}

export function setStoredActiveInstitution(inst: InstitutionBrief | null): void {
  if (typeof window === "undefined") return;
  if (!inst) {
    localStorage.removeItem(ACTIVE_INST_KEY);
  } else {
    localStorage.setItem(ACTIVE_INST_KEY, JSON.stringify(inst));
  }
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  tokenOverride?: string | null,
): Promise<T> {
  const token = tokenOverride ?? getStoredToken();
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const activeInst = getStoredActiveInstitution();
  if (activeInst?.id && !headers.has("X-Institution-Id")) {
    headers.set("X-Institution-Id", activeInst.id);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    if (res.status === 413) {
      detail =
        "Ukuran berkas terlalu besar untuk server (maks. 4,5 MB). Silakan perkecil ukuran foto/PDF atau gunakan rekaman yang lebih singkat.";
    } else if (res.status === 503) {
      detail = "Layanan sedang sibuk sementara. Silakan coba beberapa detik lagi.";
    } else if (res.status === 504) {
      detail = "Server membutuhkan waktu terlalu lama untuk merespons. Silakan coba lagi.";
    }
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") detail = data.detail;
    } catch {
      // ignore json parse error
    }
    throw new ApiError(detail, res.status);
  }

  return res.json() as Promise<T>;
}

export async function loginRequest(email: string, password: string): Promise<LoginResponse> {
  return apiRequest<LoginResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function fetchMe(token?: string): Promise<AuthUser> {
  return apiRequest<AuthUser>("/api/v1/auth/me", {}, token);
}

export interface PublicAccount {
  full_name: string;
  email: string;
  role: UserRole;
  group_label: string;
  institution_id?: string | null;
  institution_name: string;
  institution_type?: string | null;
}

export async function fetchPublicAccounts(): Promise<PublicAccount[]> {
  return apiRequest<PublicAccount[]>("/api/v1/auth/accounts", {
    cache: "no-store",
  });
}

export async function createAdminWeek(payload: {
  academic_year: string;
  week_number: number;
  start_date: string;
  end_date: string;
}): Promise<AcademicWeek> {
  return apiRequest<AcademicWeek>("/api/v1/admin/weeks", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface InstitutionSummary extends InstitutionBrief {
  is_active: boolean;
  created_at: string;
  admin_count: number;
  mentor_count: number;
  group_count: number;
  student_count: number;
}

export interface MasterAdminUser {
  id: string;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
  institution_id?: string | null;
  institution_name?: string | null;
  institution_code?: string | null;
  institution_type?: string | null;
}

export interface MasterOverviewResponse {
  total_institutions: number;
  active_institutions: number;
  total_schools: number;
  total_campuses: number;
  total_admins: number;
  total_mentors: number;
  total_groups: number;
  total_students: number;
  institutions: InstitutionSummary[];
}

export async function fetchMasterOverview(): Promise<MasterOverviewResponse> {
  return apiRequest<MasterOverviewResponse>("/api/v1/master/overview");
}

export async function fetchMasterInstitutions(): Promise<InstitutionSummary[]> {
  return apiRequest<InstitutionSummary[]>("/api/v1/master/institutions");
}

export async function createMasterInstitution(payload: {
  code: string;
  name: string;
  type: InstitutionType;
  city?: string | null;
  academic_year?: string;
}): Promise<InstitutionSummary> {
  return apiRequest<InstitutionSummary>("/api/v1/master/institutions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateMasterInstitution(
  institutionId: string,
  payload: {
    code?: string;
    name?: string;
    type?: InstitutionType;
    city?: string | null;
    is_active?: boolean;
  },
): Promise<InstitutionSummary> {
  return apiRequest<InstitutionSummary>(`/api/v1/master/institutions/${institutionId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function fetchMasterAdmins(institutionId?: string): Promise<MasterAdminUser[]> {
  const qs = institutionId ? `?institution_id=${encodeURIComponent(institutionId)}` : "";
  return apiRequest<MasterAdminUser[]>(`/api/v1/master/admins${qs}`);
}

export async function createMasterAdmin(payload: {
  institution_id: string;
  full_name: string;
  email: string;
  password: string;
}): Promise<MasterAdminUser> {
  return apiRequest<MasterAdminUser>("/api/v1/master/admins", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateMasterAdmin(
  adminId: string,
  payload: {
    institution_id?: string;
    full_name?: string;
    email?: string;
    password?: string;
    is_active?: boolean;
  },
): Promise<MasterAdminUser> {
  return apiRequest<MasterAdminUser>(`/api/v1/master/admins/${adminId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function fetchWeeks(): Promise<AcademicWeek[]> {
  return apiRequest<AcademicWeek[]>("/api/v1/mentor/weeks");
}

export async function fetchAdminMaterials(): Promise<WeeklyMaterial[]> {
  return apiRequest<WeeklyMaterial[]>("/api/v1/admin/materials");
}

export async function createAdminMaterial(payload: {
  week_id: string;
  grade_level: string;
  title: string;
  key_objectives: string;
}): Promise<WeeklyMaterial> {
  return apiRequest<WeeklyMaterial>("/api/v1/admin/materials", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function uploadAdminMaterial(payload: {
  week_id: string;
  grade_level: string;
  title: string;
  key_objectives: string;
  file?: File | null;
}): Promise<WeeklyMaterial> {
  const form = new FormData();
  form.append("week_id", payload.week_id);
  form.append("grade_level", payload.grade_level);
  form.append("title", payload.title);
  form.append("key_objectives", payload.key_objectives);
  if (payload.file) {
    form.append("file", payload.file);
  }
  return apiRequest<WeeklyMaterial>("/api/v1/admin/materials/upload", {
    method: "POST",
    body: form,
  });
}

export async function fetchAdminAttendance(): Promise<AttendanceRecord[]> {
  return apiRequest<AttendanceRecord[]>("/api/v1/admin/attendance");
}

export async function fetchAdminGroups(): Promise<MentoringGroup[]> {
  return apiRequest<MentoringGroup[]>("/api/v1/admin/groups");
}

export async function downloadPdfBlob(path: string, filename: string): Promise<void> {
  const token = getStoredToken();
  const activeInst = getStoredActiveInstitution();
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (activeInst?.id) headers["X-Institution-Id"] = activeInst.id;
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers,
  });
  if (!res.ok) {
    throw new ApiError(`Gagal mengunduh PDF (${res.status})`, res.status);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function fetchMentorSession(weekId: string): Promise<MentorSessionDetail> {
  return apiRequest<MentorSessionDetail>(`/api/v1/mentor/sessions/${weekId}`);
}

export async function saveMentorAttendance(
  weekId: string,
  payload: { mentor_present: boolean; location_note: string },
): Promise<{ session_id: string; message: string }> {
  return apiRequest(`/api/v1/mentor/sessions/${weekId}/attendance`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchOmrLayout(): Promise<OmrLayoutConfig> {
  return apiRequest<OmrLayoutConfig>("/api/v1/omr/layout");
}

export async function submitOmrJob(
  studentId: string,
  weekId: string,
  file: File,
): Promise<JobAcceptedResponse> {
  const form = new FormData();
  form.append("student_id", studentId);
  form.append("week_id", weekId);
  form.append("file", file);
  return apiRequest<JobAcceptedResponse>("/api/v1/jobs/omr", {
    method: "POST",
    body: form,
  });
}

export async function submitNlpJob(params: {
  weekId: string;
  groupId: string;
  rawText?: string;
  audioBlob?: Blob | null;
}): Promise<JobAcceptedResponse> {
  const form = new FormData();
  form.append("week_id", params.weekId);
  form.append("group_id", params.groupId);
  if (params.rawText && params.rawText.trim()) {
    form.append("raw_text", params.rawText.trim());
  }
  if (params.audioBlob) {
    form.append("audio_file", params.audioBlob, "laporan_mentoring.webm");
  }
  return apiRequest<JobAcceptedResponse>("/api/v1/jobs/nlp", {
    method: "POST",
    body: form,
  });
}

export async function fetchJobStatus(jobId: string): Promise<JobStatusResponse> {
  return apiRequest<JobStatusResponse>(`/api/v1/jobs/${jobId}`);
}

export async function verifyOmrSubmission(
  submissionId: string,
  cells: Array<{ item_code: string; day_index: number; final_status: CellStatus }>,
): Promise<{ submission_id: string; status: string }> {
  return apiRequest(`/api/v1/yaumiyah/${submissionId}/verify`, {
    method: "POST",
    body: JSON.stringify({ cells }),
  });
}

export async function verifyNlpSession(
  sessionId: string,
  payload: {
    transcript_text?: string | null;
    students: Array<{
      student_id: string;
      attendance: "hadir" | "izin" | "sakit" | "alpa";
      comprehension_score: number | null;
      attitude_notes: string;
      sentiment: "positif" | "netral" | "butuh_perhatian";
    }>;
  },
): Promise<{ session_id: string; status: string }> {
  return apiRequest(`/api/v1/sessions/${sessionId}/verify-progress`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface AnalyticsOverviewResponse {
  selected_week: {
    week_id: string;
    week_number: number;
    academic_year: string;
  } | null;
  kpis: {
    avg_yaumiyah_pct: number;
    delta_yaumiyah_pct: number;
    avg_mandatory_prayer_pct: number;
    delta_mandatory_prayer_pct: number;
    mentor_attendance_pct: number;
    delta_mentor_attendance_pct: number;
    at_risk_students_count: number;
    delta_at_risk_count: number;
  };
  filters: {
    weeks: Array<{
      week_id: string;
      week_number: number;
      academic_year: string;
      start_date: string;
      end_date: string;
    }>;
    grade_levels: string[];
    groups: string[];
  };
  early_warning: Array<{
    student_id: string;
    nis: string;
    full_name: string;
    grade_level: string;
    group_name: string;
    mentor_name: string;
    yaumiyah_completion_pct: number;
    predicted_next_week_pct: number | null;
    risk_category: string;
  }>;
}

export interface QuadrantPoint {
  student_id: string;
  nis: string;
  full_name: string;
  grade_level: string;
  group_name: string;
  mentor_name: string;
  comprehension_score: number;
  comprehension_pct: number;
  yaumiyah_completion_pct: number;
  cognitive_behavioral_gap: number;
  quadrant: "Teladan" | "Teoretis" | "Praktisi" | "Prioritas Intervensi";
  risk_category: string;
  predicted_next_week_pct: number | null;
}

export interface AnalyticsTrendsResponse {
  weekly_trends: Array<{
    week_number: number;
    label: string;
    avg_yaumiyah_pct: number;
    avg_mandatory_prayer_pct: number;
    avg_comprehension_pct: number;
  }>;
  category_breakdown: Array<{
    category: string;
    label: string;
    completion_pct: number;
    total_cells: number;
  }>;
}

export interface StudentAnalyticsDetail {
  student: {
    student_id: string;
    nis: string;
    full_name: string;
    grade_level: string;
    group_name: string;
  };
  forecast: {
    predicted_next_week_pct: number | null;
    risk_category: string;
    next_week_number: number;
    attention_weights: Array<{ week: string; weight: number }>;
  };
  history: Array<{
    week_id: string;
    week_number: number;
    label: string;
    yaumiyah_completion_pct: number;
    mandatory_prayer_pct: number;
    comprehension_score: number | null;
    cognitive_behavioral_gap: number | null;
    attendance_flag: number;
    sentiment: string;
    attitude_notes: string;
    material_title: string | null;
    mentor_name: string;
    predicted_next_week_pct: number | null;
    risk_category: string | null;
  }>;
}

function buildAnalyticsQuery(filters: {
  weekId?: string;
  gradeLevel?: string;
  groupName?: string;
}): string {
  const params = new URLSearchParams();
  if (filters.weekId) params.set("week_id", filters.weekId);
  if (filters.gradeLevel) params.set("grade_level", filters.gradeLevel);
  if (filters.groupName) params.set("group_name", filters.groupName);
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export async function syncDw(): Promise<{ status: string; synced: Record<string, number> }> {
  return apiRequest("/api/v1/etl/sync-dw", { method: "POST" });
}

export async function triggerDlPredict(): Promise<JobAcceptedResponse> {
  return apiRequest<JobAcceptedResponse>("/api/v1/jobs/dl-predict", { method: "POST" });
}

export async function fetchAnalyticsOverview(filters: {
  weekId?: string;
  gradeLevel?: string;
  groupName?: string;
} = {}): Promise<AnalyticsOverviewResponse> {
  return apiRequest<AnalyticsOverviewResponse>(
    `/api/v1/analytics/overview${buildAnalyticsQuery(filters)}`,
  );
}

export async function fetchAnalyticsQuadrant(filters: {
  weekId?: string;
  gradeLevel?: string;
  groupName?: string;
} = {}): Promise<{ week_number: number | null; points: QuadrantPoint[] }> {
  return apiRequest(`/api/v1/analytics/quadrant${buildAnalyticsQuery(filters)}`);
}

export async function fetchAnalyticsTrends(filters: {
  weekId?: string;
  gradeLevel?: string;
  groupName?: string;
} = {}): Promise<AnalyticsTrendsResponse> {
  return apiRequest<AnalyticsTrendsResponse>(
    `/api/v1/analytics/trends${buildAnalyticsQuery(filters)}`,
  );
}

export async function fetchStudentAnalytics(studentId: string): Promise<StudentAnalyticsDetail> {
  return apiRequest<StudentAnalyticsDetail>(`/api/v1/analytics/students/${studentId}`);
}

export interface AdminMentor {
  id: string;
  full_name: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
  group_count: number;
  group_names: string[];
}

export interface AdminStudent {
  id: string;
  nis: string;
  full_name: string;
  aliases: string[];
  group_id: string | null;
  group_name: string | null;
  grade_level: string | null;
  is_active: boolean;
  guardian_user_id?: string | null;
  guardian_email?: string | null;
  guardian_full_name?: string | null;
}

export async function fetchAdminMentors(): Promise<AdminMentor[]> {
  return apiRequest<AdminMentor[]>("/api/v1/admin/mentors");
}

export async function createAdminMentor(payload: {
  full_name: string;
  email: string;
  password: string;
}): Promise<AdminMentor> {
  return apiRequest<AdminMentor>("/api/v1/admin/mentors", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAdminMentor(
  mentorId: string,
  payload: {
    full_name?: string;
    email?: string;
    password?: string;
    is_active?: boolean;
  },
): Promise<AdminMentor> {
  return apiRequest<AdminMentor>(`/api/v1/admin/mentors/${mentorId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function createAdminGroup(payload: {
  name: string;
  grade_level: string;
  academic_year: string;
  mentor_id?: string | null;
}): Promise<MentoringGroup> {
  return apiRequest<MentoringGroup>("/api/v1/admin/groups", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAdminGroup(
  groupId: string,
  payload: {
    name?: string;
    grade_level?: string;
    academic_year?: string;
    mentor_id?: string | null;
    clear_mentor?: boolean;
  },
): Promise<MentoringGroup> {
  return apiRequest<MentoringGroup>(`/api/v1/admin/groups/${groupId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteAdminGroup(groupId: string): Promise<{ deleted: boolean; id: string }> {
  return apiRequest<{ deleted: boolean; id: string }>(`/api/v1/admin/groups/${groupId}`, {
    method: "DELETE",
  });
}

export async function fetchAdminStudents(
  params: { group_id?: string; include_inactive?: boolean } = {},
): Promise<AdminStudent[]> {
  const qs = new URLSearchParams();
  if (params.group_id) qs.set("group_id", params.group_id);
  if (params.include_inactive !== undefined) {
    qs.set("include_inactive", String(params.include_inactive));
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<AdminStudent[]>(`/api/v1/admin/students${suffix}`);
}

export async function createAdminStudent(payload: {
  nis: string;
  full_name: string;
  aliases: string[];
  group_id?: string | null;
  is_active?: boolean;
  account_email?: string | null;
  account_password?: string | null;
}): Promise<AdminStudent> {
  return apiRequest<AdminStudent>("/api/v1/admin/students", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateAdminStudent(
  studentId: string,
  payload: {
    nis?: string;
    full_name?: string;
    aliases?: string[];
    group_id?: string | null;
    clear_group?: boolean;
    is_active?: boolean;
    account_email?: string | null;
    account_password?: string | null;
  },
): Promise<AdminStudent> {
  return apiRequest<AdminStudent>(`/api/v1/admin/students/${studentId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export interface InstitutionSettings {
  institution_id: string;
  code: string;
  name: string;
  type: string;
  city?: string | null;
  yaumiyah_mode: YaumiyahMode;
}

export async function fetchAdminSettings(): Promise<InstitutionSettings> {
  return apiRequest<InstitutionSettings>("/api/v1/admin/settings");
}

export async function updateAdminSettings(payload: {
  yaumiyah_mode: YaumiyahMode;
}): Promise<InstitutionSettings> {
  return apiRequest<InstitutionSettings>("/api/v1/admin/settings", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export interface YaumiyahItemInfo {
  code: string;
  label: string;
  category: string;
  sort_order: number;
}

export interface MyMutabaahResponse {
  institution: {
    id: string;
    name: string;
    type: string;
    yaumiyah_mode: YaumiyahMode;
  };
  students: StudentInfo[];
  selected_student_id: string | null;
  weeks: AcademicWeek[];
  selected_week: AcademicWeek | null;
  items: YaumiyahItemInfo[];
  days: string[];
  submission_id: string | null;
  submission_status: "not_submitted" | "needs_review" | "verified" | string;
  cells: YaumiyahCellItem[];
}

export async function fetchMyMutabaah(params: {
  week_id?: string;
  student_id?: string;
} = {}): Promise<MyMutabaahResponse> {
  const qs = new URLSearchParams();
  if (params.week_id) qs.set("week_id", params.week_id);
  if (params.student_id) qs.set("student_id", params.student_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<MyMutabaahResponse>(`/api/v1/mutabaah/my${suffix}`);
}

export async function saveMyDailyMutabaah(payload: {
  student_id: string;
  week_id: string;
  day_index: number;
  items: Array<{ item_code: string; status: "done" | "missed" }>;
}): Promise<{
  submission_id: string;
  status: string;
  day_index: number;
  done_count: number;
  total_items: number;
}> {
  return apiRequest("/api/v1/mutabaah/my/daily", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function saveMentorDailyMutabaah(payload: {
  student_id: string;
  week_id: string;
  cells: Array<{ item_code: string; day_index: number; final_status: "done" | "missed" }>;
  auto_verify?: boolean;
}): Promise<{
  submission_id: string;
  status: string;
  updated_cells: number;
}> {
  return apiRequest("/api/v1/mentor/mutabaah/daily", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}
