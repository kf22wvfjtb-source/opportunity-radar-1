export interface Opportunity {
  id: string;
  title: string;
  one_liner: string;
  category: string;
  pain_description: string;
  user_voices: Array<{
    quote: string;
    source_url?: string;
    source_index?: number;
    context?: string;
    verified?: boolean;
  }>;
  pain_frequency: string;
  pain_severity: string;
  demand_evidence?: {
    post_count: number;
    total_upvotes: number;
    total_comments: number;
    growth_trend: string;
  } | null;
  target_user: string;
  market_size_hint?: string | null;
  willingness_to_pay: string;
  competitors: Array<{
    name: string;
    url: string;
    what_they_do: string;
    pricing: string;
    user_complaints: string;
    gap: string;
    strengths?: string;
    source?: string;
    confidence?: string;
  }>;
  competitive_landscape: string;
  moat_possibility?: string | null;
  technical_complexity: string;
  suggested_approach: string;
  mvp_scope: string;
  estimated_effort: string;
  key_risks?: string | null;
  monetization_model: string;
  monetization_strategy?: {
    why: string;
    pricing: string;
    conversion: string;
    revenue: string;
  } | null;
  pricing_reference?: string | null;
  revenue_potential?: string | null;
  pain_score: number;
  market_score: number;
  feasibility_score: number;
  competition_score: number;
  timing_score: number;
  monetization_score: number;
  preference_match_score: number;
  preference_match_reason?: string;
  relevance_type?: "core_match" | "adjacent" | "discovery" | null;
  overall_score: number;
  scoring_reasoning?: Record<string, string> | null;
  action_plan?: {
    bird_in_hand: string;
    affordable_loss: string;
    validation_experiment: string;
    first_move: string;
  } | null;
  barriers?: string | null;
  differentiation_angle?: string | null;
  market_assessment?: string | null;
  confidence_level?: "high" | "medium" | "low" | null;
  verdict: string;
  // Briefing fields
  signal_hook?: string | null;
  tldr?: {
    pain: string;
    competition: string;
    feasibility: string;
    timing?: string;
    action?: string;
    monetization?: string;
  } | null;
  // Pain type
  pain_type: string | null;
  // Trend tracking
  first_seen_at: string | null;
  last_seen_at: string | null;
  occurrence_count: number;
  trend_direction: string | null;
  // Multi-platform
  source_platforms: Record<string, number> | null;
  cross_platform_count: number;
  // Translation
  _translated?: boolean;
  _language?: string;
  // Meta
  status: string; // 'new', 'starred', 'skipped' (legacy: 'interested', 'building', 'dismissed')
  source_posts: string[];
  data_signals?: {
    post_count: number;
    total_upvotes: number;
    total_comments: number;
    platform_count: number;
    platforms: Record<string, number>;
    avg_post_age_days: number | null;
    has_willingness_to_pay: boolean;
    pay_signal_count: number;
    max_single_post_score: number;
  };
  analyzed_at: string;
  created_at: string;
}

export interface OpportunitySnapshot {
  date: string;
  score: number | null;
  post_count: number;
  upvotes?: number;
  comments?: number;
  platforms?: number;
}

export interface OpportunityWithSnapshots extends Opportunity {
  recent_snapshots: OpportunitySnapshot[];
}

export interface SourcePost {
  source_id: string;
  title: string;
  url: string | null;
  source: string;
  community: string;
  score: number;
  num_comments: number;
  posted_at: string | null;
}

export interface OpportunityDelta {
  new_posts: number | null;
  heat_change_pct: number | null;
  new_platforms: string[] | null;
  score_change: number | null;
  last_viewed_at: string | null;
}

export interface SearchResponse {
  items: (Opportunity & {
    similarity_score?: number;
    is_recommendation?: boolean;
  })[];
  total: number;
  has_more: boolean;
}

export interface DailyReport {
  id: string;
  report_date: string;
  briefing: string;
  stats: {
    posts_scanned: number;
    opportunities_found: number;
    high_priority_count: number;
    notable_count: number;
    low_priority_count: number;
    categories: Record<string, number>;
  };
  source_breakdown: Record<string, number> | null;
  funnel_stats?: {
    total_posts: number;
    stage1_passed: number;
    clusters_formed: number;
    opportunities: number;
    high_priority_count: number;
    platform_count: number;
  } | null;
  high_priority: Opportunity[];
  notable: Opportunity[];
  low_priority: Opportunity[];
  trigger_type?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  status?: string | null;
  error_message?: string | null;
  is_today?: boolean;
  fallback_reason?: string;
}

