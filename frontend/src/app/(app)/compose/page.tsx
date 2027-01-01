"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AlignLeft, Edit3, Eye, Link2, MessageSquareReply, PenSquare, RotateCcw, Send, ShieldCheck, Sparkles } from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { AlertBanner, Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Textarea } from "@/components/ui/primitives";
import { CustomSelect } from "@/components/ui/CustomSelect";
import { TagInput } from "@/components/ui/TagInput";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Toast, type ToastMessage } from "@/components/ui/Toast";
import { InlineLoader, KestrelLoader } from "@/components/ui/KestrelLoader";
import { ComposeChecksPanel, type ComposePreflightReport, type RecentCustomSendItem } from "@/components/admin/ComposeChecksPanel";

export interface ComposeMailboxAccount {
  id: string;
  workspace_id: string;
  workspace_name: string;
  user_id: string;
  owner_name: string;
  owner_email: string;
  email_address: string;
  provider: string;
  status: string;
  is_default: boolean;
  used_24h: number;
  cap_24h: number;
  remaining_24h: number;
  bounced_24h: number;
  used_1h: number;
  cap_1h: number;
  cooldown_active: boolean;
}

export interface ComposeThreadOption {
  sent_email_id: string;
  integration_id: string | null;
  sender_email: string;
  recipient_email: string;
  subject: string;
  in_reply_to_message_id: string | null;
  references_header: string;
  thread_id: string | null;
  last_snippet: string;
  sentiment: string;
  updated_at: string;
}

const TONE_OPTIONS = [
  { value: "warm, concise, human", label: "Warm & Conversational" },
  { value: "polite meeting follow-up / reminder, zero pressure", label: "Polite Follow-up / Reminder" },
  { value: "concise executive technical intro", label: "Concise Technical Intro" },
  { value: "direct and professional", label: "Direct & Professional" },
];

const DELIVERY_MODE_OPTIONS = [
  { value: "single_message", label: "Single Email (To / Cc / Bcc together, like Gmail)" },
  { value: "individual_1_to_1", label: "Individual 1-to-1 Emails (separate send per To)" },
];


