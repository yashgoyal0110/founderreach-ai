from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field


class EvidenceItemSchema(BaseModel):
    source_url: str
    source_title: str = ""
    extracted_claim: str
    category: str = "general"
    verification_status: str = "verified"  # verified | unverified | unknown


class DiscoveredCompanySchema(BaseModel):
    name: str
    website: str
    industry: str = ""
    stage: str = "unknown"
    location: str = ""
    description: str = ""
    discovery_source_url: str = ""


class DiscoveryOutputSchema(BaseModel):
    companies: list[DiscoveredCompanySchema] = Field(default_factory=list)


class CompanyResearchOutputSchema(BaseModel):
    summary: str = ""
    products: list[str] = Field(default_factory=list)
    technical_direction: str = ""
    founding_team: list[str] = Field(default_factory=list)
    recent_developments: list[str] = Field(default_factory=list)
    careers_url: str = ""
    hiring_signals: list[str] = Field(default_factory=list)
    engineering_challenges: list[str] = Field(default_factory=list)
    verified_facts: list[EvidenceItemSchema] = Field(default_factory=list)
    unverified_claims: list[EvidenceItemSchema] = Field(default_factory=list)
    unknown_fields: list[str] = Field(default_factory=list)


class DecisionMakerSchema(BaseModel):
    full_name: str
    role_title: str
    linkedin_url: str = ""
    public_profile_url: str = ""
    email: str = ""
    email_verification_status: str = "unknown"  # verified | unverified | unknown | missing
    identity_verification_status: str = "unverified"  # verified | unverified | unknown
    evidence: list[EvidenceItemSchema] = Field(default_factory=list)


class ContactDiscoveryOutputSchema(BaseModel):
    contacts: list[DecisionMakerSchema] = Field(default_factory=list)


class CandidateMatchOutputSchema(BaseModel):
    fit_score: float = Field(ge=0, le=100)
    matching_skills: list[str] = Field(default_factory=list)
    relevant_projects: list[str] = Field(default_factory=list)
    experience_evidence: list[str] = Field(default_factory=list)
    potential_contributions: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    reasoning: str = ""


class GeneratedEmailSchema(BaseModel):
    subject: str
    salutation: str = ""
    body_paragraphs: list[str] = Field(default_factory=list)
    closing: str = ""
    signature: str = ""
    body: str = ""
    personalization_evidence: list[EvidenceItemSchema] = Field(default_factory=list)
    candidate_experience_references: list[str] = Field(default_factory=list)
    suggested_cta: str = ""


class ContactEmailUpdateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    email_verification_status: str = Field(default="verified", pattern="^(verified|unverified)$")


class EmailAuditOutputSchema(BaseModel):
    approved: bool = False
    accuracy_score: float = Field(default=0, ge=0, le=100)
    personalization_score: float = Field(default=0, ge=0, le=100)
    relevance_score: float = Field(default=0, ge=0, le=100)
    style_score: float = Field(default=0, ge=0, le=100)
    unsupported_claims: list[str] = Field(default_factory=list)
    policy_violations: list[str] = Field(default_factory=list)
    suggested_changes: list[str] = Field(default_factory=list)
    reason: str = ""


class DraftUpdateRequest(BaseModel):
    subject: str = Field(min_length=2, max_length=300)
    body: str = Field(min_length=10, max_length=5000)


class DraftDecisionRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)


class DraftSwitchContactRequest(BaseModel):
    contact_id: str = Field(min_length=1, max_length=64)
    regenerate: bool = False


class DraftMultiSendRequest(BaseModel):
    contact_ids: list[str] = Field(min_length=1, max_length=10)
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=5000)
    ai_personalize_per_person: bool = False


class ReplyRecordRequest(BaseModel):
    sent_email_id: str
    sender_email: str
    subject: str = ""
    body_snippet: str = ""
    sentiment: str | None = None  # positive | neutral | negative | opt_out | auto_reply
    is_opt_out: bool | None = None


class FollowupUpdateRequest(BaseModel):
    subject: str | None = Field(default=None, min_length=2, max_length=300)
    body: str | None = Field(default=None, min_length=10, max_length=5000)
    scheduled_for: datetime | None = None


class SuppressionCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    reason: str = Field(default="manual", max_length=64)


class ManualFollowupRequest(BaseModel):
    body: str | None = Field(default=None, max_length=5000)


class BulkFollowupJobRequest(BaseModel):
    campaign_id: str | None = None
    min_days_since_last: int = Field(default=0, ge=0, le=60)
