import api from "./client";
import type {
  DailyReport,
  Opportunity,
  OpportunityDelta,
  OpportunitySnapshot,
  OpportunityWithSnapshots,
  SearchResponse,
  SourcePost,
  Preferences,
  AuthResponse,
  User,
  UserFact,
  OnboardingAnswers,
  OnboardingStatus,
  NotificationListResponse,
  ChangePasswordRequest,
  DeleteAccountRequest,
  NarrativeSummary,
  ImpactResponse,
  AdminSourcesResponse,
  TestResult,
  RecordInteractionRequest,
  PipelineRunSummary,
  PipelineRunDetail,
  PipelineUserRunDetail,
  RunCosts,
  Stage1Post,
  PublicReport,
  AdminUsersResponse,
  AdminDataTablesResponse,
  AdminDataRecordsResponse,
  InviteCodeListResponse,
  InviteCodeDetailResponse,
  InviteCode,
  CreateInviteCodeRequest,
  UpdateInviteCodeRequest,
  FeedbackSubmissionRequest,
  FeedbackSubmissionResponse,
  AdminFeedbackListResponse,
  AdminFeedbackItem,
  UpdateFeedbackRequest,
} from "./types";

// --- Auth ---

export const authApi = {
  registerConfig: () =>
    api.get<{ require_invite_code: boolean }>("/auth/register-config"),

  register: (data: {
    email: string;
    password: string;
    display_name: string;
    language?: string;
    invite_code?: string;
  }) => api.post<AuthResponse>("/auth/register", data),

  login: (data: { email: string; password: string }) =>
    api.post<AuthResponse>("/auth/login", data),

  refresh: () =>
    api.post<{ access_token: string }>("/auth/refresh"),

  logout: () => api.post("/auth/logout"),

  sseTicket: () => api.post<{ ticket: string }>("/auth/sse-ticket"),

  getMe: () => api.get<User>("/auth/me"),

  updateMe: (data: {
    display_name?: string;
    language?: string;
    avatar_url?: string;
    notification_preferences?: Record<string, any>;
  }) => api.patch<User>("/auth/me", data),

  changePassword: (data: ChangePasswordRequest) =>
    api.put("/auth/change-password", data),

  deleteAccount: (data: DeleteAccountRequest) =>
    api.delete("/auth/me", { data }),
};

// --- Reports ---

export const reportApi = {
  getToday: () => api.get<DailyReport>("/reports/today"),
  getByDate: (date: string) => api.get<DailyReport>(`/reports/${date}`),
};

// --- Opportunities ---

export const opportunityApi = {
  list: (params?: {
    category?: string;
    status?: string;
    min_score?: number;
    pain_type?: string;
    platform?: string;
    trend_direction?: string;
    sort_by?: string;
    limit?: number;
    offset?: number;
  }) => api.get<Opportunity[]>("/opportunities", { params }),
  get: (id: string) => api.get<Opportunity>(`/opportunities/${id}`),
  getRelated: (id: string) =>
    api.get<
      Array<{
        link_type: string;
        similarity_score: number;
        opportunity: Opportunity;
      }>
    >(`/opportunities/${id}/related`),
  updateStatus: (id: string, status: string, reason?: string) =>
    api.patch<Opportunity>(`/opportunities/${id}`, { status, reason }),
  getTrend: (id: string, days = 30) =>
    api.get<OpportunitySnapshot[]>(`/opportunities/${id}/trend`, { params: { days } }),
  getSourcePosts: (id: string, limit = 10) =>
    api.get<SourcePost[]>(`/opportunities/${id}/source-posts`, { params: { limit } }),
  getDelta: (id: string) =>
    api.get<OpportunityDelta>(`/opportunities/${id}/delta`),
  search: (params: {
    q?: string;
    category?: string;
    status?: string;
    min_score?: number;
    sort_by?: string;
    sort_desc?: boolean;
    limit?: number;
    offset?: number;
  }) => api.get<SearchResponse>("/opportunities/search", { params }),
  categories: () => api.get<string[]>("/opportunities/categories"),
};

