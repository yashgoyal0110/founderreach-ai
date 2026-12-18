"use client";

import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle, EmptyState, StatusBadge } from "@/components/ui/primitives";

interface ReplyItem {
  id: string;
  campaign_id: string | null;
  sent_email_id: string;
  sender_email: string;
  subject: string;
  body_snippet: string;
  sentiment: string;
  is_opt_out: boolean;
  received_at: string;
}

export default function RepliesPage() {
  const [replies, setReplies] = useState<ReplyItem[]>([]);

  useEffect(() => {
    apiRequest<ReplyItem[]>("/outreach/replies").then(setReplies).catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Replies Inbox</h1>
        <p className="text-sm text-muted-foreground">Detected replies synced from connected Gmail, Outlook, or IMAP accounts. Follow-ups stop automatically upon reply.</p>
      </div>

      {replies.length === 0 ? (
        <EmptyState title="No replies recorded yet" description="Sync replies from your connected email integration or wait for background reply polling." />
      ) : (
        <div className="space-y-3">
          {replies.map((r) => (
            <Card key={r.id}>
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle className="text-sm">{r.sender_email} · {r.subject || "(No subject)"}</CardTitle>
                  <p className="text-xs text-muted-foreground">{new Date(r.received_at).toLocaleString()}</p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={r.sentiment} />
                  {r.is_opt_out && <StatusBadge status="OPT_OUT" />}
                </div>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">{r.body_snippet}</CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
