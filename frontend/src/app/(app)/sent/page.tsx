"use client";

import { useEffect, useState } from "react";
import { XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { Button, Card, CardContent, CardHeader, CardTitle, EmptyState, StatusBadge } from "@/components/ui/primitives";

interface SentItem {
  id: string;
  sender_email: string;
  recipient_email: string;
  subject: string;
  provider: string;
  provider_message_id: string | null;
  delivery_status: string;
  error_message: string | null;
  sequence_step: number;
  sent_at: string;
}

interface FollowupItem {
  id: string;
  step_number: number;
  subject: string;
  body: string;
  scheduled_for: string;
  status: string;
  cancel_reason: string | null;
}

export default function SentEmailsPage() {
  const [sent, setSent] = useState<SentItem[]>([]);
  const [followups, setFollowups] = useState<FollowupItem[]>([]);

  const load = async () => {
    const [s, f] = await Promise.all([
      apiRequest<SentItem[]>("/outreach/sent"),
      apiRequest<FollowupItem[]>("/outreach/followups"),
    ]);
    setSent(s);
    setFollowups(f);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Sent Emails & Follow-ups</h1>
        <p className="text-sm text-muted-foreground">Complete delivery audit trail with provider message IDs and controlled follow-up queue.</p>
      </div>

      <Card>
        <CardHeader><CardTitle>Delivery Audit Trail ({sent.length})</CardTitle></CardHeader>
        <CardContent>
          {sent.length === 0 ? (
            <EmptyState title="No emails sent yet" description="Approve and send drafts from Email Review to see delivery status here." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="border-b border-border text-left text-xs text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Recipient</th>
                    <th className="py-2 pr-3">Subject</th>
                    <th className="py-2 pr-3">Provider</th>
                    <th className="py-2 pr-3">Step</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Message ID</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {sent.map((s) => (
                    <tr key={s.id}>
                      <td className="py-2.5 pr-3 font-medium">{s.recipient_email}</td>
                      <td className="py-2.5 pr-3">{s.subject}</td>
                      <td className="py-2.5 pr-3 uppercase text-xs text-muted-foreground">{s.provider}</td>
                      <td className="py-2.5 pr-3 text-xs">{s.sequence_step === 0 ? "Initial" : `Follow-up #${s.sequence_step}`}</td>
                      <td className="py-2.5 pr-3"><StatusBadge status={s.delivery_status} /></td>
                      <td className="py-2.5 font-mono text-xs text-muted-foreground truncate max-w-[180px]">{s.provider_message_id || s.error_message || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Scheduled & Historical Follow-ups ({followups.length})</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-sm">
          {followups.length === 0 ? (
            <p className="text-xs text-muted-foreground">No follow-ups scheduled.</p>
          ) : (
            followups.map((f) => (
              <div key={f.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border p-3">
                <div>
                  <div className="flex items-center gap-2 font-medium">
                    <span>Step {f.step_number} · {f.subject}</span>
                    <StatusBadge status={f.status} />
                  </div>
                  <p className="text-xs text-muted-foreground mt-0.5">Scheduled: {new Date(f.scheduled_for).toLocaleString()} {f.cancel_reason ? `· ${f.cancel_reason}` : ""}</p>
                </div>
                {f.status === "scheduled" && (
                  <Button variant="ghost" size="sm" onClick={() => apiRequest(`/outreach/followups/${f.id}/cancel`, { method: "POST" }).then(load)}>
                    <XCircle className="h-3.5 w-3.5 text-red-500" /> Cancel
                  </Button>
                )}
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
