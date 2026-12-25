"use client";

import { useState } from "react";
import { AlignLeft, CheckCircle2, Edit3, ExternalLink, Eye, RefreshCw, Save, Search, Send, ShieldAlert, X } from "lucide-react";
import type { EmailDraftItem } from "@/lib/types";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, StatusBadge, Textarea } from "@/components/ui/primitives";
import { InlineLoader } from "@/components/ui/KestrelLoader";
import { DraftEvidencePanel } from "@/components/review/DraftEvidencePanel";

export function DraftDetailPane({
  draft,
  subject, setSubject, body, setBody,
  busy, onSave, onReformat, onRegenerate, onApproveAndSend, onReject,
  onSendFollowup,
  onUpdateContactEmail, onEnrichContactEmail, onSwitchContact,
}: {
  draft: EmailDraftItem;
  subject: string; setSubject: (s: string) => void;
  body: string; setBody: (s: string) => void;
  busy: boolean;
  onSave: () => void; onReformat?: () => void; onRegenerate: () => void;
  onApproveAndSend: () => void; onReject: () => void;
  onSendFollowup?: () => void;
  onUpdateContactEmail?: (email: string) => void;
  onEnrichContactEmail?: () => void;
  onSwitchContact?: (contactId: string) => void;
}) {
  const [viewMode, setViewMode] = useState<"preview" | "edit">("preview");
  const [emailInput, setEmailInput] = useState(draft.contact_email || "");
  const [editingEmail, setEditingEmail] = useState(false);
  const det = draft.audit_report?.deterministic;
  const isSent = draft.status === "SENT";
  return (
    <Card className="overflow-hidden">
      <CardHeader className="space-y-3 border-b border-border/70 bg-muted/15 px-6 py-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle className="text-base font-semibold tracking-tight">{draft.company_name}</CardTitle>
              {draft.company_website && (
                <a href={draft.company_website} target="_blank" rel="noreferrer" title={draft.company_website} className="text-muted-foreground hover:text-primary">
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
              <span className="text-muted-foreground/50">·</span>
              <span className="text-sm font-medium text-foreground">{draft.contact_name}</span>
              <span className="text-xs text-muted-foreground">({draft.contact_role})</span>
              {typeof draft.fit_score === "number" && (
                <span className="inline-flex items-center rounded-md border border-primary/25 bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary tabular-nums">
                  {Math.round(draft.fit_score)}% Fit
                </span>
              )}
              {draft.has_active_hiring && (
                <span className="inline-flex items-center rounded-md border border-emerald-700/20 bg-emerald-700/10 px-2 py-0.5 text-[11px] font-medium text-emerald-800 dark:text-emerald-300">
                  Active Hiring
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <span>To: <strong className="font-medium text-foreground">{draft.contact_email || "Missing email"}</strong></span>
              <StatusBadge status={draft.contact_email_status} />
              {draft.is_role_inbox && <StatusBadge status="ROLE_INBOX" />}
              {onEnrichContactEmail && !isSent && (
                <button type="button" onClick={onEnrichContactEmail} disabled={busy} className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
                  <Search className="h-3 w-3" /> Find Email
                </button>
              )}
              {onUpdateContactEmail && !isSent && (
                <button type="button" onClick={() => { setEmailInput(draft.contact_email || ""); setEditingEmail(!editingEmail); }} className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
                  <Edit3 className="h-3 w-3" /> Edit Email
                </button>
              )}
              {onSwitchContact && !isSent && draft.alternate_contacts && draft.alternate_contacts.length > 1 && (
                <label className="inline-flex items-center gap-1.5 text-xs">
                  <span className="text-muted-foreground">Switch person:</span>
                  <select
                    aria-label="Switch recipient contact"
                    value={draft.contact_id}
                    disabled={busy}
                    onChange={(e) => {
                      if (e.target.value && e.target.value !== draft.contact_id) {
                        onSwitchContact(e.target.value);
                      }
                    }}
                    className="h-7 rounded-md border border-border bg-background px-2 text-xs text-foreground focus:border-primary/60 focus:outline-none"
                  >
                    {draft.alternate_contacts.map((ct) => (
                      <option key={ct.id} value={ct.id}>
                        {ct.full_name} ({ct.role_title}){ct.email ? ` · ${ct.email}` : " · no email"}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          </div>

          <StatusBadge status={draft.status} />
        </div>

        {(draft.previously_sent_to_company || draft.previously_sent_to_person) && (
          <div className="flex flex-wrap items-center gap-1.5">
            {draft.previously_sent_to_company && (
              <span className="inline-flex items-center rounded-full border border-amber-500/35 bg-amber-500/12 px-2.5 py-0.5 text-[11px] font-medium text-amber-800 dark:text-amber-300">
                Previously Sent · Company{draft.previously_sent_to_company_count && draft.previously_sent_to_company_count > 1 ? ` (${draft.previously_sent_to_company_count}×)` : ""}
              </span>
            )}
            {draft.previously_sent_to_person && (
              <span className="inline-flex items-center rounded-full border border-orange-500/35 bg-orange-500/12 px-2.5 py-0.5 text-[11px] font-medium text-orange-800 dark:text-orange-300">
                Previously Sent · Person{draft.previously_sent_to_person_count && draft.previously_sent_to_person_count > 1 ? ` (${draft.previously_sent_to_person_count}×)` : ""}
              </span>
            )}
            <span className="text-[11px] text-muted-foreground">You can still send if you want to reach out again.</span>
          </div>
        )}

        {editingEmail && onUpdateContactEmail && (
          <div className="flex items-center gap-2 pt-0.5">
            <Input type="email" value={emailInput} onChange={(e) => setEmailInput(e.target.value)} placeholder="founder@company.com" className="h-8 max-w-xs text-xs" />
            <Button size="sm" variant="outline" onClick={() => { onUpdateContactEmail(emailInput); setEditingEmail(false); }} disabled={busy || !emailInput.includes("@")}>Save</Button>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted-foreground pt-0.5">
          <span className={`inline-flex items-center gap-1 font-medium ${draft.audit_passed ? "text-emerald-700 dark:text-emerald-400" : "text-amber-700 dark:text-amber-400"}`}>
            {draft.audit_passed ? <CheckCircle2 className="h-3.5 w-3.5" /> : <ShieldAlert className="h-3.5 w-3.5" />}
            {draft.audit_passed ? "Audit Passed" : "Needs Review"}
          </span>
          <span>Accuracy <strong className="text-foreground tabular-nums">{Math.round(draft.accuracy_score)}</strong></span>
          <span>Personalization <strong className="text-foreground tabular-nums">{Math.round(draft.personalization_score)}</strong></span>
          <span>Relevance <strong className="text-foreground tabular-nums">{Math.round(draft.relevance_score)}</strong></span>
          <span>Style <strong className="text-foreground tabular-nums">{Math.round(draft.style_score)}</strong></span>
          <span className="ml-auto tabular-nums">{draft.word_count} words</span>
        </div>
      </CardHeader>
      <CardContent className="space-y-4 px-6 py-5">
        {det && det.violations.length > 0 && (
          <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-700 dark:text-rose-300">
            <p className="font-semibold">Policy Violations</p>
            <ul className="mt-1 list-disc pl-4 space-y-0.5">
              {det.violations.map((v, i) => <li key={i}>{v}</li>)}
            </ul>
          </div>
        )}

        {viewMode === "preview" ? (
          <div className="rounded-xl border border-border/80 bg-background px-6 py-5 space-y-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
            <div className="border-b border-border/60 pb-3">
              <div className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">Subject</div>
              <div className="mt-0.5 text-[15px] font-semibold tracking-tight text-foreground">{subject}</div>
            </div>
            <div className="whitespace-pre-wrap text-[14.5px] leading-7 font-sans text-foreground/95">{body}</div>
          </div>
        ) : (
          <div className="space-y-3 rounded-xl border border-border/80 bg-background p-5">
            <div>
              <label className="text-xs font-medium text-muted-foreground">Subject</label>
              <Input value={subject} onChange={(e) => setSubject(e.target.value)} disabled={isSent} className="mt-1" />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Email Body</label>
              <Textarea rows={11} value={body} onChange={(e) => setBody(e.target.value)} disabled={isSent} className="mt-1 font-sans text-sm leading-relaxed" />
            </div>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 pt-1">
          <Button variant="outline" size="sm" onClick={() => setViewMode(viewMode === "preview" ? "edit" : "preview")} disabled={isSent}>
            {viewMode === "preview" ? <><Edit3 className="h-3.5 w-3.5" /> Edit</> : <><Eye className="h-3.5 w-3.5" /> Preview</>}
          </Button>
          <Button variant="outline" size="sm" onClick={onSave} disabled={busy || isSent}>
            <Save className="h-3.5 w-3.5" /> Save Draft
          </Button>
          {onReformat && (
            <Button variant="ghost" size="sm" onClick={onReformat} disabled={busy || isSent}>
              <AlignLeft className="h-3.5 w-3.5" /> Auto-Format
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={onRegenerate} disabled={busy || isSent}>
            <RefreshCw className="h-3.5 w-3.5" /> Regenerate
          </Button>
          <div className="ml-auto flex items-center gap-2">
            {isSent && onSendFollowup && (
              <Button variant="outline" size="sm" onClick={onSendFollowup} disabled={busy}>
                {busy ? <InlineLoader /> : <Send className="h-3.5 w-3.5" />} Send Follow-Up
              </Button>
            )}
            {!isSent && (
              <Button variant="ghost" size="sm" onClick={onReject} disabled={busy} className="text-rose-600 hover:text-rose-700 hover:bg-rose-500/10">
                <X className="h-3.5 w-3.5" /> Reject
              </Button>
            )}
            <Button size="sm" onClick={onApproveAndSend} disabled={busy || isSent || !draft.contact_email}>
              {busy && !isSent ? <InlineLoader /> : <Send className="h-3.5 w-3.5" />} {isSent ? "Sent" : "Approve & Send"}
            </Button>
          </div>
        </div>

        <DraftEvidencePanel sourceUrls={draft.source_urls} candidateRefs={draft.candidate_evidence_refs} />
      </CardContent>
    </Card>
  );
}