export interface PublicReport extends DailyReport {
  is_public: boolean;
}

export interface OpportunityLink {
  id: string;
  opportunity_id_a: string;
  opportunity_id_b: string;
  link_type: string;
  similarity_score: number;
  created_at: string;
}

export interface Source {
  id: string;
  platform: string;
  name: string;
  identifier: string;
  tier: number;
  is_active: boolean;
  config: Record<string, any>;
}

export interface Preferences {
  user_stated_profile: string | null;
  learned_profile: string | null;
  merged_profile: string | null;
  category_weights: Record<string, number> | null;
  keyword_affinities: string[] | null;
  anti_patterns: string[] | null;
  narrative_summary: string | null;
  narrative_generated_at: string | null;
  version: number;
  sample_size: number;
  fact_count: number;
}

export interface Stats {
  total_opportunities: number;
  interested: number;
  building: number;
  dismissed: number;
  total_feedback: number;
  latest_report_date: string | null;
  by_platform: Record<string, number>;
}

export interface User {
  id: string;
  email: string;
  display_name: string;
  language: string;
  avatar_url: string | null;
  is_active: boolean;
  is_admin: boolean;
  is_email_verified: boolean;
  notification_preferences: Record<string, any> | null;
  tos_accepted_at: string | null;
  tos_version: string | null;
  created_at: string | null;
  last_pipeline_at?: string | null;
}

export interface AuthResponse {
  user: User;
  access_token: string;
  token_type: string;
}

export interface PersonalStats {
  total_reports: number;
  total_opportunities_seen: number;
  interested_count: number;
  building_count: number;
  dismissed_count: number;
  feedback_given: number;
  learning_progress: number;
  top_categories: Record<string, number>;
  member_since: string | null;
}

export interface UserFact {
  id: string;
  fact: string;
  source: "stated" | "learned" | "onboarding";
  category: "interest" | "goal" | "background" | "exclusion" | null;
  evidence_count: number;
  contradict_count: number;
  last_reinforced_at: string | null;
  is_active: boolean;
  confidence_score: number;
  priority: "high" | "medium" | "low";
}

export interface NarrativeSummary {
  summary: string | null;
  generated_at: string | null;
  fact_count: number;
  version: number;
}

export interface PersonalizationImpactItem {
  type: "boost" | "suppress";
  opportunity_title: string;
  matched_facts: string[];
  matched_fact_ids: string[];
  preference_score: number;
  overall_score: number;
  report_date: string | null;
}

export interface ImpactResponse {
  impacts: PersonalizationImpactItem[];
}

export interface OnboardingAnswers {
  situation: string;
  goal?: string;
  interests: string[];
  freetext?: string;
}

export interface OnboardingStatus {
  completed: boolean;
  fact_count: number;
}

export interface NotifyConfig {
  in_app: boolean;
  email: boolean;
}

export interface NotificationItem {
  id: string;
  type: string;
  title: string;
  message: string | null;
  data: Record<string, unknown> | null;
  is_read: boolean;
  created_at: string;
}

