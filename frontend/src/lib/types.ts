export interface User {
  id: string;
  email: string;
  full_name: string;
  role: "user" | "super_admin";
  is_active: boolean;
  timezone: string;
  daily_send_limit: number;
  workspace_id: string;
  workspace_name: string;
  created_at: string;
}

export interface ExperienceEntry {
  company: string;
  role: string;
  start_date: string;
  end_date: string;
  description: string;
  technologies: string[];
  demonstrated_achievements: string[];
}

export interface ProjectEntry {
  name: string;
  description: string;
  technologies: string[];
  results: string[];
  relevant_links: string[];
}

export interface CandidateProfile {
  name: string;
  email: string;
  phone: string;
  location: string;
  professional_summary: string;
  experience: ExperienceEntry[];
  education: Array<{
    institution: string;
    degree: string;
    field_of_study: string;
    start_date: string;
    end_date: string;
    gpa: string;
    highlights: string[];
  }>;
  skills: string[];
  explicit_skills: string[];
  inferred_skills: string[];
  projects: ProjectEntry[];
  certifications: string[];
  achievements: string[];
  github_url: string;
  portfolio_url: string;
  linkedin_url: string;
  other_links: string[];
}

export interface ResumeRecord {
  id: string;
  original_filename: string;
  file_ext: string;
  file_size_bytes: number;
  version_number: number;
  is_active: boolean;
  parse_status: string;
  parse_error: string | null;
  extracted_links: string[];
  profile_id: string | null;
  current_profile_version_id: string | null;
  current_profile_version_number: number | null;
  profile_data: CandidateProfile | null;
  explicit_skills: string[];
  inferred_skills: string[];
  created_at: string;
  updated_at: string;
}

export interface EmailIntegration {
  id: string;
  provider: "gmail" | "outlook" | "smtp";
  email_address: string;
  display_name: string | null;
  status: string;
  is_default: boolean;
  scopes: string[];
  token_expires_at: string | null;
  last_synced_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface ProviderConfigStatus {
  provider: string;
  configured: boolean;
  missing_env_vars: string[];
  setup_instructions: string;
}

export interface CampaignConfig {
  target_roles: string[];
  industries: string[];
  technologies: string[];
  geographies: string[];
  company_stages: string[];
  target_contacts: string[];
  employment_types: string[];
  remote_preference: string;
  experience_level: string;
  daily_outreach_limit: number;
  email_tone: string;
  email_length: string;
  custom_instructions: string[];
  exclusion_criteria: string[];
  clarification_questions: string[];
}

export interface Campaign {
  id: string;
  name: string;
  natural_language_prompt: string;
  resume_id: string | null;
  candidate_profile_version_id: string | null;
  email_integration_id: string | null;
  status: string;
  progress_percent: number;
  auto_send_authorized: boolean;
  followups_enabled: boolean;
  followup_delay_days: number;
  max_followups: number;
  daily_limit: number;
  target_company_count: number;
  include_resume_link?: boolean;
  resume_link_url?: string | null;
  resume_link_params?: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  config: CampaignConfig | null;
  stats: {
    companies: number;
    contacts: number;
    drafts: number;
    approved: number;
    sent: number;
    replies: number;
  };
}

export interface LeadSummary {
  id: string;
  campaign_id: string;
  company_name: string;
  website: string;
  industry: string;
  stage: string;
  location: string;
  description: string;
  research_status: string;
  fit_score: number | null;
  email_status: string;
  primary_contact: {
    id: string;
    full_name: string;
    role_title: string;
    linkedin_url: string | null;
    email: string | null;
    email_verification_status: string;
    identity_verification_status: string;
  } | null;
  contacts_count: number;
  sources: string[];
  created_at: string;
  previously_sent_to_company?: boolean;
  previously_sent_to_company_count?: number;
  previously_sent_to_person?: boolean;
  previously_sent_to_person_count?: number;
}

export interface EmailDraftItem {
  id: string;
  campaign_id: string;
  company_id: string;
  contact_id: string;
  company_name: string;
  company_website: string;
  contact_name: string;
  contact_role: string;
  contact_email: string | null;
  contact_email_status: string;
  fit_score?: number | null;
  hiring_signals_count?: number;
  has_active_hiring?: boolean;
  is_role_inbox?: boolean;
  conversion_score?: number;
  alternate_contacts?: Array<{
    id: string;
    full_name: string;
    role_title: string;
    email: string | null;
    email_verification_status: string;
    is_role_inbox?: boolean;
    is_current?: boolean;
    already_sent?: boolean;
  }>;
  subject: string;
  body: string;
  word_count: number;
  suggested_cta: string;
  personalization_evidence: Array<{ source_url: string; source_title?: string; extracted_claim: string }>;
  candidate_evidence_refs: string[];
  source_urls: string[];
  audit_passed: boolean;
  accuracy_score: number;
  personalization_score: number;
  relevance_score: number;
  style_score: number;
  audit_report: {
    deterministic?: { passed: boolean; violations: string[]; warnings: string[]; word_count: number };
    llm_audit?: { approved: boolean; unsupported_claims: string[]; policy_violations: string[]; suggested_changes: string[]; reason: string };
  };
  regeneration_count: number;
  status: string;
  created_at: string;
  updated_at: string;
  previously_sent_to_company?: boolean;
  previously_sent_to_company_count?: number;
  previously_sent_to_person?: boolean;
  previously_sent_to_person_count?: number;
}

export interface AnalyticsOverview {
  total_campaigns: number;
  total_companies_discovered: number;
  total_leads_researched: number;
  emails_generated: number;
  emails_approved: number;
  emails_sent: number;
  delivery_failures: number;
  replies_received: number;
  positive_replies: number;
  reply_rate_pct: number;
  positive_reply_rate_pct: number;
  followup_performance: { scheduled: number; sent: number; cancelled: number };
  campaign_comparisons: Array<{
    campaign_id: string;
    name: string;
    status: string;
    companies: number;
    sent: number;
    replies: number;
    positive_replies: number;
    reply_rate_pct: number;
  }>;
}
