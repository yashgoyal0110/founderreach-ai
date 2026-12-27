"use client";

import { CheckCircle2, Search, Send } from "lucide-react";
import { Button, Card, CardContent, CardHeader, CardTitle, EmptyState, Input, StatusBadge } from "@/components/ui/primitives";
import { InlineLoader, KestrelLoader } from "@/components/ui/KestrelLoader";

export interface SentItem {
  id: string;
  campaign_id: string | null;
  sender_email: string;
  recipient_email: string;
  contact_name?: string;
  company_name?: string;
  subject: string;
  provider: string;
  provider_message_id: string | null;
  delivery_status: string;
  error_message: string | null;
  sequence_step: number;
  sent_at: string;
  has_reply?: boolean;
  is_suppressed?: boolean;
  followup_count?: number;
  last_activity_at?: string | null;
  can_followup?: boolean;
  followup_block_reason?: string | null;
}

export type SentRowFilter = "ALL" | "ELIGIBLE" | "BOUNCED" | "REPLIED" | "FOLLOWUPS";

interface Props {
  rows: SentItem[];
  loading: boolean;
  rowFilter: SentRowFilter;
  setRowFilter: (f: SentRowFilter) => void;
  search: string;
  setSearch: (q: string) => void;
  sendingId: string | null;
  isJobRunning: boolean;
  onSendFollowup: (item: SentItem) => void;
}

const TABS: [SentRowFilter, string][] = [
  ["ALL", "All"],
  ["ELIGIBLE", "Eligible"],
  ["BOUNCED", "Bounced"],
  ["FOLLOWUPS", "Follow-Ups"],
  ["REPLIED", "Replied"],
];

export function SentThreadsTable({ rows, loading, rowFilter, setRowFilter, search, setSearch, sendingId, isJobRunning, onSendFollowup }: Props) {
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 border-b border-border/70 pb-3.5">
        <CardTitle>Sent Threads ({rows.length})</CardTitle>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search recipient, company..." className="h-8 w-52 pl-8 text-xs" />
          </div>
          <div className="flex rounded-lg bg-muted/50 p-1 text-[11px]">
            {TABS.map(([id, label]) => (
              <button key={id} type="button" onClick={() => setRowFilter(id)} className={`rounded-md px-2.5 py-1 font-medium ${rowFilter === id ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"}`}>
                {label}
              </button>
            ))}
          </div>
        </div>
      </CardHeader>
      <CardContent className="p-0">
        {loading ? (
          <KestrelLoader label="Loading sent emails..." />
        ) : rows.length === 0 ? (
          <div className="p-6"><EmptyState title="No matching sent emails" description="Send drafts from Email Review or adjust your filter." /></div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-border text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5">Recipient</th>
                  <th className="px-3 py-2.5">Subject</th>
                  <th className="px-3 py-2.5">Step</th>
                  <th className="px-3 py-2.5">State</th>
                  <th className="px-3 py-2.5">Sent</th>
                  <th className="px-4 py-2.5 text-right">Follow-Up</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {rows.map((s) => (
                  <tr key={s.id} className="hover:bg-muted/30">
                    <td className="px-4 py-2.5">
                      <div className="font-medium text-xs text-foreground">{s.company_name ? `${s.company_name} · ` : ""}{s.contact_name || s.recipient_email}</div>
                      <div className="text-[11px] text-muted-foreground">{s.recipient_email}</div>
                    </td>
                    <td className="px-3 py-2.5 text-xs max-w-xs truncate">{s.subject}</td>
                    <td className="px-3 py-2.5 text-xs">{s.sequence_step === 0 ? "Initial" : `Follow-up #${s.sequence_step}`}</td>
                    <td className="px-3 py-2.5 text-xs">
                      {s.delivery_status === "bounced" || s.delivery_status === "failed" ? (
                        <div className="space-y-0.5">
                          <StatusBadge status={s.delivery_status} />
                          {s.error_message && (
                            <div className="max-w-[240px] truncate text-[10px] text-rose-600 dark:text-rose-400" title={s.error_message}>
                              {s.error_message}
                            </div>
                          )}
                        </div>
                      ) : s.has_reply ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/12 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                          <CheckCircle2 className="h-3 w-3" /> Replied
                        </span>
                      ) : s.sequence_step === 0 && (s.followup_count || 0) > 0 ? (
                        <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary">
                          {s.followup_count} follow-up{s.followup_count === 1 ? "" : "s"}
                        </span>
                      ) : (
                        <StatusBadge status={s.delivery_status} />
                      )}
                    </td>
                    <td className="px-3 py-2.5 text-[11px] text-muted-foreground whitespace-nowrap">{new Date(s.sent_at).toLocaleDateString()}</td>
                    <td className="px-4 py-2.5 text-right">
                      {s.sequence_step === 0 ? (
                        s.can_followup ? (
                          <Button size="sm" variant="outline" disabled={sendingId === s.id || isJobRunning} onClick={() => onSendFollowup(s)}>
                            {sendingId === s.id ? <InlineLoader /> : <Send className="h-3 w-3" />}
                            {(s.followup_count || 0) > 0 ? `Follow Up #${(s.followup_count || 0) + 1}` : "Send Follow-Up"}
                          </Button>
                        ) : (
                          <span className="text-[11px] text-muted-foreground">{s.followup_block_reason || "—"}</span>
                        )
                      ) : (
                        <span className="text-[11px] text-muted-foreground">Thread reply</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
