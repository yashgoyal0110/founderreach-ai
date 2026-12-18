"use client";

import { Check, ExternalLink, RefreshCw, Send, X } from "lucide-react";
import type { EmailDraftItem } from "@/lib/types";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, StatusBadge, Textarea } from "@/components/ui/primitives";

export function DraftDetailPane({
  draft,
  subject, setSubject, body, setBody,
  busy, onSave, onRegenerate, onApprove, onReject, onSend,
}: {
  draft: EmailDraftItem;
  subject: string; setSubject: (s: string) => void;
  body: string; setBody: (s: string) => void;
  busy: boolean;
  onSave: () => void; onRegenerate: () => void;
  onApprove: () => void; onReject: () => void; onSend: () => void;
}) {
  const det = draft.audit_report?.deterministic;
  return (
    <Card className="lg:col-span-2">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2">
        <div>
          <CardTitle>{draft.company_name} · {draft.contact_name} ({draft.contact_role})</CardTitle>
          <p className="text-xs text-muted-foreground mt-0.5">
            To: {draft.contact_email || "Missing recipient email"}{" "}
            <StatusBadge status={draft.contact_email_status} /> · Words: {draft.word_count} · Retries: {draft.regeneration_count}
          </p>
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

        <div>
          <label className="text-xs font-medium">Subject</label>
          <Input value={subject} onChange={(e) => setSubject(e.target.value)} disabled={draft.status === "SENT"} className="mt-1" />
        </div>
        <div>
          <label className="text-xs font-medium">Email Body</label>
          <Textarea rows={9} value={body} onChange={(e) => setBody(e.target.value)} disabled={draft.status === "SENT"} className="mt-1 font-sans leading-relaxed" />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={onSave} disabled={busy || draft.status === "SENT"}>Save Edit</Button>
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
