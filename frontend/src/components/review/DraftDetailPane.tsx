"use client";

import { useState } from "react";
import { AlignLeft, Edit3, Eye, RefreshCw, Save, Search, Send, X } from "lucide-react";
import type { EmailDraftItem } from "@/lib/types";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, StatusBadge, Textarea } from "@/components/ui/primitives";
import { DraftEvidencePanel } from "@/components/review/DraftEvidencePanel";

export function DraftDetailPane({
  draft,
  subject, setSubject, body, setBody,
  busy, onSave, onReformat, onRegenerate, onApproveAndSend, onReject,
  onUpdateContactEmail, onEnrichContactEmail,
}: {
  draft: EmailDraftItem;
  subject: string; setSubject: (s: string) => void;
  body: string; setBody: (s: string) => void;
  busy: boolean;
  onSave: () => void; onReformat?: () => void; onRegenerate: () => void;
  onApproveAndSend: () => void; onReject: () => void;
  onUpdateContactEmail?: (email: string) => void;
  onEnrichContactEmail?: () => void;
}) {
  const [viewMode, setViewMode] = useState<"preview" | "edit">("preview");
  const [emailInput, setEmailInput] = useState(draft.contact_email || "");
  const [editingEmail, setEditingEmail] = useState(false);
  const det = draft.audit_report?.deterministic;
  const isSent = draft.status === "SENT";
  return (
    <Card className="lg:col-span-2">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2 border-b border-border/70 pb-4">
        <div className="space-y-1.5">
          <CardTitle className="text-base">{draft.company_name} · {draft.contact_name} <span className="font-normal text-muted-foreground">({draft.contact_role})</span></CardTitle>
          {(draft.previously_sent_to_company || draft.previously_sent_to_person) && (
            <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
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
              <span className="text-[11px] text-muted-foreground">You can still send if you want to follow up in this campaign.</span>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span>To: <strong className="font-medium text-foreground">{draft.contact_email || "Missing email"}</strong></span>
            <StatusBadge status={draft.contact_email_status} />
            <span>· {draft.word_count} words</span>
            {onEnrichContactEmail && !isSent && (
              <button onClick={onEnrichContactEmail} disabled={busy} className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
                <Search className="h-3 w-3" /> Find Email
              </button>
            )}
            {onUpdateContactEmail && !isSent && (
              <button onClick={() => { setEmailInput(draft.contact_email || ""); setEditingEmail(!editingEmail); }} className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
                <Edit3 className="h-3 w-3" /> Edit Email
              </button>
            )}
          </div>
          {editingEmail && onUpdateContactEmail && (
            <div className="flex items-center gap-2 pt-1">
              <Input type="email" value={emailInput} onChange={(e) => setEmailInput(e.target.value)} placeholder="founder@company.com" className="h-8 max-w-xs text-xs" />
              <Button size="sm" variant="outline" onClick={() => { onUpdateContactEmail(emailInput); setEditingEmail(false); }} disabled={busy || !emailInput.includes("@")}>Save</Button>
            </div>
          )}
        </div>
        <StatusBadge status={draft.status} />
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs">
          {[
            ["Accuracy", draft.accuracy_score],
            ["Personalization", draft.personalization_score],
            ["Relevance", draft.relevance_score],
            ["Style", draft.style_score],
          ].map(([k, v]) => (
            <div key={String(k)} className="rounded border border-border p-2 text-center">
              <div className="text-muted-foreground">{k}</div>
              <div className="text-sm font-semibold">{Math.round(Number(v))}/100</div>
            </div>
          ))}
        </div>

        {det && det.violations.length > 0 && (
          <div className="rounded-md border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-700 dark:text-red-300">
            <p className="font-semibold">Deterministic Policy Violations:</p>
            <ul className="mt-1 list-disc pl-4 space-y-0.5">
              {det.violations.map((v, i) => <li key={i}>{v}</li>)}
            </ul>
          </div>
        )}

        {viewMode === "preview" ? (
          <div className="rounded-lg border border-border bg-muted/20 p-5 space-y-3">
            <div className="border-b border-border pb-2 text-xs space-y-1">
              <div><span className="text-muted-foreground">To:</span> <span className="font-medium">{draft.contact_name} &lt;{draft.contact_email || "missing"}&gt;</span></div>
              <div><span className="text-muted-foreground">Subject:</span> <span className="font-semibold text-sm text-foreground">{subject}</span></div>
            </div>
            <div className="whitespace-pre-wrap text-sm leading-relaxed font-sans text-foreground">{body}</div>
          </div>
        ) : (
          <>
            <div>
              <label className="text-xs font-medium">Subject</label>
              <Input value={subject} onChange={(e) => setSubject(e.target.value)} disabled={draft.status === "SENT"} className="mt-1" />
            </div>
            <div>
              <label className="text-xs font-medium">Email Body (Salutation, Body Paragraphs, Closing & Signature)</label>
              <Textarea rows={11} value={body} onChange={(e) => setBody(e.target.value)} disabled={draft.status === "SENT"} className="mt-1 font-sans leading-relaxed" />
            </div>
          </>
        )}

        <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-border/70">
          <Button variant="outline" size="sm" onClick={() => setViewMode(viewMode === "preview" ? "edit" : "preview")} disabled={isSent}>
            {viewMode === "preview" ? <><Edit3 className="h-3.5 w-3.5" /> Edit</> : <><Eye className="h-3.5 w-3.5" /> Preview</>}
          </Button>
          <Button variant="outline" size="sm" onClick={onSave} disabled={busy || isSent}>
            <Save className="h-3.5 w-3.5" /> Save Draft
          </Button>
          {onReformat && (
            <Button variant="outline" size="sm" onClick={onReformat} disabled={busy || isSent}>
              <AlignLeft className="h-3.5 w-3.5" /> Auto-Format
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={onRegenerate} disabled={busy || isSent}>
            <RefreshCw className="h-3.5 w-3.5" /> Regenerate
          </Button>
          <Button variant="ghost" size="sm" onClick={onReject} disabled={busy || isSent} className="text-rose-600 hover:text-rose-700 hover:bg-rose-500/10">
            <X className="h-3.5 w-3.5" /> Reject
          </Button>
          <Button size="sm" onClick={onApproveAndSend} disabled={busy || isSent || !draft.contact_email} className="ml-auto">
            <Send className="h-3.5 w-3.5" /> {isSent ? "Sent" : "Approve & Send"}
          </Button>
        </div>

        <DraftEvidencePanel sourceUrls={draft.source_urls} candidateRefs={draft.candidate_evidence_refs} />
      </CardContent>
    </Card>
  );
}
