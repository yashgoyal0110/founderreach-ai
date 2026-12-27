"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import type { Campaign } from "@/lib/types";
import { Toast, type ToastMessage } from "@/components/ui/Toast";
import { BulkFollowupJobCard, type FollowupJobRow } from "@/components/sent/BulkFollowupJobCard";
import { SentThreadsTable, type SentItem, type SentRowFilter } from "@/components/sent/SentThreadsTable";

export default function SentEmailsPage() {
  const [sent, setSent] = useState<SentItem[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [jobs, setJobs] = useState<FollowupJobRow[]>([]);
  const [mailboxHealth, setMailboxHealth] = useState<Array<{
    email_address: string; used_24h: number; cap_24h: number; bounced_24h: number; used_1h: number; cap_1h: number; in_quota_cooldown: boolean;
  }>>([]);
  const [loading, setLoading] = useState(true);
  const [campaignId, setCampaignId] = useState("");
  const [minDays, setMinDays] = useState(0);
  const [rowFilter, setRowFilter] = useState<SentRowFilter>("ALL");
  const [search, setSearch] = useState("");
  const [sendingId, setSendingId] = useState<string | null>(null);
  const [startingAll, setStartingAll] = useState(false);
  const [syncingInbox, setSyncingInbox] = useState(false);
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const dismissToast = useCallback(() => setToast(null), []);

  const load = useCallback(async () => {
    const qs = campaignId ? `?campaign_id=${encodeURIComponent(campaignId)}` : "";
    const [s, j, cs, mh] = await Promise.all([
      apiRequest<SentItem[]>(`/outreach/sent${qs}`),
      apiRequest<FollowupJobRow[]>("/outreach/followups/jobs").catch(() => []),
      apiRequest<Campaign[]>("/campaigns").catch(() => []),
      apiRequest<Array<{
        email_address: string; used_24h: number; cap_24h: number; bounced_24h: number; used_1h: number; cap_1h: number; in_quota_cooldown: boolean;
      }>>("/outreach/mailbox-health").catch(() => []),
    ]);
    setSent(s); setJobs(j); setCampaigns(cs); setMailboxHealth(mh);
  }, [campaignId]);

  const syncBouncesAndReload = useCallback(async (showFeedback = false) => {
    setSyncingInbox(true);
    try {
      const qs = showFeedback ? "" : "?auto=true";
      const res = await apiRequest<{ new_replies: number; new_bounces?: number; skipped_cooldown?: number }>(`/outreach/replies/sync${qs}`, { method: "POST" });
      await load();
      if (showFeedback) {
        if (res.skipped_cooldown && (res.new_bounces || 0) === 0 && (res.new_replies || 0) === 0) {
          setToast({
            id: Date.now(),
            tone: "success",
            title: "Gmail Rate-Protected",
            message: "Mailbox was synced moments ago — using fresh cached status to protect Gmail IMAP limits.",
          });
        } else {
          const b = res.new_bounces || 0;
          const r = res.new_replies || 0;
          setToast({
            id: Date.now(),
            tone: "success",
            title: "Inbox Synced",
            message: `Detected ${b} new bounce${b === 1 ? "" : "s"} and ${r} new repl${r === 1 ? "y" : "ies"}.`,
          });
        }
      }
    } catch {
      await load().catch(() => {});
    } finally {
      setSyncingInbox(false);
    }
  }, [load]);

  useEffect(() => {
    setLoading(true);
    load()
      .then(() => {
        // Silently sync recent mailer-daemon bounces & replies in background on page open
        syncBouncesAndReload(false).catch(() => {});
      })
      .catch(() => {})
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load]);

  const latestJob = jobs[0] || null;
  const isJobRunning = Boolean(latestJob && (latestJob.status === "queued" || latestJob.status === "running"));

  useEffect(() => {
    if (!isJobRunning) return;
    const t = window.setInterval(() => { load().catch(() => {}); }, 2500);
    return () => window.clearInterval(t);
  }, [isJobRunning, load]);

  const eligibleItems = useMemo(() => {
    const cutoff = Date.now() - minDays * 86400_000;
    return sent.filter((s) => s.can_followup && !(minDays > 0 && s.last_activity_at && Date.parse(s.last_activity_at) > cutoff));
  }, [sent, minDays]);

  const visibleRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return sent.filter((s) => {
      if (rowFilter === "ELIGIBLE" && !s.can_followup) return false;
      if (rowFilter === "BOUNCED" && s.delivery_status !== "bounced" && s.delivery_status !== "failed") return false;
      if (rowFilter === "REPLIED" && !s.has_reply) return false;
      if (rowFilter === "FOLLOWUPS" && s.sequence_step === 0) return false;
      if (q && !`${s.recipient_email} ${s.company_name || ""} ${s.contact_name || ""} ${s.subject} ${s.error_message || ""}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [sent, rowFilter, search]);

  const sendSingle = async (item: SentItem) => {
    setSendingId(item.id);
    try {
      const res = await apiRequest<{ step_number: number; recipient_email: string }>(`/outreach/sent/${item.id}/followup`, { method: "POST", body: JSON.stringify({}) });
      await load();
      setToast({ id: Date.now(), tone: "success", title: `Follow-Up #${res.step_number} Sent`, message: `Delivered in thread to ${res.recipient_email}.` });
    } catch (err) {
      setToast({ id: Date.now(), tone: "error", title: "Follow-Up Blocked", message: err instanceof ApiError ? err.detail : "Could not send follow-up." });
    } finally {
      setSendingId(null);
    }
  };

  const startAll = async () => {
    setStartingAll(true);
    try {
      const res = await apiRequest<{ queued_count: number }>("/outreach/followups/start-all", {
        method: "POST",
        body: JSON.stringify({ campaign_id: campaignId || undefined, min_days_since_last: minDays }),
      });
      await load();
      setToast({
        id: Date.now(),
        tone: "success",
        title: res.queued_count > 0 ? "Follow-Up Job Started" : "No Eligible Emails",
        message: res.queued_count > 0 ? `Queued ${res.queued_count} unreplied email(s) for background follow-up.` : "No unreplied emails matched your filter.",
      });
    } catch (err) {
      setToast({ id: Date.now(), tone: "error", title: "Could Not Start Job", message: err instanceof ApiError ? err.detail : "Failed to start follow-up job." });
    } finally {
      setStartingAll(false);
    }
  };

  const initialCount = sent.filter((s) => s.sequence_step === 0 && s.delivery_status === "sent").length;
  const bouncedCount = sent.filter((s) => s.delivery_status === "bounced" || s.delivery_status === "failed").length;
  const fuCount = sent.filter((s) => s.sequence_step >= 1 && s.delivery_status === "sent").length;
  const repliedCount = sent.filter((s) => s.sequence_step === 0 && s.has_reply).length;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Sent Emails &amp; Follow-Ups</h1>
          <p className="text-xs text-muted-foreground">Delivered threads, synced Gmail/Outlook bounces, and on-demand follow-ups.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground tabular-nums">
          <span><strong className="text-foreground">{initialCount}</strong> Delivered</span>
          {bouncedCount > 0 && (
            <span><strong className="text-rose-600 dark:text-rose-400">{bouncedCount}</strong> Bounced</span>
          )}
          <span><strong className="text-foreground">{fuCount}</strong> Follow-Ups</span>
          <span><strong className="text-emerald-600 dark:text-emerald-400">{repliedCount}</strong> Replied</span>
          <span><strong className="text-primary">{eligibleItems.length}</strong> Eligible</span>
        </div>
      </div>

      {mailboxHealth.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {mailboxHealth.map((m) => (
            <div
              key={m.email_address}
              className={`inline-flex flex-wrap items-center gap-2 rounded-lg border px-3 py-1.5 tabular-nums ${
                m.in_quota_cooldown
                  ? "border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300"
                  : "border-border/80 bg-card text-muted-foreground"
              }`}
            >
              <span className="font-medium text-foreground">{m.email_address}</span>
              <span>· 24h: <strong className="text-foreground">{m.used_24h}/{m.cap_24h}</strong></span>
              <span>· 1h: <strong className="text-foreground">{m.used_1h}/{m.cap_1h}</strong></span>
              {m.bounced_24h > 0 && (
                <span className="text-amber-700 dark:text-amber-400">· {m.bounced_24h} bounced (24h)</span>
              )}
              {m.in_quota_cooldown && <span className="font-semibold">· Cooldown active</span>}
            </div>
          ))}
        </div>
      )}

      <BulkFollowupJobCard
        campaigns={campaigns} campaignId={campaignId} setCampaignId={setCampaignId}
        minDays={minDays} setMinDays={setMinDays} eligibleCount={eligibleItems.length}
        startingAll={startingAll} latestJob={latestJob} syncing={syncingInbox}
        onStartAll={startAll} onRefresh={() => syncBouncesAndReload(true)}
      />

      <SentThreadsTable
        rows={visibleRows} loading={loading} rowFilter={rowFilter} setRowFilter={setRowFilter}
        search={search} setSearch={setSearch} sendingId={sendingId} isJobRunning={isJobRunning} onSendFollowup={sendSingle}
      />

      <Toast toast={toast} onClose={dismissToast} />
    </div>
  );
}
