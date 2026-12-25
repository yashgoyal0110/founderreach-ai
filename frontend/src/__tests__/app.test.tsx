import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import LandingPage from "@/app/page";
import { AdminUsersCard } from "@/components/admin/AdminUsersCard";
import { DraftDetailPane } from "@/components/review/DraftDetailPane";
import { ResumeProfileEditor } from "@/components/resumes/ResumeProfileEditor";
import { TagInput } from "@/components/ui/TagInput";
import { KestrelLoader } from "@/components/ui/KestrelLoader";
import { filterAndSortDrafts, pickNextAwaitingDraft } from "@/lib/draft-queue";
import type { CandidateProfile, EmailDraftItem } from "@/lib/types";

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>{children}</a>
  ),
}));

describe("Kestrel Frontend Core Flows", () => {
  it("renders Kestrel invite-only landing page without public signup", () => {
    render(<LandingPage />);
    expect(screen.getByText(/Research-backed outreach to startup founders/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Sign in to Kestrel/i })).toHaveAttribute("href", "/login");
    expect(screen.queryByRole("link", { name: /Create Free Workspace/i })).not.toBeInTheDocument();

    render(<KestrelLoader label="Loading Kestrel..." />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading Kestrel...");
  });

  it("provides unified Approve & Send and single-row Edit/Save Draft actions on Email Review", () => {
    const onApproveAndSend = vi.fn();
    const onSave = vi.fn();
    const draft: EmailDraftItem = {
      id: "d1", campaign_id: "c1", company_id: "co1", contact_id: "ct1",
      company_name: "SynthAI", company_website: "https://synthai.example.com",
      contact_name: "Maya CTO", contact_role: "CTO", contact_email: "maya@synthai.example.com",
      contact_email_status: "verified", subject: "Backend internship", body: "Hi Maya,\n\nConcise body.\n\nBest,\nAlex",
      word_count: 85, suggested_cta: "10 min chat",
      personalization_evidence: [{ source_url: "https://synthai.example.com/blog", extracted_claim: "Low latency indexing" }],
      candidate_evidence_refs: ["Built FastAPI ingestion service cutting latency by 42%."], source_urls: ["https://synthai.example.com/blog"],
      audit_passed: true, accuracy_score: 92, personalization_score: 88, relevance_score: 90, style_score: 91,
      audit_report: { deterministic: { passed: true, violations: [], warnings: [], word_count: 85 } },
      regeneration_count: 0, status: "AWAITING_APPROVAL", created_at: "", updated_at: "",
      previously_sent_to_company: true, previously_sent_to_person: true,
    };

    render(
      <DraftDetailPane
        draft={draft} subject={draft.subject} setSubject={() => {}} body={draft.body} setBody={() => {}}
        busy={false} onSave={onSave} onReformat={() => {}} onRegenerate={() => {}} onApproveAndSend={onApproveAndSend} onReject={() => {}}
      />
    );

    expect(screen.getByRole("button", { name: /^Edit$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Save Draft$/i })).toBeInTheDocument();
    expect(screen.getByText(/Built FastAPI ingestion service/i)).toBeInTheDocument();
    expect(screen.getByText(/Previously Sent · Company/i)).toBeInTheDocument();
    expect(screen.getByText(/Previously Sent · Person/i)).toBeInTheDocument();

    const approveSendBtn = screen.getByRole("button", { name: /^Approve & Send$/i });
    expect(approveSendBtn).not.toBeDisabled();
    fireEvent.click(approveSendBtn);
    expect(onApproveAndSend).toHaveBeenCalledTimes(1);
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

  it("supports adding and removing geography tags via TagInput", () => {
    const onChange = vi.fn();
    render(<TagInput values={["India"]} onChange={onChange} suggestions={["United States", "Remote"]} />);
    expect(screen.getByText("India")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /United States/i }));
    expect(onChange).toHaveBeenCalledWith(["India", "United States"]);
    fireEvent.click(screen.getByRole("button", { name: /Remove India/i }));
    expect(onChange).toHaveBeenCalledWith([]);
  });

  it("allows Super Admin to change a user's password inline in AdminUsersCard", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ status: "password_updated", id: "u1", email: "builder@example.com" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <AdminUsersCard
        users={[{
          id: "u1", email: "builder@example.com", full_name: "Alex Builder", role: "user",
          is_active: true, daily_send_limit: 20, campaign_count: 1, sent_email_count: 2, total_tokens_used: 500,
        }]}
        onReload={() => {}}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /^Password$/i }));
    const pwdInput = screen.getByLabelText("New password for builder@example.com");
    fireEvent.change(pwdInput, { target: { value: "NewSecurePass1!" } });
    fireEvent.click(screen.getByRole("button", { name: /Update Password/i }));

    await waitFor(() => {
      expect(screen.getByText(/Password updated for builder@example\.com\./i)).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/admin/users/u1/password"),
      expect.objectContaining({ method: "POST" }),
    );
    vi.unstubAllGlobals();
  });

  it("orders Draft Queue with Awaiting Approval first, then Sent, then Rejected and supports filtering", () => {
    const mk = (id: string, status: string, created_at: string): EmailDraftItem => ({
      id, campaign_id: "c1", company_id: id, contact_id: id,
      company_name: id, company_website: "https://example.com",
      contact_name: "Founder", contact_role: "CEO", contact_email: "f@example.com",
      contact_email_status: "verified", subject: "Subj", body: "Body", word_count: 90, suggested_cta: "",
      personalization_evidence: [], candidate_evidence_refs: [], source_urls: [],
      audit_passed: true, accuracy_score: 95, personalization_score: 90, relevance_score: 90, style_score: 90,
      audit_report: {}, regeneration_count: 0, status, created_at, updated_at: created_at,
    });
    const mixed = [
      mk("rej", "REJECTED", "2026-12-21T12:00:00Z"),
      mk("sent", "SENT", "2026-12-21T13:00:00Z"),
      mk("await-old", "AWAITING_APPROVAL", "2026-12-21T10:00:00Z"),
      mk("await-new", "AWAITING_APPROVAL", "2026-12-21T14:00:00Z"),
    ];
    expect(filterAndSortDrafts(mixed, "ALL").map((d) => d.id)).toEqual(["await-new", "await-old", "sent", "rej"]);
    expect(filterAndSortDrafts(mixed, "AWAITING_APPROVAL").map((d) => d.id)).toEqual(["await-new", "await-old"]);
    expect(filterAndSortDrafts(mixed, "SENT").map((d) => d.id)).toEqual(["sent"]);
    expect(filterAndSortDrafts(mixed, "REJECTED").map((d) => d.id)).toEqual(["rej"]);
    expect(pickNextAwaitingDraft(mixed, "await-new")?.id).toBe("await-old");

    // Unique-only filtering inside Awaiting Approval (both company & person, company only, person only)
    const withPrior: EmailDraftItem[] = [
      { ...mk("fresh", "AWAITING_APPROVAL", "2026-12-21T15:00:00Z"), previously_sent_to_company: false, previously_sent_to_person: false },
      { ...mk("same-co", "AWAITING_APPROVAL", "2026-12-21T14:00:00Z"), previously_sent_to_company: true, previously_sent_to_person: false },
      { ...mk("same-person", "AWAITING_APPROVAL", "2026-12-21T13:00:00Z"), previously_sent_to_company: false, previously_sent_to_person: true },
      { ...mk("same-both", "AWAITING_APPROVAL", "2026-12-21T12:00:00Z"), previously_sent_to_company: true, previously_sent_to_person: true },
    ];
    expect(filterAndSortDrafts(withPrior, "AWAITING_APPROVAL", { uniqueFilter: "UNIQUE_BOTH" }).map((d) => d.id)).toEqual(["fresh"]);
    expect(filterAndSortDrafts(withPrior, "AWAITING_APPROVAL", { uniqueFilter: "UNIQUE_COMPANY" }).map((d) => d.id)).toEqual(["fresh", "same-person"]);
    expect(filterAndSortDrafts(withPrior, "AWAITING_APPROVAL", { uniqueFilter: "UNIQUE_PERSON" }).map((d) => d.id)).toEqual(["fresh", "same-co"]);
    expect(pickNextAwaitingDraft(withPrior, "same-co", "UNIQUE_BOTH")?.id).toBe("fresh");

    // Conversion-score ranking places high-fit personal-CTO leads above low-fit generic-inbox leads
    const conversionRanked: EmailDraftItem[] = [
      { ...mk("low-fit-role", "AWAITING_APPROVAL", "2026-12-22T15:00:00Z"), fit_score: 32, conversion_score: 28, is_role_inbox: true },
      { ...mk("high-fit-cto", "AWAITING_APPROVAL", "2026-12-22T10:00:00Z"), fit_score: 91, conversion_score: 93, has_active_hiring: true },
    ];
    expect(filterAndSortDrafts(conversionRanked, "AWAITING_APPROVAL").map((d) => d.id)).toEqual(["high-fit-cto", "low-fit-role"]);
  });

  it("renders 1-click recipient switcher in DraftDetailPane when alternate contacts exist", () => {
    const onSwitchContact = vi.fn();
    const draft: EmailDraftItem = {
      id: "d-sw", campaign_id: "c1", company_id: "co1", contact_id: "ct-ceo",
      company_name: "Spade", company_website: "https://spade.example.com",
      contact_name: "Oban CEO", contact_role: "CEO", contact_email: "founders@spade.example.com",
      contact_email_status: "verified", fit_score: 89, has_active_hiring: true, is_role_inbox: true,
      alternate_contacts: [
        { id: "ct-ceo", full_name: "Oban CEO", role_title: "CEO", email: "founders@spade.example.com", email_verification_status: "verified", is_current: true },
        { id: "ct-cto", full_name: "Cooper CTO", role_title: "CTO", email: "cooper@spade.example.com", email_verification_status: "verified", is_current: false },
      ],
      subject: "Backend engineering", body: "Hi Oban,\n\nNote.\n\nBest,\nAlex",
      word_count: 60, suggested_cta: "10 min chat", personalization_evidence: [], candidate_evidence_refs: [], source_urls: [],
      audit_passed: true, accuracy_score: 92, personalization_score: 90, relevance_score: 90, style_score: 90,
      audit_report: { deterministic: { passed: true, violations: [], warnings: [], word_count: 60 } },
      regeneration_count: 0, status: "AWAITING_APPROVAL", created_at: "", updated_at: "",
    };

    render(
      <DraftDetailPane
        draft={draft} subject={draft.subject} setSubject={() => {}} body={draft.body} setBody={() => {}}
        busy={false} onSave={() => {}} onRegenerate={() => {}} onApproveAndSend={() => {}} onReject={() => {}}
        onSwitchContact={onSwitchContact}
      />
    );
    expect(screen.getByText(/89% Fit/i)).toBeInTheDocument();
    expect(screen.getByText(/Active Hiring/i)).toBeInTheDocument();
    const switcher = screen.getByLabelText("Switch recipient contact");
    fireEvent.change(switcher, { target: { value: "ct-cto" } });
    expect(onSwitchContact).toHaveBeenCalledWith("ct-cto");
  });
});
