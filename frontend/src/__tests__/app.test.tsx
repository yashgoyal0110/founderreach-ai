import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import LandingPage from "@/app/page";
import { DraftDetailPane } from "@/components/review/DraftDetailPane";
import { ResumeProfileEditor } from "@/components/resumes/ResumeProfileEditor";
import type { CandidateProfile, EmailDraftItem } from "@/lib/types";

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>{children}</a>
  ),
}));

describe("FounderReach AI Frontend Core Flows", () => {
  it("renders landing page with registration and sign-in navigation", () => {
    render(<LandingPage />);
    expect(screen.getByText(/Research-backed outreach to startup founders/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Create Free Workspace/i })).toHaveAttribute("href", "/register");
    expect(screen.getByRole("link", { name: /Sign in to Workspace/i })).toHaveAttribute("href", "/login");
  });

  it("enforces explicit approval before enabling Send on Email Review", () => {
    const onApprove = vi.fn();
    const onSend = vi.fn();
    const draft: EmailDraftItem = {
      id: "d1", campaign_id: "c1", company_id: "co1", contact_id: "ct1",
      company_name: "SynthAI", company_website: "https://synthai.example.com",
      contact_name: "Maya CTO", contact_role: "CTO", contact_email: "maya@synthai.example.com",
      contact_email_status: "verified", subject: "Backend internship", body: "Concise natural outreach body.",
      word_count: 85, suggested_cta: "10 min chat",
      personalization_evidence: [{ source_url: "https://synthai.example.com/blog", extracted_claim: "Low latency indexing" }],
      candidate_evidence_refs: ["FastAPI ingestion service"], source_urls: ["https://synthai.example.com/blog"],
      audit_passed: true, accuracy_score: 92, personalization_score: 88, relevance_score: 90, style_score: 91,
      audit_report: { deterministic: { passed: true, violations: [], warnings: [], word_count: 85 } },
      regeneration_count: 0, status: "AWAITING_APPROVAL", created_at: "", updated_at: "",
    };

    const { rerender } = render(
      <DraftDetailPane
        draft={draft} subject={draft.subject} setSubject={() => {}} body={draft.body} setBody={() => {}}
        busy={false} onSave={() => {}} onRegenerate={() => {}} onApprove={onApprove} onReject={() => {}} onSend={onSend}
      />
    );

    // Send button MUST be disabled until status === APPROVED
    expect(screen.getByRole("button", { name: /^Send Approved Email$/i })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /^Approve$/i }));
    expect(onApprove).toHaveBeenCalledTimes(1);

    // Once approved, Send becomes enabled
    rerender(
      <DraftDetailPane
        draft={{ ...draft, status: "APPROVED" }} subject={draft.subject} setSubject={() => {}} body={draft.body} setBody={() => {}}
        busy={false} onSave={() => {}} onRegenerate={() => {}} onApprove={onApprove} onReject={() => {}} onSend={onSend}
      />
    );
    const sendBtn = screen.getByRole("button", { name: /Send Approved Email/i });
    expect(sendBtn).not.toBeDisabled();
    fireEvent.click(sendBtn);
    expect(onSend).toHaveBeenCalledTimes(1);
  });

  it("allows editing extracted candidate profile fields and saving corrections", () => {
    const onSave = vi.fn();
    const setDraft = vi.fn();
    const profile: CandidateProfile = {
      name: "Jordan Synthetic", email: "jordan@example.com", phone: "", location: "Remote",
      professional_summary: "Backend engineer", experience: [], education: [],
      skills: ["Python"], explicit_skills: ["Python"], inferred_skills: ["FastAPI"],
      projects: [], certifications: [], achievements: [], github_url: "", portfolio_url: "", linkedin_url: "", other_links: [],
    };
    render(
      <ResumeProfileEditor
        profileDraft={profile} setProfileDraft={setDraft} skillsText="Python" setSkillsText={() => {}}
        versionNumber={1} saving={false} onSave={onSave}
      />
    );
    expect(screen.getByDisplayValue("Jordan Synthetic")).toBeInTheDocument();
    expect(screen.getByText("FastAPI")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Save Corrections/i }));
    expect(onSave).toHaveBeenCalledTimes(1);
  });
});