// --- Preferences ---

export const preferenceApi = {
  get: () => api.get<Preferences>("/preferences"),
  updateStated: (profile: string) =>
    api.put("/preferences/stated", { profile }),
  getSummary: () => api.get<NarrativeSummary>("/preferences/summary"),
  updateSummary: (summary: string) => api.put("/preferences/summary", { summary }),
  generateSummary: () => api.post<NarrativeSummary>("/preferences/summary/generate"),
  generateSummaryStream: async function* (): AsyncGenerator<
    { type: "token"; token: string } | { type: "done"; summary: string; generated_at: string | null }
  > {
    const baseUrl = import.meta.env.VITE_API_URL || "http://localhost:8000/api/v1";
    const token = localStorage.getItem("access_token");
    const res = await fetch(`${baseUrl}/preferences/summary/generate/stream`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const reader = res.body!.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop()!;
      let eventType = "message";
      for (const line of lines) {
        if (line.startsWith("event: ")) {
          eventType = line.slice(7).trim();
        } else if (line.startsWith("data: ")) {
          const data = JSON.parse(line.slice(6));
          if (eventType === "done") {
            yield { type: "done" as const, summary: data.summary, generated_at: data.generated_at };
          } else if (eventType === "error") {
            throw new Error(data.message || "Stream error");
          } else {
            yield { type: "token" as const, token: data.token };
          }
          eventType = "message";
        }
      }
    }
  },
  getImpact: () => api.get<ImpactResponse>("/preferences/impact"),
};

// --- Analyze ---

export const analyzeApi = {
  trigger: () => api.post("/analyze/trigger"),
  status: () => api.get<{ running: boolean; progress: { stage: string; detail: string; current: number; total: number } | null }>("/analyze/status"),
};

// --- Personal Space (Me) ---

export const meApi = {
  opportunities: (params?: { status?: string; limit?: number; offset?: number }) =>
    api.get<Opportunity[]>("/me/opportunities", { params }),

  getNote: (opportunityId: string) =>
    api.get<{ content: string; opportunity_id: string; updated_at?: string }>(
      `/me/opportunities/${opportunityId}/notes`
    ),

  upsertNote: (opportunityId: string, content: string) =>
    api.put(`/me/opportunities/${opportunityId}/notes`, { content }),
};

// --- Facts ---

export const factApi = {
  list: () => api.get<UserFact[]>("/facts"),
  create: (facts: string[]) => api.post("/facts", { facts }),
  delete: (id: string) => api.delete(`/facts/${id}`),
  clearAll: () => api.delete("/facts"),
  update: (id: string, data: { fact?: string; category?: string }) =>
    api.patch(`/facts/${id}`, data),
};

// --- Onboarding ---

export const onboardingApi = {
  complete: (data: OnboardingAnswers) => api.post("/onboarding/complete", data),
  status: () => api.get<OnboardingStatus>("/onboarding/status"),
  publicReport: () => api.get<PublicReport>("/onboarding/public-report"),
};

// --- Tracking ---

export const trackingApi = {
  signals: (limit = 50, offset = 0) =>
    api.get<OpportunityWithSnapshots[]>("/opportunities/starred", { params: { limit, offset } }),
};

// --- Interactions ---

export const interactionApi = {
  record: (data: RecordInteractionRequest) =>
    api.post("/interactions", data),
};

// --- Notifications ---

export const notificationApi = {
  unreadCount: () => api.get<{ count: number }>("/notifications/unread-count").then(r => r.data),
  list: (limit = 20, offset = 0) =>
    api.get<NotificationListResponse>("/notifications", { params: { limit, offset } }).then(r => r.data),
  markRead: (id: string) => api.post(`/notifications/${id}/read`).then(r => r.data),
  markAllRead: () => api.post("/notifications/read-all").then(r => r.data),
  todayReport: () => api.get<{
    has_report: boolean;
    notification_id?: string;
    data?: { opportunities_count: number; high_priority_count: number; report_date: string };
  }>("/notifications/today-report").then(r => r.data),
};

