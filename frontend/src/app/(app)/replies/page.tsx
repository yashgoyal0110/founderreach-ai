"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import { Button, Card, CardContent, CardHeader, CardTitle, EmptyState, StatusBadge } from "@/components/ui/primitives";
import { InlineLoader, KestrelLoader } from "@/components/ui/KestrelLoader";
import { Toast, type ToastMessage } from "@/components/ui/Toast";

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
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const dismissToast = useCallback(() => setToast(null), []);

  const load = async () => {
    const list = await apiRequest<ReplyItem[]>("/outreach/replies");
    setReplies(list);
  };

  useEffect(() => {
    load().catch(() => {}).finally(() => setLoading(false));
  }, []);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const res = await apiRequest<{ synced_integrations: number; new_replies: number; new_bounces?: number; errors: string[] }>("/outreach/replies/sync", {
        method: "POST",
      });
      await load();
      if (res.errors && res.errors.length > 0) {
        setToast({ id: Date.now(), tone: "error", title: "Sync Warning", message: res.errors.join(" | ") });
      } else {
        const bounceNote = res.new_bounces ? ` · ${res.new_bounces} bounce${res.new_bounces === 1 ? "" : "s"} marked in Sent` : "";
        setToast({
          id: Date.now(),
          tone: "success",
          title: "Inbox Synced",
          message: `Checked ${res.synced_integrations} connected mailbox(es) · ${res.new_replies} new repl${res.new_replies === 1 ? "y" : "ies"} found${bounceNote}.`,
        });
      }
    } catch (err) {
      setToast({ id: Date.now(), tone: "error", title: "Sync Failed", message: err instanceof ApiError ? err.detail : "Could not sync inbox replies." });
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Replies Inbox</h1>
          <p className="text-sm text-muted-foreground">Replies synced from your connected Gmail, Outlook, or IMAP accounts.</p>
        </div>
        <Button variant="outline" size="sm" onClick={handleSync} disabled={syncing}>
          {syncing ? <InlineLoader /> : <RefreshCw className="h-3.5 w-3.5" />}
          {syncing ? "Syncing..." : "Sync Replies"}
        </Button>
      </div>

      {loading ? (
        <KestrelLoader label="Loading synced replies..." />
      ) : replies.length === 0 ? (
        <EmptyState title="No replies recorded yet" description="Click Sync Replies above to pull founder responses from your connected mailbox, or wait for automatic background polling." />
      ) : (
        <div className="space-y-3">
          {replies.map((r) => (
            <Card key={r.id}>
              <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 pb-2">
                <div>
                  <CardTitle className="text-sm">{r.sender_email} · {r.subject || "(No subject)"}</CardTitle>
                  <p className="text-xs text-muted-foreground">{new Date(r.received_at).toLocaleString()}</p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={r.sentiment} />
                  {r.is_opt_out && <StatusBadge status="OPT_OUT" />}
                </div>
              </CardHeader>
              <CardContent className="text-sm leading-relaxed text-foreground/90">{r.body_snippet}</CardContent>
            </Card>
          ))}
        </div>
      )}
      <Toast toast={toast} onClose={dismissToast} />
    </div>
  );
}
