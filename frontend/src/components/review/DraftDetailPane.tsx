"use client";

import { useState } from "react";
import { AlignLeft, Check, Edit3, ExternalLink, Eye, RefreshCw, Search, Send, X } from "lucide-react";
import type { EmailDraftItem } from "@/lib/types";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, StatusBadge, Textarea } from "@/components/ui/primitives";

export function DraftDetailPane({
  draft,
  subject, setSubject, body, setBody,
  busy, onSave, onReformat, onRegenerate, onApprove, onReject, onSend,
  onUpdateContactEmail, onEnrichContactEmail,
}: {
  draft: EmailDraftItem;
  subject: string; setSubject: (s: string) => void;
  body: string; setBody: (s: string) => void;
  busy: boolean;
  onSave: () => void; onReformat?: () => void; onRegenerate: () => void;
  onApprove: () => void; onReject: () => void; onSend: () => void;
  onUpdateContactEmail?: (email: string) => void;
  onEnrichContactEmail?: () => void;
}) {
  const [viewMode, setViewMode] = useState<"preview" | "edit">("preview");
  const [emailInput, setEmailInput] = useState(draft.contact_email || "");
  const [editingEmail, setEditingEmail] = useState(false);
  const det = draft.audit_report?.deterministic;
  return (
    <Card className="lg:col-span-2">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2">
        <div className="space-y-1">
          <CardTitle>{draft.company_name} · {draft.contact_name} ({draft.contact_role})</CardTitle>
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span>To: <strong className="text-foreground">{draft.contact_email || "Missing recipient email"}</strong></span>
            <StatusBadge status={draft.contact_email_status} />
            <span>· Words: {draft.word_count} · Retries: {draft.regeneration_count}</span>
            {onEnrichContactEmail && draft.status !== "SENT" && (
              <button onClick={onEnrichContactEmail} disabled={busy} className="inline-flex items-center gap-1 text-primary hover:underline">
                <Search className="h-3 w-3" /> Find Email
              </button>
            )}
            {onUpdateContactEmail && draft.status !== "SENT" && (
              <button onClick={() => { setEmailInput(draft.contact_email || ""); setEditingEmail(!editingEmail); }} className="inline-flex items-center gap-1 text-primary hover:underline">
                <Edit3 className="h-3 w-3" /> Edit Email
              </button>
            )}
          </div>
          {editingEmail && onUpdateContactEmail && (
            <div className="flex items-center gap-2 pt-1">
              <Input type="email" value={emailInput} onChange={(e) => setEmailInput(e.target.value)} placeholder="founder@company.com" className="h-7 max-w-xs text-xs" />
              <Button size="sm" variant="outline" onClick={() => { onUpdateContactEmail(emailInput); setEditingEmail(false); }} disabled={busy || !emailInput.includes("@")}>Save</Button>
            </div>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setViewMode(viewMode === "preview" ? "edit" : "preview")}>
            {viewMode === "preview" ? <><Edit3 className="h-3.5 w-3.5" /> Edit</> : <><Eye className="h-3.5 w-3.5" /> Preview</>}
          </Button>
          <StatusBadge status={draft.status} />
        </div>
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

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={onSave} disabled={busy || draft.status === "SENT"}>Save Edit</Button>
          {onReformat && <Button variant="outline" size="sm" onClick={onReformat} disabled={busy || draft.status === "SENT"}><AlignLeft className="h-3.5 w-3.5" /> Auto-Format</Button>}
          <Button variant="outline" size="sm" onClick={onRegenerate} disabled={busy || draft.status === "SENT"}><RefreshCw className="h-3.5 w-3.5" /> Regenerate</Button>
          <Button variant="secondary" size="sm" onClick={onApprove} disabled={busy || draft.status === "SENT"}><Check className="h-3.5 w-3.5" /> Approve</Button>
          <Button variant="ghost" size="sm" onClick={onReject} disabled={busy || draft.status === "SENT"}><X className="h-3.5 w-3.5 text-red-500" /> Reject</Button>
          <Button size="sm" onClick={onSend} disabled={busy || draft.status !== "APPROVED"}><Send className="h-3.5 w-3.5" /> Send Approved Email</Button>
        </div>

        <div className="grid gap-3 pt-2 sm:grid-cols-2 text-xs">
          <div className="rounded-md border border-border p-3 space-y-1.5">
            <p className="font-semibold">Verified Source Links</p>
            {draft.source_urls.length === 0 ? <p className="text-muted-foreground">None linked</p> : draft.source_urls.map((u) => (
              <a key={u} href={u} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-primary underline truncate">
                <ExternalLink className="h-3 w-3 shrink-0" />{u}
              </a>
            ))}
          </div>
          <div className="rounded-md border border-border p-3 space-y-1.5">
            <p className="font-semibold">Candidate Resume Evidence</p>
            {draft.candidate_evidence_refs.length === 0 ? <p className="text-muted-foreground">None linked</p> : (
              <div className="flex flex-wrap gap-1">{draft.candidate_evidence_refs.map((r, i) => <Badge key={i} tone="blue">{r}</Badge>)}</div>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