export interface NotificationListResponse {
  items: NotificationItem[];
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface DeleteAccountRequest {
  password: string;
}

export interface SchedulePreferences {
  schedule: {
    enabled: boolean;
    hour: number;
    minute: number;
    timezone: string;
  };
  notify: {
    in_app: boolean;
    email: boolean;
    email_address: string;
  };
}

// Admin Sources
export interface SourceLastRun {
  at: string | null;
  post_count: number | null;
  duration_ms: number | null;
  status: "success" | "error" | null;
  error: string | null;
}

export interface AdminSource {
  id: string;
  name: string;
  identifier: string;
  tier: number;
  is_active: boolean;
  config: Record<string, any>;
  last_run: SourceLastRun;
}

export interface AdminPlatform {
  platform: string;
  sources: AdminSource[];
}

export interface AdminSourcesResponse {
  platforms: AdminPlatform[];
}

export interface TestPost {
  title: string;
  url: string;
  score: number;
  num_comments: number;
  source_id: string;
}

export interface TestResult {
  status: "success" | "error";
  post_count: number;
  duration_ms: number;
  posts: TestPost[];
  error?: string;
}

export interface RecordInteractionRequest {
  opportunity_id: string;
  action: "view" | "dwell" | "click_source" | "dismiss";
  metadata?: {
    duration_ms?: number;
    dismiss_reason?: string;
    source_url?: string;
    category?: string;
  };
}

// --- Admin Pipeline ---

export interface PipelineRunSummary {
  id: string;
  status: string;
  failed_stage: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  posts_collected: number;
  posts_filtered: number;
  clusters_formed: number;
  source_breakdown: Record<string, number> | null;
}

export interface PipelineRunDetail extends PipelineRunSummary {
  collection_done_at: string | null;
  stage1_done_at: string | null;
  stage2_done_at: string | null;
  evidence_done_at: string | null;
  research_done_at: string | null;
  stage2_clusters: any[] | null;
  shared_evidence: any | null;
  shared_research: any | null;
  stage1_stats: {
    total_evaluated: number;
    passed: number;
    rejected: number;
  };
}

export interface PipelineUserRunDetail {
  id: string;
  run_id: string;
  user_id: string;
  status: string;
  failed_stage: string | null;
  error_message: string | null;
  started_at: string | null;
  stage2_5_done_at: string | null;
  stage2_7_done_at: string | null;
  stage3_done_at: string | null;
  completed_at: string | null;
  opportunities_created: number;
  stage2_5_historical: any | null;
  stage2_7_prematch: any | null;
}

export interface StageCost {
  stage: string;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number;
  model: string;
  call_count: number;
}

export interface RunCosts {
  stages: StageCost[];
  total_tokens: number;
  total_cost_usd: number;
}

export interface Stage1Post {
  source_id: string;
  source: string;
  title: string;
  url: string | null;
  score: number;
  stage1_passed: boolean;
  stage1_score: number | null;
  stage1_pain_type: string | null;
}

// --- Admin Users ---

export interface AdminUser {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  is_admin: boolean;
  is_email_verified: boolean;
  oauth_provider: string | null;
  last_login_at: string | null;
  last_pipeline_at: string | null;
  created_at: string | null;
}

export interface AdminUsersResponse {
  users: AdminUser[];
  total: number;
}

// --- Admin Data Browser ---

export interface ColumnSchema {
  name: string;
  type: "string" | "text" | "number" | "boolean" | "datetime" | "json" | "uuid" | "vector";
  is_primary_key: boolean;
  is_nullable: boolean;
  has_default: boolean;
  foreign_key: string | null;
}

export interface TableInfo {
  name: string;
  count: number;
  columns: ColumnSchema[];
}

export interface AdminDataTablesResponse {
  tables: TableInfo[];
}

export interface AdminDataRecordsResponse {
  records: Record<string, any>[];
  total: number;
  page: number;
  page_size: number;
  columns: ColumnSchema[];
}

// --- Admin Invite Codes ---

export interface InviteCode {
  id: string;
  code: string;
  channel: string;
  max_uses: number | null;
  used_count: number;
  is_active: boolean;
  expires_at: string | null;
  created_by: string;
  created_at: string | null;
  updated_at: string | null;
  is_expired: boolean;
  is_full: boolean;
}

export interface InviteCodeListResponse {
  invite_codes: InviteCode[];
  total: number;
}

export interface InviteCodeUser {
  id: string;
  email: string;
  display_name: string;
  created_at: string | null;
}

export interface InviteCodeDetailResponse {
  invite_code: InviteCode;
  users: InviteCodeUser[];
}

export interface CreateInviteCodeRequest {
  code?: string;
  channel: string;
  max_uses?: number | null;
  expires_at?: string | null;
}

export interface UpdateInviteCodeRequest {
  channel?: string;
  max_uses?: number | null;
  expires_at?: string | null;
  is_active?: boolean;
}

// Feedback Submissions
export interface FeedbackSubmissionRequest {
  type: "bug" | "suggestion" | "other"
  title: string
  content: string
  screenshots?: string[]
}

export interface FeedbackSubmissionResponse {
  id: string
  type: string
  title: string
  created_at: string
}

export interface AdminFeedbackItem {
  id: string
  user_id: string
  user_email: string
  user_display_name: string
  type: string
  title: string
  content: string
  screenshots: string[] | null
  status: string
  admin_note: string | null
  created_at: string
  updated_at: string
}

export interface AdminFeedbackListResponse {
  items: AdminFeedbackItem[]
  total: number
  page: number
  page_size: number
}

export interface UpdateFeedbackRequest {
  status?: "pending" | "read" | "resolved" | "dismissed"
  admin_note?: string
}