// --- Admin Sources ---

export const adminSourceApi = {
  list: () => api.get<AdminSourcesResponse>("/admin/sources"),
  update: (id: string, data: {
    name?: string;
    identifier?: string;
    tier?: number;
    is_active?: boolean;
    config?: Record<string, any>;
  }) => api.patch(`/admin/sources/${id}`, data),
  test: (id: string) => api.post<TestResult>(`/admin/sources/${id}/test`),
};

// --- Admin Pipeline ---

export const adminPipelineApi = {
  listRuns: (offset = 0, limit = 20) =>
    api.get<{ runs: PipelineRunSummary[]; total: number; offset: number; limit: number }>(
      "/admin/pipeline/runs",
      { params: { offset, limit } }
    ),
  getRun: (runId: string) =>
    api.get<PipelineRunDetail>(`/admin/pipeline/runs/${runId}`),
  getUserRuns: (runId: string) =>
    api.get<PipelineUserRunDetail[]>(`/admin/pipeline/runs/${runId}/user-runs`),
  getCosts: (runId: string) =>
    api.get<RunCosts>(`/admin/pipeline/runs/${runId}/costs`),
  getStage1Posts: (runId: string, params?: { passed?: boolean; offset?: number; limit?: number }) =>
    api.get<Stage1Post[]>(`/admin/pipeline/runs/${runId}/stage1-posts`, { params }),
};

// --- Admin Users ---

export const adminUserApi = {
  list: () => api.get<AdminUsersResponse>("/admin/users"),
  updateStatus: (id: string, is_active: boolean) =>
    api.patch(`/admin/users/${id}/status`, { is_active }),
  updateRole: (id: string, is_admin: boolean) =>
    api.patch(`/admin/users/${id}/role`, { is_admin }),
};

// --- Admin Data Browser ---

export const adminDataApi = {
  tables: () => api.get<AdminDataTablesResponse>("/admin/data/tables"),

  listRecords: (
    table: string,
    params?: {
      search?: string;
      sort_by?: string;
      sort_order?: string;
      page?: number;
      page_size?: number;
    }
  ) => api.get<AdminDataRecordsResponse>(`/admin/data/${table}/records`, { params }),

  getRecord: (table: string, id: string) =>
    api.get<{ record: Record<string, any>; columns: any[] }>(
      `/admin/data/${table}/records/${id}`
    ),

  createRecord: (table: string, data: Record<string, any>) =>
    api.post(`/admin/data/${table}/records`, { data }),

  updateRecord: (table: string, id: string, data: Record<string, any>) =>
    api.put(`/admin/data/${table}/records/${id}`, { data }),

  deleteRecord: (table: string, id: string) =>
    api.delete(`/admin/data/${table}/records/${id}`),
};

// --- Admin Invite Codes ---

export const adminInviteCodeApi = {
  list: (params?: { is_active?: boolean }) =>
    api.get<InviteCodeListResponse>("/admin/invite-codes", { params }),
  get: (id: string) =>
    api.get<InviteCodeDetailResponse>(`/admin/invite-codes/${id}`),
  create: (data: CreateInviteCodeRequest) =>
    api.post<InviteCode>("/admin/invite-codes", data),
  update: (id: string, data: UpdateInviteCodeRequest) =>
    api.patch<InviteCode>(`/admin/invite-codes/${id}`, data),
};

// --- Feedback ---

export const feedbackApi = {
  submit: (data: FeedbackSubmissionRequest) =>
    api.post<FeedbackSubmissionResponse>("/feedback", data),

  adminList: (params?: { status?: string; type?: string; page?: number; page_size?: number }) =>
    api.get<AdminFeedbackListResponse>("/admin/feedback", { params }),

  adminUpdate: (id: string, data: UpdateFeedbackRequest) =>
    api.patch<AdminFeedbackItem>(`/admin/feedback/${id}`, data),
};