export default function AdminComposePage() {
  const { user } = useAuth();
  const [accounts, setAccounts] = useState<ComposeMailboxAccount[]>([]);
  const [threads, setThreads] = useState<ComposeThreadOption[]>([]);
  const [recentSends, setRecentSends] = useState<RecentCustomSendItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState<ToastMessage | null>(null);

  // Envelope & body state
  const [integrationId, setIntegrationId] = useState("");
  const [senderDisplayName, setSenderDisplayName] = useState("");
  const [selectedThreadId, setSelectedThreadId] = useState("");
  const [toEmails, setToEmails] = useState<string[]>([]);
  const [showCcBcc, setShowCcBcc] = useState(false);
  const [ccEmails, setCcEmails] = useState<string[]>([]);
  const [bccEmails, setBccEmails] = useState<string[]>([]);
  const [replyToEmail, setReplyToEmail] = useState("");
  const [inReplyToMsgId, setInReplyToMsgId] = useState("");
  const [referencesHdr, setReferencesHdr] = useState("");
  const [providerThreadId, setProviderThreadId] = useState("");
  const [showAdvancedHeaders, setShowAdvancedHeaders] = useState(false);

  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [viewMode, setViewMode] = useState<"edit" | "preview">("edit");

  // Options & AI helper state
  const [deliveryMode, setDeliveryMode] = useState<"single_message" | "individual_1_to_1">("single_message");
  const [includeResumeLink, setIncludeResumeLink] = useState(false);
  const [resumeLinkUrl, setResumeLinkUrl] = useState("");
  const [resumeLinkParams, setResumeLinkParams] = useState("");
  const [scheduleFollowups, setScheduleFollowups] = useState(false);
  const [followupDelayDays, setFollowupDelayDays] = useState("4");
  const [maxFollowups, setMaxFollowups] = useState("1");
  const [overrideSuppression, setOverrideSuppression] = useState(false);

  const [showAiBar, setShowAiBar] = useState(false);
  const [aiPrompt, setAiPrompt] = useState("");
  const [aiTone, setAiTone] = useState(TONE_OPTIONS[0].value);
  const [aiBusy, setAiBusy] = useState(false);

  const [report, setReport] = useState<ComposePreflightReport | null>(null);
  const [checking, setChecking] = useState(false);
  const [confirmSendOpen, setConfirmSendOpen] = useState(false);
  const [sending, setSending] = useState(false);

  const loadAccounts = useCallback(async () => {
    try {
      const data = await apiRequest<{
        accounts: ComposeMailboxAccount[];
        recent_threads: ComposeThreadOption[];
        recent_custom_sends: RecentCustomSendItem[];
      }>("/admin/compose/accounts");
      setAccounts(data.accounts || []);
      setThreads(data.recent_threads || []);
      setRecentSends(data.recent_custom_sends || []);
      setIntegrationId((prev) => {
        if (prev && data.accounts?.some((a) => a.id === prev)) return prev;
        const firstConn = data.accounts?.find((a) => a.status === "connected") || data.accounts?.[0];
        if (firstConn) setSenderDisplayName(firstConn.owner_name || "");
        return firstConn?.id || "";
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to load connected email accounts.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user?.role === "super_admin") loadAccounts();
    else setLoading(false);
  }, [user, loadAccounts]);


  const selectedAccount = useMemo(
    () => accounts.find((a) => a.id === integrationId) || null,
    [accounts, integrationId],
  );

  const runPreflight = useCallback(async () => {
    if (!integrationId) return;
    setChecking(true);
    try {
      const res = await apiRequest<ComposePreflightReport>("/admin/compose/preflight", {
        method: "POST",
        body: JSON.stringify({
          integration_id: integrationId,
          to_emails: toEmails,
          cc_emails: ccEmails,
          bcc_emails: bccEmails,
          subject,
          body,
          delivery_mode: deliveryMode,
          include_resume_link: includeResumeLink,
          resume_link_url: resumeLinkUrl || null,
          resume_link_params: resumeLinkParams || null,
          override_suppression: overrideSuppression,
        }),
      });
      setReport(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Preflight check failed.");
    } finally {
      setChecking(false);
    }
  }, [
    integrationId, toEmails, ccEmails, bccEmails, subject, body,
    deliveryMode, includeResumeLink, resumeLinkUrl, resumeLinkParams, overrideSuppression,
  ]);

  // Auto-run debounced preflight whenever recipients, sender, or message content changes
  useEffect(() => {
    if (user?.role !== "super_admin" || !integrationId) return;
    if (toEmails.length === 0 && !subject.trim() && !body.trim()) return;
    const timer = window.setTimeout(() => {
      runPreflight();
    }, 450);
    return () => window.clearTimeout(timer);
  }, [user, integrationId, toEmails, ccEmails, bccEmails, subject, body, deliveryMode, includeResumeLink, resumeLinkUrl, overrideSuppression, runPreflight]);

  const handleSelectAccount = (nextId: string) => {
    setIntegrationId(nextId);
    const acc = accounts.find((a) => a.id === nextId);
    if (acc) setSenderDisplayName(acc.owner_name || "");
  };

  const handleSelectThread = (sentId: string) => {
    setSelectedThreadId(sentId);
    if (!sentId) {
      setInReplyToMsgId("");
      setReferencesHdr("");
      setProviderThreadId("");
      return;
    }
    const thr = threads.find((t) => t.sent_email_id === sentId);
    if (!thr) return;
    if (thr.integration_id && accounts.some((a) => a.id === thr.integration_id)) {
      handleSelectAccount(thr.integration_id);
    } else {
      const byEmail = accounts.find((a) => a.email_address.toLowerCase() === thr.sender_email.toLowerCase());
      if (byEmail) handleSelectAccount(byEmail.id);
    }
    setToEmails([thr.recipient_email]);
    setSubject(thr.subject);
    setInReplyToMsgId(thr.in_reply_to_message_id || "");
    setReferencesHdr(thr.references_header || "");
    setProviderThreadId(thr.thread_id || "");
  };

  const handleAutoFormat = async () => {
    if (!body.trim()) return;
    try {
      const firstRecip = toEmails[0]?.split("@")[0]?.replace(/[._-]+/g, " ") || "";
      const res = await apiRequest<{ body: string }>("/admin/compose/format", {
        method: "POST",
        body: JSON.stringify({
          body,
          recipient_name: firstRecip,
          sender_name: senderDisplayName || selectedAccount?.owner_name || "",
        }),
      });
      setBody(res.body);
      setToast({ id: Date.now(), tone: "success", title: "Formatted", message: "Normalized paragraphs, salutation, and sign-off." });
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Auto-format failed.");
    }
  };

  const handleAiAssist = async () => {
    if (aiPrompt.trim().length < 3) return;
    setAiBusy(true);
    setError("");
    try {
      const res = await apiRequest<{ subject: string; body: string }>("/admin/compose/ai-assist", {
        method: "POST",
        body: JSON.stringify({
          prompt: aiPrompt,
          current_subject: subject,
          current_body: body,
          recipient_name: toEmails[0]?.split("@")[0] || "",
          sender_name: senderDisplayName || selectedAccount?.owner_name || "",
          tone: aiTone,
        }),
      });
      if (res.subject) setSubject(res.subject);
      if (res.body) setBody(res.body);
      setToast({ id: Date.now(), tone: "success", title: "AI Draft Ready", message: "Review and edit before sending." });
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "AI Assist unavailable.");
    } finally {
      setAiBusy(false);
    }
  };

  const handleSend = async () => {
    setSending(true);
    setError("");
    try {
      const res = await apiRequest<{
        status: string;
        sent_count: number;
        sender_email: string;
        recipients: string[];
      }>("/admin/compose/send", {
        method: "POST",
        body: JSON.stringify({
          integration_id: integrationId,
          sender_display_name: senderDisplayName || null,
          to_emails: toEmails,
          cc_emails: ccEmails,
          bcc_emails: bccEmails,
          reply_to_email: replyToEmail || null,
          reply_to_sent_email_id: selectedThreadId || null,
          in_reply_to_message_id: inReplyToMsgId || null,
          references_header: referencesHdr || null,
          thread_id: providerThreadId || null,
          subject,
          body,
          delivery_mode: deliveryMode,
          include_resume_link: includeResumeLink,
          resume_link_url: resumeLinkUrl || null,
          resume_link_params: resumeLinkParams || null,
          schedule_followups: scheduleFollowups,
          followup_delay_days: Number(followupDelayDays) || 4,
          max_followups: Number(maxFollowups) || 1,
          override_suppression: overrideSuppression,
        }),
      });
      setConfirmSendOpen(false);
      setToast({
        id: Date.now(),
        tone: "success",
        title: "Email Sent",
        message: `Delivered ${res.sent_count} email${res.sent_count === 1 ? "" : "s"} from ${res.sender_email} to ${res.recipients.join(", ")}.`,
      });
      setToEmails([]);
      setCcEmails([]);
      setBccEmails([]);
      setSelectedThreadId("");
      setInReplyToMsgId("");
      setReferencesHdr("");
      setProviderThreadId("");
      setSubject("");
      setBody("");
      setReport(null);
      await loadAccounts();
    } catch (err) {
      setConfirmSendOpen(false);
      setError(err instanceof ApiError ? err.detail : "Failed to send email.");
    } finally {
      setSending(false);
    }
  };

  if (user?.role !== "super_admin") {
    return <AlertBanner tone="red" title="Access Denied" message="Super Admin privileges required to access Custom Email Composer." />;
  }
  if (loading && accounts.length === 0) {
    return <KestrelLoader label="Loading Custom Email Composer..." />;
  }

  const accountOptions = accounts.map((a) => ({
    value: a.id,
    label: `${a.owner_name ? `${a.owner_name} ` : ""}<${a.email_address}> (${a.provider.toUpperCase()})`,
    badge: a.status === "connected" ? `${a.remaining_24h}/${a.cap_24h} left` : a.status,
    disabled: a.status !== "connected",
  }));

  const threadOptions = [
    { value: "", label: "New standalone email thread" },
    ...threads.map((t) => ({
      value: t.sent_email_id,
      label: `${t.recipient_email} · ${t.subject}`,
      badge: t.sentiment,
    })),
  ];

  const hasSuppressionBlocker = Boolean(
    report?.recipients?.some((r) => r.suppressed || r.previously_bounced),
  );
  const wordCount = body.trim() ? body.trim().split(/\s+/).length : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight">Compose Email</h1>
            <Badge tone="blue">Super Admin Only</Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            Send direct 1-to-1 or threaded emails from any connected mailbox with live DNS MX, suppression, and Gmail safety guards.
          </p>
        </div>
        {selectedAccount && (
          <div className="flex items-center gap-2 rounded-xl border border-border bg-card px-3.5 py-2 text-xs">
            <span className="text-muted-foreground">Active Mailbox:</span>
            <span className="font-semibold">{selectedAccount.email_address}</span>
            <Badge tone={selectedAccount.remaining_24h > 5 ? "green" : "amber"}>
              {selectedAccount.remaining_24h}/{selectedAccount.cap_24h} 24h left
            </Badge>
          </div>
        )}
      </div>

      {error && <AlertBanner tone="red" title="Compose Error" message={error} />}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-8 space-y-4">
          <Card className="overflow-hidden">
            <CardHeader className="border-b border-border/70 bg-muted/20 px-6 py-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <PenSquare className="h-4 w-4 text-primary" />
                  <CardTitle className="text-base">New Message</CardTitle>
                  {inReplyToMsgId && <Badge tone="blue">Threaded Reply</Badge>}
                </div>
                <div className="flex items-center gap-1.5">
                  <Button type="button" variant="outline" size="sm" onClick={() => setShowAiBar((v) => !v)}>
                    <Sparkles className="h-3.5 w-3.5 text-primary" />
                    {showAiBar ? "Hide AI Helper" : "AI Draft / Polish"}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setShowCcBcc((v) => !v);
                    }}
                  >
                    {showCcBcc ? "Hide Cc/Bcc" : "+ Cc / Bcc"}
                  </Button>
                </div>
              </div>
            </CardHeader>

            <CardContent className="space-y-4 px-6 py-5">
              {/* From + Sender Name */}
              <div className="grid gap-3 sm:grid-cols-12">
                <div className="sm:col-span-8 space-y-1">
                  <label className="text-xs font-medium text-muted-foreground">From Mailbox</label>
                  <CustomSelect
                    ariaLabel="From Mailbox"
                    value={integrationId}
                    onChange={handleSelectAccount}
                    options={accountOptions}
                    placeholder="Select connected mailbox..."
                  />
                </div>
                <div className="sm:col-span-4 space-y-1">
                  <label htmlFor="compose-from-name" className="text-xs font-medium text-muted-foreground">Sender Display Name</label>
                  <Input
                    id="compose-from-name"
                    value={senderDisplayName}
                    onChange={(e) => setSenderDisplayName(e.target.value)}
                    placeholder="e.g. Shikha Bhadoria"
                  />
                </div>
              </div>

              {/* Optional Thread Picker */}
              {threads.length > 0 && (
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground">
                      <MessageSquareReply className="h-3.5 w-3.5" /> Reply Inside Existing Thread (Optional)
                    </label>
                    <button
                      type="button"
                      onClick={() => setShowAdvancedHeaders((v) => !v)}
                      className="text-[11px] font-medium text-primary hover:underline"
                    >
                      {showAdvancedHeaders ? "Hide Custom Headers" : "Custom Reply-To / Message-ID"}
                    </button>
                  </div>
                  <CustomSelect
                    ariaLabel="Reply Inside Existing Thread"
                    value={selectedThreadId}
                    onChange={handleSelectThread}
                    options={threadOptions}
                  />
                </div>
              )}

              {showAdvancedHeaders && (
                <div className="grid gap-3 rounded-xl border border-border bg-muted/20 p-3.5 sm:grid-cols-2">
                  <div className="space-y-1">
                    <label className="text-[11px] font-medium text-muted-foreground">Reply-To Address (Optional)</label>
                    <Input value={replyToEmail} onChange={(e) => setReplyToEmail(e.target.value)} placeholder="custom-reply@domain.com" />
                  </div>
                  <div className="space-y-1">
                    <label className="text-[11px] font-medium text-muted-foreground">In-Reply-To Message-ID (Optional)</label>
                    <Input value={inReplyToMsgId} onChange={(e) => setInReplyToMsgId(e.target.value)} placeholder="<CAH6...@mail.gmail.com>" />
                  </div>
                </div>
              )}

              {/* To / Cc / Bcc */}
              <div className="space-y-1">
                <label className="text-xs font-medium text-muted-foreground">To</label>
                <TagInput
                  values={toEmails}
                  onChange={setToEmails}
                  placeholder="Type or paste recipient email(s) and press Enter (e.g. founder@company.com)..."
                />
              </div>

              {showCcBcc && (
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <label className="text-xs font-medium text-muted-foreground">Cc</label>
                    <TagInput values={ccEmails} onChange={setCcEmails} placeholder="cc@company.com..." />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-medium text-muted-foreground">Bcc</label>
                    <TagInput values={bccEmails} onChange={setBccEmails} placeholder="bcc@company.com..." />
                  </div>
                </div>
              )}

              {/* Optional AI Draft / Polish Bar */}
              {showAiBar && (
                <div className="rounded-xl border border-primary/25 bg-primary/5 p-3.5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary">
                      <Sparkles className="h-3.5 w-3.5" /> AI Draft &amp; Polish Assistant
                    </span>
                    <div className="w-56">
                      <CustomSelect ariaLabel="AI Tone" size="sm" value={aiTone} onChange={setAiTone} options={TONE_OPTIONS} />
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Input
                      value={aiPrompt}
                      onChange={(e) => setAiPrompt(e.target.value)}
                      placeholder="Describe what to write or how to polish your draft (e.g. Polite reminder asking for the 8 PM PST Meet link)..."
                      className="flex-1 min-w-[240px]"
                    />
                    <Button type="button" size="md" onClick={handleAiAssist} disabled={aiBusy || aiPrompt.trim().length < 3}>
                      {aiBusy ? <InlineLoader /> : <Sparkles className="h-3.5 w-3.5" />}
                      Generate
                    </Button>
                  </div>
                </div>
              )}

              {/* Subject & Body (Edit vs Preview) */}
              {viewMode === "preview" ? (
                <div className="rounded-xl border border-border/80 bg-background px-6 py-5 space-y-4">
                  <div className="border-b border-border/60 pb-3">
                    <div className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">Subject</div>
                    <div className="mt-0.5 text-[15px] font-semibold tracking-tight text-foreground">
                      {subject || <span className="text-muted-foreground italic">(No subject)</span>}
                    </div>
                  </div>
                  <div className="whitespace-pre-wrap text-[14.5px] leading-7 font-sans text-foreground/95">
                    {body || <span className="text-muted-foreground italic">(Empty message body)</span>}
                  </div>
                </div>
              ) : (
                <>
                  <div className="space-y-1">
                    <label htmlFor="compose-subject" className="text-xs font-medium text-muted-foreground">Subject</label>
                    <Input
                      id="compose-subject"
                      value={subject}
                      onChange={(e) => setSubject(e.target.value)}
                      placeholder="Subject"
                    />
                  </div>
                  <div className="space-y-1">
                    <div className="flex items-center justify-between">
                      <label htmlFor="compose-body" className="text-xs font-medium text-muted-foreground">Message</label>
                      <span className="text-[11px] tabular-nums text-muted-foreground">{wordCount} words</span>
                    </div>
                    <Textarea
                      id="compose-body"
                      rows={12}
                      value={body}
                      onChange={(e) => setBody(e.target.value)}
                      placeholder={"Hi <Name>,\n\nWrite your email here...\n\nBest regards,\n<Your Name>"}
                      className="font-sans text-sm leading-relaxed"
                    />
                  </div>
                </>
              )}

              {/* Options Bar */}
              <div className="rounded-xl border border-border bg-muted/20 p-3.5 space-y-3 text-xs">
                {toEmails.length > 1 && (
                  <div className="grid gap-2 sm:grid-cols-12 items-center">
                    <span className="sm:col-span-4 font-medium text-muted-foreground">Multi-Recipient Mode</span>
                    <div className="sm:col-span-8">
                      <CustomSelect
                        ariaLabel="Multi-Recipient Mode"
                        size="sm"
                        value={deliveryMode}
                        onChange={(v) => setDeliveryMode(v as "single_message" | "individual_1_to_1")}
                        options={DELIVERY_MODE_OPTIONS}
                      />
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
                  <label className="inline-flex items-center gap-2 cursor-pointer font-medium">
                    <input
                      type="checkbox"
                      checked={includeResumeLink}
                      onChange={(e) => setIncludeResumeLink(e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-border accent-primary"
                    />
                    <Link2 className="h-3.5 w-3.5 text-muted-foreground" />
                    Append Tracked Resume Link (<code className="font-mono text-[11px]">?v=cm-XXXXX</code>)
                  </label>

                  <label className="inline-flex items-center gap-2 cursor-pointer font-medium">
                    <input
                      type="checkbox"
                      checked={scheduleFollowups}
                      onChange={(e) => setScheduleFollowups(e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-border accent-primary"
                    />
                    Schedule Auto Follow-ups (auto-cancels on reply)
                  </label>

                  {(hasSuppressionBlocker || overrideSuppression) && (
                    <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-rose-700 dark:text-rose-300">
                      <input
                        type="checkbox"
                        checked={overrideSuppression}
                        onChange={(e) => setOverrideSuppression(e.target.checked)}
                        className="h-3.5 w-3.5 rounded border-border accent-rose-600"
                      />
                      Override Suppression / Previous Bounce Block
                    </label>
                  )}
                </div>

                {includeResumeLink && (
                  <div className="grid gap-2.5 sm:grid-cols-12 pt-1">
                    <div className="sm:col-span-8">
                      <Input
                        value={resumeLinkUrl}
                        onChange={(e) => setResumeLinkUrl(e.target.value)}
                        placeholder="https://drive.google.com/... or https://yoursite.com/resume.pdf"
                      />
                    </div>
                    <div className="sm:col-span-4">
                      <Input
                        value={resumeLinkParams}
                        onChange={(e) => setResumeLinkParams(e.target.value)}
                        placeholder="Optional param (e.g. src=direct)"
                      />
                    </div>
                  </div>
                )}

                {scheduleFollowups && (
                  <div className="grid gap-2.5 sm:grid-cols-2 pt-1">
                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground">Follow-up Delay</span>
                      <CustomSelect
                        ariaLabel="Follow-up Delay"
                        size="sm"
                        value={followupDelayDays}
                        onChange={setFollowupDelayDays}
                        options={[
                          { value: "2", label: "Every 2 days" },
                          { value: "3", label: "Every 3 days" },
                          { value: "4", label: "Every 4 days" },
                          { value: "7", label: "Every 7 days" },
                        ]}
                      />
                    </div>
                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground">Max Follow-ups</span>
                      <CustomSelect
                        ariaLabel="Max Follow-ups"
                        size="sm"
                        value={maxFollowups}
                        onChange={setMaxFollowups}
                        options={[
                          { value: "1", label: "1 follow-up" },
                          { value: "2", label: "2 follow-ups" },
                        ]}
                      />
                    </div>
                  </div>
                )}
              </div>

              {/* Action Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Button type="button" variant="outline" size="sm" onClick={() => setViewMode((m) => (m === "edit" ? "preview" : "edit"))}>
                    {viewMode === "edit" ? <><Eye className="h-3.5 w-3.5" /> Preview</> : <><Edit3 className="h-3.5 w-3.5" /> Edit</>}
                  </Button>
                  <Button type="button" variant="outline" size="sm" onClick={handleAutoFormat} disabled={!body.trim()}>
                    <AlignLeft className="h-3.5 w-3.5" /> Auto-Format
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setToEmails([]); setCcEmails([]); setBccEmails([]);
                      setSelectedThreadId(""); setInReplyToMsgId(""); setReferencesHdr("");
                      setSubject(""); setBody(""); setReport(null);
                    }}
                  >
                    <RotateCcw className="h-3.5 w-3.5" /> Clear
                  </Button>
                </div>

                <div className="flex items-center gap-2">
                  <Button type="button" variant="outline" size="md" onClick={runPreflight} disabled={checking || !integrationId}>
                    {checking ? <InlineLoader /> : <ShieldCheck className="h-4 w-4" />}
                    Verify Checks
                  </Button>
                  <Button
                    type="button"
                    variant="primary"
                    size="md"
                    disabled={
                      sending ||
                      !integrationId ||
                      toEmails.length === 0 ||
                      !subject.trim() ||
                      !body.trim() ||
                      (report !== null && !report.can_send)
                    }
                    onClick={() => setConfirmSendOpen(true)}
                  >
                    <Send className="h-4 w-4" />
                    Send Email{toEmails.length > 1 && deliveryMode === "individual_1_to_1" ? ` (${toEmails.length})` : ""}
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="lg:col-span-4">
          <ComposeChecksPanel report={report} checking={checking} onRunChecks={runPreflight} recentSends={recentSends} />
        </div>
      </div>

      <ConfirmDialog
        open={confirmSendOpen}
        tone="primary"
        busy={sending}
        title="Send custom email now?"
        description={`From ${selectedAccount?.email_address || "selected mailbox"} to ${toEmails.join(", ")}${ccEmails.length ? ` (Cc: ${ccEmails.join(", ")})` : ""}${bccEmails.length ? ` (Bcc: ${bccEmails.length})` : ""} — Subject: "${subject.trim()}".`}
        confirmLabel="Send Now"
        cancelLabel="Review Again"
        onConfirm={handleSend}
        onCancel={() => setConfirmSendOpen(false)}
      />

      <Toast toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}



