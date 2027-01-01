"use client";

import { AlertTriangle, CheckCircle2, Clock, RefreshCw, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, StatusBadge } from "@/components/ui/primitives";
import { InlineLoader } from "@/components/ui/KestrelLoader";

export interface ComposeRecipientCheck {
  field: "to" | "cc" | "bcc";
  raw: string;
  display_name: string;
  email: string;
  domain: string;
  syntax_valid: boolean;
  mx_valid: boolean;
  suppressed: boolean;
  suppression_reason: string | null;
  previously_bounced: boolean;
  bounce_diagnostic: string | null;
  previously_sent_to_person: boolean;
  previously_sent_to_person_count: number;
  previously_sent_to_company: boolean;
  previously_sent_to_company_count: number;
  is_role_inbox: boolean;
  status: "ok" | "warning" | "blocked";
  notes: string[];
}

export interface ComposePreflightReport {
  can_send: boolean;
  blockers: string[];
  warnings: string[];
  mailbox: {
    email_address?: string;
    owner_name?: string;
    provider?: string;
    status?: string;
    used_24h?: number;
    cap_24h?: number;
    remaining_24h?: number;
    bounced_24h?: number;
    used_1h?: number;
    cap_1h?: number;
    used_1m?: number;
    cap_1m?: number;
    cooldown_active?: boolean;
    bounce_guard_active?: boolean;
    quota_ok?: boolean;
    quota_error?: string | null;
    required_sends?: number;
  };
  recipients: ComposeRecipientCheck[];
  content: {
    word_count: number;
    char_count: number;
    subject_ok: boolean;
    body_ok: boolean;
    has_em_dash: boolean;
    has_next_week: boolean;
    forbidden_phrases_found: string[];
    layout_notes: string[];
    links_count: number;
    has_resume_tracking: boolean;
  };
}

export interface RecentCustomSendItem {
  id: string;
  sender_email: string;
  recipient_email: string;
  subject: string;
  delivery_status: string;
  provider_message_id: string | null;
  sent_at: string;
}


function RecipientCheckRows({ recipients }: { recipients: ComposeRecipientCheck[] }) {
  if (recipients.length === 0) return null;
  return (
    <div className="space-y-1.5">
      <div className="font-semibold text-foreground">Recipient Checks ({recipients.length})</div>
      {recipients.map((r) => (
        <div key={`${r.field}-${r.raw}`} className="rounded-lg border border-border px-2.5 py-2 space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-1.5">
            <span className="font-medium truncate">
              <span className="uppercase text-[10px] text-muted-foreground mr-1">{r.field}:</span>
              {r.email}
            </span>
            <div className="flex items-center gap-1">
              <Badge tone={r.mx_valid ? "green" : "red"}>{r.mx_valid ? "MX OK" : "No MX"}</Badge>
              {r.previously_sent_to_person && <Badge tone="amber">Sent {r.previously_sent_to_person_count}×</Badge>}
              {r.suppressed && <Badge tone="red">Suppressed</Badge>}
              {r.previously_bounced && <Badge tone="red">Bounced</Badge>}
            </div>
          </div>
          {r.notes.length > 0 && <div className="text-[11px] text-muted-foreground">{r.notes.join(" · ")}</div>}
        </div>
      ))}
    </div>
  );
}

