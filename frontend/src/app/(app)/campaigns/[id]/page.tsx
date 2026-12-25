"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Pause, Play, RefreshCw, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { Campaign } from "@/lib/types";
import { AlertBanner, Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, StatusBadge } from "@/components/ui/primitives";
import { InlineLoader, KestrelLoader } from "@/components/ui/KestrelLoader";

interface JobLog {
  id: string;
  job_type: string;
  stage: string;
  status: string;
  attempts: number;
  progress_message: string | null;
  error_message: string | null;
  logs: Array<{ ts: string; stage: string; message: string }>;
  created_at: string;
}

const STAGES = ["PENDING", "DISCOVERY", "RESEARCH", "CONTACT_IDENTIFICATION", "MATCHING", "EMAIL_GENERATION", "QUALITY_CHECK", "AWAITING_APPROVAL"];

export default function CampaignDetailPage() {
  const params = useParams<{ id: string }>();
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [jobs, setJobs] = useState<JobLog[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [enriching, setEnriching] = useState(false);
  const [includeResumeLink, setIncludeResumeLink] = useState(false);
  const [resumeLinkUrl, setResumeLinkUrl] = useState("");
  const [resumeLinkParams, setResumeLinkParams] = useState("");
  const [savingLink, setSavingLink] = useState(false);

  const load = async () => {
    try {
      const [c, j] = await Promise.all([
        apiRequest<Campaign>(`/campaigns/${params.id}`),
        apiRequest<JobLog[]>(`/campaigns/${params.id}/jobs`),
      ]);
      setCampaign(c);
      setIncludeResumeLink(Boolean(c.include_resume_link));
      setResumeLinkUrl(c.resume_link_url || "");
      setResumeLinkParams(c.resume_link_params || "");
      setJobs(j);
    } catch {
      setError("Campaign not found or inaccessible.");
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params.id]);

  const act = async (action: "launch" | "pause" | "resume" | "cancel") => {
    setError("");
    try {
      await apiRequest(`/campaigns/${params.id}/${action}`, { method: "POST" });
      await load();
    } catch (e: unknown) {
      setError((e as { detail?: string })?.detail || "Action failed");
    }
  };

  if (!campaign) return error ? <AlertBanner tone="red" title="Error" message={error} /> : <KestrelLoader label="Loading campaign pipeline..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight">{campaign.name}</h1>
            <StatusBadge status={campaign.status} />
          </div>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{campaign.natural_language_prompt}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={load}><RefreshCw className="h-3.5 w-3.5" /> Refresh</Button>
          {["PENDING", "FAILED"].includes(campaign.status) && <Button size="sm" onClick={() => act("launch")}><Play className="h-3.5 w-3.5" /> Launch</Button>}
          {campaign.status === "PAUSED" && <Button size="sm" onClick={() => act("resume")}><Play className="h-3.5 w-3.5" /> Resume</Button>}
          {!["PENDING", "PAUSED", "CANCELLED", "AWAITING_APPROVAL", "SENT"].includes(campaign.status) && (
            <Button variant="outline" size="sm" onClick={() => act("pause")}><Pause className="h-3.5 w-3.5" /> Pause</Button>
          )}
          {campaign.status !== "CANCELLED" && <Button variant="ghost" size="sm" onClick={() => act("cancel")}><XCircle className="h-3.5 w-3.5 text-red-500" /> Cancel</Button>}
        </div>
      </div>

      {error && <AlertBanner tone="red" title="Error" message={error} />}
      {notice && <AlertBanner tone="green" title="Completed" message={notice} />}
      {campaign.error_message && <AlertBanner tone="red" title="Execution Error" message={campaign.error_message} />}

      <Card>
        <CardHeader><CardTitle>Execution Pipeline ({campaign.progress_percent}%)</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
            <div className="h-full bg-primary transition-all" style={{ width: `${campaign.progress_percent}%` }} />
          </div>
          <div className="flex flex-wrap gap-2">
            {STAGES.map((st) => (
              <Badge key={st} tone={campaign.status === st ? "blue" : "neutral"}>{st.replace(/_/g, " ")}</Badge>
            ))}
          </div>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link href={`/leads?campaign_id=${campaign.id}`}><Button variant="outline" size="sm">View Discovered Leads ({campaign.stats.companies})</Button></Link>
            <Link href={`/review?campaign_id=${campaign.id}`}><Button size="sm">Review Email Drafts ({campaign.stats.drafts})</Button></Link>
            <Button
              variant="secondary"
              size="sm"
              disabled={enriching}
              onClick={async () => {
                setEnriching(true); setError(""); setNotice("");
                try {
                  const res = await apiRequest<{ emails_found: number; drafts_reformatted: number }>(`/campaigns/${campaign.id}/enrich-and-format`, { method: "POST" });
                  setNotice(`Found ${res.emails_found} contact email(s) and formatted ${res.drafts_reformatted} draft(s).`);
                  await load();
                } catch (e: unknown) {
                  setError((e as { detail?: string })?.detail || "Enrichment failed");
                } finally {
                  setEnriching(false);
                }
              }}
            >
              {enriching ? <><InlineLoader /> Finding Emails & Formatting...</> : "Find Missing Emails & Format Drafts"}
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Resume Link &amp; Optional Parameter</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-xs">
          <label className="flex items-center gap-2.5 cursor-pointer font-medium text-foreground">
            <input
              type="checkbox"
              checked={includeResumeLink}
              onChange={(e) => setIncludeResumeLink(e.target.checked)}
              className="rounded border-border accent-primary"
            />
            <span>Attach resume link in emails (with automatic unique ?v=cm-XXXXX code)</span>
          </label>
          {includeResumeLink && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label className="block text-[11px] text-muted-foreground">Public Resume URL</label>
                <Input
                  type="url"
                  value={resumeLinkUrl}
                  onChange={(e) => setResumeLinkUrl(e.target.value)}
                  placeholder="https://cv.yoursite.site/"
                />
              </div>
              <div className="space-y-1">
                <label className="block text-[11px] text-muted-foreground">Optional URL Parameter</label>
                <Input
                  value={resumeLinkParams}
                  onChange={(e) => setResumeLinkParams(e.target.value)}
                  placeholder="Optional — e.g. ref=outreach or role=ai"
                />
              </div>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={savingLink || (includeResumeLink && !resumeLinkUrl.trim().startsWith("http"))}
              onClick={async () => {
                setSavingLink(true); setError(""); setNotice("");
                try {
                  await apiRequest(`/campaigns/${campaign.id}`, {
                    method: "PATCH",
                    body: JSON.stringify({
                      include_resume_link: includeResumeLink,
                      resume_link_url: resumeLinkUrl.trim(),
                      resume_link_params: resumeLinkParams.trim(),
                      apply_resume_link_to_unsent: true,
                    }),
                  });
                  setNotice("Saved resume link & updated all un-sent drafts in this campaign.");
                  await load();
                } catch (e: unknown) {
                  setError((e as { detail?: string })?.detail || "Could not update resume link");
                } finally {
                  setSavingLink(false);
                }
              }}
            >
              {savingLink ? <><InlineLoader /> Updating...</> : "Save & Update Un-Sent Drafts"}
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Background Worker Logs</CardTitle></CardHeader>
        <CardContent className="space-y-3 text-xs">
          {jobs.length === 0 ? (
            <p className="text-muted-foreground">No background runs yet. Click Launch to start research.</p>
          ) : (
            jobs.map((j) => (
              <div key={j.id} className="rounded-md border border-border p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-medium">{j.job_type} · Stage: {j.stage} · Attempts: {j.attempts}</span>
                  <StatusBadge status={j.status} />
                </div>
                {j.progress_message && <p className="text-muted-foreground">{j.progress_message}</p>}
                {j.error_message && <p className="text-red-500">{j.error_message}</p>}
                {j.logs.length > 0 && (
                  <div className="rounded bg-muted/50 p-2 font-mono space-y-1 max-h-40 overflow-y-auto">
                    {j.logs.map((l, i) => <div key={i}>[{l.stage}] {l.message}</div>)}
                  </div>
                )}
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
