import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import LandingPage from "@/app/page";
import EmailReviewPage from "@/app/(app)/review/page";
import { AdminUsersCard } from "@/components/admin/AdminUsersCard";
import { ComposeChecksPanel } from "@/components/admin/ComposeChecksPanel";
import { SidebarNav } from "@/components/layout/SidebarNav";
import { DraftDetailPane } from "@/components/review/DraftDetailPane";
import { ResumeProfileEditor } from "@/components/resumes/ResumeProfileEditor";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { CustomSelect } from "@/components/ui/CustomSelect";
import { TagInput } from "@/components/ui/TagInput";
import { KestrelLoader } from "@/components/ui/KestrelLoader";
import { filterAndSortDrafts, pickNextAwaitingDraft } from "@/lib/draft-queue";
import type { CandidateProfile, EmailDraftItem } from "@/lib/types";

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>{children}</a>
  ),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/compose",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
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

  it("renders navigable People pills and Send to Multiple personalized workflow in DraftDetailPane", () => {
    const onSwitchContact = vi.fn();
    const onSendMultiple = vi.fn();
    const draft: EmailDraftItem = {
      id: "d-sw", campaign_id: "c1", company_id: "co1", contact_id: "ct-ceo",
      company_name: "Spade", company_website: "https://spade.example.com",
      contact_name: "Oban CEO", contact_role: "CEO", contact_email: "oban@spade.example.com",
      contact_email_status: "verified", fit_score: 89, has_active_hiring: true, is_role_inbox: false,
      alternate_contacts: [
        { id: "ct-ceo", full_name: "Oban CEO", role_title: "CEO", email: "oban@spade.example.com", email_verification_status: "verified", is_current: true },
        { id: "ct-cto", full_name: "Cooper CTO", role_title: "CTO", email: "cooper@spade.example.com", email_verification_status: "verified", is_current: false },
        { id: "ct-hr", full_name: "Maya Talent", role_title: "Talent Acquisition", email: "maya@spade.example.com", email_verification_status: "verified", is_current: false },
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
        onSwitchContact={onSwitchContact} onSendMultiple={onSendMultiple}
      />
    );
    expect(screen.getByText(/89% Fit/i)).toBeInTheDocument();
    expect(screen.getByText(/Active Hiring/i)).toBeInTheDocument();

    // 1-click person pill switching
    fireEvent.click(screen.getByRole("button", { name: /Cooper CTO/i }));
    expect(onSwitchContact).toHaveBeenCalledWith("ct-cto");

    // Open Send to Multiple drawer and trigger multi-person personalized send
    fireEvent.click(screen.getByRole("button", { name: /Send to Multiple \(3\)/i }));
    expect(screen.getByText(/Hi Cooper,/i)).toBeInTheDocument();
    expect(screen.getByText(/Hi Maya,/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Send to 3 People/i }));
    expect(onSendMultiple).toHaveBeenCalledWith(["ct-ceo", "ct-cto", "ct-hr"], false);
  });

  it("lands on Awaiting + Unique Only by default on Email Review page", async () => {
    const sampleDrafts: EmailDraftItem[] = [
      {
        id: "d-sent", campaign_id: "c1", company_id: "co-sent", contact_id: "ct-sent",
        company_name: "AlreadySentCo", company_website: "https://sent.example.com",
        contact_name: "Sent Founder", contact_role: "CEO", contact_email: "f@sent.example.com",
        contact_email_status: "verified", subject: "Sent subj", body: "Hi Sent,\n\nNote.\n\nBest,\nAlex",
        word_count: 50, suggested_cta: "", personalization_evidence: [], candidate_evidence_refs: [], source_urls: [],
        audit_passed: true, accuracy_score: 90, personalization_score: 90, relevance_score: 90, style_score: 90,
        audit_report: {}, regeneration_count: 0, status: "SENT", created_at: "2026-12-25T15:00:00Z", updated_at: "2026-12-25T15:00:00Z",
      },
      {
        id: "d-dup", campaign_id: "c1", company_id: "co-dup", contact_id: "ct-dup",
        company_name: "PreviouslyContactedCo", company_website: "https://dup.example.com",
        contact_name: "Dup Founder", contact_role: "CEO", contact_email: "f@dup.example.com",
        contact_email_status: "verified", subject: "Dup subj", body: "Hi Dup,\n\nNote.\n\nBest,\nAlex",
        word_count: 50, suggested_cta: "", personalization_evidence: [], candidate_evidence_refs: [], source_urls: [],
        audit_passed: true, accuracy_score: 90, personalization_score: 90, relevance_score: 90, style_score: 90,
        audit_report: {}, regeneration_count: 0, status: "AWAITING_APPROVAL", created_at: "2026-12-25T14:00:00Z", updated_at: "2026-12-25T14:00:00Z",
        previously_sent_to_company: true, previously_sent_to_person: false,
      },
      {
        id: "d-unique", campaign_id: "c1", company_id: "co-uniq", contact_id: "ct-uniq",
        company_name: "FreshUniqueAI", company_website: "https://fresh.example.com",
        contact_name: "Fresh CTO", contact_role: "CTO", contact_email: "cto@fresh.example.com",
        contact_email_status: "verified", subject: "Fresh subj", body: "Hi Fresh,\n\nUnique note.\n\nBest,\nAlex",
        word_count: 55, suggested_cta: "", personalization_evidence: [], candidate_evidence_refs: [], source_urls: [],
        audit_passed: true, accuracy_score: 94, personalization_score: 92, relevance_score: 93, style_score: 91,
        audit_report: {}, regeneration_count: 0, status: "AWAITING_APPROVAL", created_at: "2026-12-25T13:00:00Z", updated_at: "2026-12-25T13:00:00Z",
        previously_sent_to_company: false, previously_sent_to_person: false,
      },
      {
        id: "d-no-email", campaign_id: "c1", company_id: "co-missing", contact_id: "ct-missing",
        company_name: "StealthNoEmailCo", company_website: "https://stealth.example.com",
        contact_name: "Stealth Founder", contact_role: "Founder", contact_email: null,
        contact_email_status: "missing", subject: "Stealth subj", body: "Hi Stealth,\n\nNote.\n\nBest,\nAlex",
        word_count: 50, suggested_cta: "", personalization_evidence: [], candidate_evidence_refs: [], source_urls: [],
        audit_passed: true, accuracy_score: 90, personalization_score: 90, relevance_score: 90, style_score: 90,
        audit_report: {}, regeneration_count: 0, status: "AWAITING_APPROVAL", created_at: "2026-12-25T16:00:00Z", updated_at: "2026-12-25T16:00:00Z",
        previously_sent_to_company: false, previously_sent_to_person: false,
      },
      {
        id: "d-guessed", campaign_id: "c1", company_id: "co-guess", contact_id: "ct-guess",
        company_name: "GuessedPatternCo", company_website: "https://agility.example.com",
        contact_name: "Peggy CEO", contact_role: "CEO", contact_email: "peggy@agility.example.com",
        contact_email_status: "unverified", subject: "Guessed subj", body: "Hi Peggy,\n\nNote.\n\nBest,\nAlex",
        word_count: 50, suggested_cta: "", personalization_evidence: [], candidate_evidence_refs: [], source_urls: [],
        audit_passed: true, accuracy_score: 90, personalization_score: 90, relevance_score: 90, style_score: 90,
        audit_report: {}, regeneration_count: 0, status: "AWAITING_APPROVAL", created_at: "2026-12-25T17:00:00Z", updated_at: "2026-12-25T17:00:00Z",
        previously_sent_to_company: false, previously_sent_to_person: false,
      },
    ];

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      text: async () => JSON.stringify(sampleDrafts),
    }));

    render(<EmailReviewPage />);

    await waitFor(() => {
      expect(screen.getAllByText("FreshUniqueAI").length).toBeGreaterThan(0);
    });
    expect(screen.queryByText("PreviouslyContactedCo")).not.toBeInTheDocument();
    expect(screen.queryByText("AlreadySentCo")).not.toBeInTheDocument();
    expect(screen.queryByText("StealthNoEmailCo")).not.toBeInTheDocument();
    // Unverified guessed email is separated into Guessed bucket, keeping Awaiting strictly verified
    expect(screen.queryByText("GuessedPatternCo")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Guessed/i }));
    await waitFor(() => {
      expect(screen.getAllByText("GuessedPatternCo").length).toBeGreaterThan(0);
    });
    expect(screen.getByText(/Guessed pattern address:/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /No Email/i }));
    await waitFor(() => {
      expect(screen.getAllByText("StealthNoEmailCo").length).toBeGreaterThan(0);
    });
    expect(screen.queryByText("FreshUniqueAI")).not.toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("supports custom dropdown option selection and sign-out confirmation dialog", () => {
    const onChange = vi.fn();
    render(
      <CustomSelect
        ariaLabel="Remote Preference"
        value="any"
        onChange={onChange}
        options={[
          { value: "any", label: "Any (Remote / Onsite / Hybrid)" },
          { value: "remote", label: "Remote Preferred" },
        ]}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: /Remote Preference/i }));
    fireEvent.click(screen.getByRole("option", { name: /Remote Preferred/i }));
    expect(onChange).toHaveBeenCalledWith("remote");

    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(
      <ConfirmDialog
        open={true}
        title="Sign out of Kestrel?"
        description="You will be signed out on this browser."
        confirmLabel="Sign out"
        cancelLabel="Stay signed in"
        onConfirm={onConfirm}
        onCancel={onCancel}
      />
    );
    expect(screen.getByText(/Sign out of Kestrel\?/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Stay signed in/i }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: /^Sign out$/i }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("shows Compose Email in SidebarNav only for super_admin and renders live pre-send checks", () => {
    const { rerender } = render(
      <SidebarNav
        user={{ id: "u1", email: "user@example.com", full_name: "Standard User", role: "user", workspace_id: "w1", workspace_name: "WS" }}
        onLogout={() => {}}
      />
    );
    expect(screen.queryByRole("link", { name: /Compose Email/i })).not.toBeInTheDocument();

    rerender(
      <SidebarNav
        user={{ id: "u2", email: "admin@example.com", full_name: "Super Admin", role: "super_admin", workspace_id: "w1", workspace_name: "WS" }}
        onLogout={() => {}}
      />
    );
    expect(screen.getByRole("link", { name: /Compose Email/i })).toHaveAttribute("href", "/compose");

    const onRunChecks = vi.fn();
    render(
      <ComposeChecksPanel
        checking={false}
        onRunChecks={onRunChecks}
        recentSends={[]}
        report={{
          can_send: true,
          blockers: [],
          warnings: ["kaisin@iwonderlabs.com was previously emailed (2x) in this workspace."],
          mailbox: {
            email_address: "bhadoriashikha2003@gmail.com",
            quota_ok: true,
            used_24h: 3,
            cap_24h: 45,
            used_1h: 1,
            cap_1h: 20,
            bounced_24h: 0,
          },
          recipients: [
            {
              field: "to",
              raw: "kaisin@iwonderlabs.com",
              display_name: "Kaisin",
              email: "kaisin@iwonderlabs.com",
              domain: "iwonderlabs.com",
              syntax_valid: true,
              mx_valid: true,
              suppressed: false,
              suppression_reason: null,
              previously_bounced: false,
              bounce_diagnostic: null,
              previously_sent_to_person: true,
              previously_sent_to_person_count: 2,
              previously_sent_to_company: true,
              previously_sent_to_company_count: 2,
              is_role_inbox: false,
              status: "warning",
              notes: ["Previously emailed 2x in this workspace."],
            },
          ],
          content: {
            word_count: 38,
            char_count: 210,
            subject_ok: true,
            body_ok: true,
            has_em_dash: false,
            has_next_week: false,
            forbidden_phrases_found: [],
            layout_notes: [],
            links_count: 0,
            has_resume_tracking: false,
          },
        }}
      />
    );
    expect(screen.getByText(/Within Safe Limits/i)).toBeInTheDocument();
    expect(screen.getByText("MX OK")).toBeInTheDocument();
    expect(screen.getByText(/Sent 2×/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Run Checks/i }));
    expect(onRunChecks).toHaveBeenCalledTimes(1);
  });
});