function RecentCustomSendsCard({ recentSends }: { recentSends: RecentCustomSendItem[] }) {
  if (recentSends.length === 0) return null;
  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-muted-foreground" />
          <CardTitle>Recent Custom Emails</CardTitle>
        </div>
      </CardHeader>
      <CardContent className="space-y-2 text-xs">
        {recentSends.slice(0, 6).map((item) => (
          <div key={item.id} className="rounded-lg border border-border px-3 py-2 space-y-0.5">
            <div className="flex items-center justify-between gap-2">
              <span className="font-medium truncate">{item.recipient_email}</span>
              <StatusBadge status={item.delivery_status} />
            </div>
            <div className="truncate text-muted-foreground">{item.subject}</div>
            <div className="text-[10px] text-muted-foreground/80">
              From {item.sender_email} · {new Date(item.sent_at).toLocaleString()}
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}


export function ComposeChecksPanel({
  report,
  checking,
  onRunChecks,
  recentSends,
}: {
  report: ComposePreflightReport | null;
  checking: boolean;
  onRunChecks: () => void;
  recentSends: RecentCustomSendItem[];
}) {
  const mb = report?.mailbox;
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-primary" />
              <CardTitle>Pre-Send Safety Checks</CardTitle>
            </div>
            <Button type="button" variant="outline" size="sm" onClick={onRunChecks} disabled={checking}>
              {checking ? <InlineLoader /> : <RefreshCw className="h-3.5 w-3.5" />}
              Run Checks
            </Button>
          </div>
          <CardDescription>
            Live DNS MX, suppression &amp; bounce history, prior-contact lookup, Gmail rolling-24h/1h quota, and copy checks.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3.5 text-xs">
          {report ? (
            <>
              <div className="flex items-center justify-between rounded-lg border border-border bg-muted/35 px-3 py-2">
                <span className="font-medium">Overall Readiness</span>
                {report.can_send ? (
                  <Badge tone={report.warnings.length > 0 ? "amber" : "green"}>
                    {report.warnings.length > 0 ? `Ready (${report.warnings.length} advisory)` : "All Checks Passed"}
                  </Badge>
                ) : (
                  <Badge tone="red">{report.blockers.length} Blocker{report.blockers.length === 1 ? "" : "s"}</Badge>
                )}
              </div>

              {mb?.email_address && (
                <div className="rounded-lg border border-border p-3 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-foreground">Gmail / Mailbox Quota</span>
                    <Badge tone={mb.quota_ok ? "green" : "red"}>{mb.quota_ok ? "Within Safe Limits" : "Limit Reached"}</Badge>
                  </div>
                  <div className="grid grid-cols-3 gap-2 pt-1 text-[11px]">
                    <div className="rounded-md bg-muted/50 px-2 py-1.5">
                      <div className="text-muted-foreground">Rolling 24h</div>
                      <div className="font-semibold tabular-nums">{mb.used_24h ?? 0} / {mb.cap_24h ?? 45}</div>
                    </div>
                    <div className="rounded-md bg-muted/50 px-2 py-1.5">
                      <div className="text-muted-foreground">Last 1h</div>
                      <div className="font-semibold tabular-nums">{mb.used_1h ?? 0} / {mb.cap_1h ?? 20}</div>
                    </div>
                    <div className="rounded-md bg-muted/50 px-2 py-1.5">
                      <div className="text-muted-foreground">24h Bounces</div>
                      <div className="font-semibold tabular-nums">{mb.bounced_24h ?? 0}</div>
                    </div>
                  </div>
                </div>
              )}

              <RecipientCheckRows recipients={report.recipients} />

              {report.blockers.length > 0 && (
                <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-rose-800 dark:text-rose-300 space-y-1">
                  <div className="flex items-center gap-1.5 font-semibold">
                    <XCircle className="h-3.5 w-3.5 shrink-0" /> Must Resolve Before Sending
                  </div>
                  <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
                    {report.blockers.map((b, i) => <li key={i}>{b}</li>)}
                  </ul>
                </div>
              )}

              {report.warnings.length > 0 && (
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-amber-800 dark:text-amber-300 space-y-1">
                  <div className="flex items-center gap-1.5 font-semibold">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" /> Advisory Notes (Non-Blocking)
                  </div>
                  <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
                    {report.warnings.map((w, i) => <li key={i}>{w}</li>)}
                  </ul>
                </div>
              )}

              {report.can_send && report.warnings.length === 0 && (
                <div className="flex items-center gap-2 rounded-lg border border-emerald-600/25 bg-emerald-600/10 px-3 py-2 text-emerald-800 dark:text-emerald-300">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  <span>MX verified, recipient clear, and mailbox pacing healthy ({report.content.word_count} words).</span>
                </div>
              )}
            </>
          ) : (
            <div className="flex items-center gap-2 text-muted-foreground py-2">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span>Enter recipient(s), subject, and body to run live preflight checks.</span>
            </div>
          )}
        </CardContent>
      </Card>

      <RecentCustomSendsCard recentSends={recentSends} />
    </div>
  );
}

