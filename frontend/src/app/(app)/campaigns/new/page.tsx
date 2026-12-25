"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { RotateCcw, Sparkles, Wand2 } from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import type { Campaign, CampaignConfig, EmailIntegration, ResumeRecord } from "@/lib/types";
import { AlertBanner, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Textarea } from "@/components/ui/primitives";
import { InlineLoader } from "@/components/ui/KestrelLoader";
import { CampaignConfigForm } from "@/components/campaigns/CampaignConfigForm";

const DEFAULT_CONFIG: CampaignConfig = {
  target_roles: [], industries: [], technologies: [], geographies: [], company_stages: [],
  target_contacts: ["Founder", "CTO"], employment_types: [], remote_preference: "any",
  experience_level: "", daily_outreach_limit: 20, email_tone: "professional", email_length: "concise",
  custom_instructions: [], exclusion_criteria: [], clarification_questions: [],
};

export default function NewCampaignPage() {
  const router = useRouter();
  const [prompt, setPrompt] = useState("");
  const [previousPrompt, setPreviousPrompt] = useState<string | null>(null);
  const [refineNotes, setRefineNotes] = useState<string[]>([]);
  const [name, setName] = useState("");
  const [config, setConfig] = useState<CampaignConfig>(DEFAULT_CONFIG);
  const [clarifications, setClarifications] = useState<string[]>([]);
  const [resumes, setResumes] = useState<ResumeRecord[]>([]);
  const [integrations, setIntegrations] = useState<EmailIntegration[]>([]);
  const [resumeId, setResumeId] = useState("");
  const [integrationId, setIntegrationId] = useState("");
  const [targetCount, setTargetCount] = useState(10);
  const [maxCompanies, setMaxCompanies] = useState(50);
  const [autoSend, setAutoSend] = useState(false);
  const [includeResumeLink, setIncludeResumeLink] = useState(false);
  const [resumeLinkUrl, setResumeLinkUrl] = useState("");
  const [resumeLinkParams, setResumeLinkParams] = useState("");
  const [refining, setRefining] = useState(false);
  const [interpreting, setInterpreting] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest<ResumeRecord[]>("/resumes").catch(() => []),
      apiRequest<EmailIntegration[]>("/integrations").catch(() => []),
      apiRequest<{ max_companies_per_campaign: number }>("/campaigns/limits").catch(() => ({ max_companies_per_campaign: 50 })),
    ]).then(([rs, is, limits]) => {
      setResumes(rs);
      setIntegrations(is);
      if (limits?.max_companies_per_campaign) setMaxCompanies(limits.max_companies_per_campaign);
      const act = rs.find((r) => r.is_active) || rs[0];
      if (act) {
        setResumeId(act.id);
        const port = act.profile_data?.portfolio_url || "";
        if (port) setResumeLinkUrl(port);
      }
      const def = is.find((i) => i.is_default) || is[0];
      if (def) setIntegrationId(def.id);
    });
  }, []);

  const handleRefine = async () => {
    if (prompt.trim().length < 5) {
      setError("Write a short campaign instruction first before refining.");
      return;
    }
    setError(""); setRefining(true);
    try {
      const res = await apiRequest<{ original_prompt: string; refined_prompt: string; improvements: string[] }>("/campaigns/refine-prompt", {
        method: "POST", body: JSON.stringify({ prompt, resume_id: resumeId || undefined }),
      });
      setPreviousPrompt(prompt);
      setPrompt(res.refined_prompt);
      setRefineNotes(res.improvements || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Prompt refinement failed");
    } finally {
      setRefining(false);
    }
  };

  const handleInterpret = async () => {
    if (prompt.trim().length < 10) {
      setError("Describe target roles, startup stages, or industries (at least 10 characters).");
      return;
    }
    setError(""); setInterpreting(true);
    try {
      const res = await apiRequest<{ suggested_name: string; config: CampaignConfig; clarification_questions: string[] }>("/campaigns/interpret", {
        method: "POST", body: JSON.stringify({ prompt }),
      });
      setName(res.suggested_name);
      setConfig(res.config);
      setClarifications(res.clarification_questions || []);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Gemini interpretation failed");
    } finally {
      setInterpreting(false);
    }
  };

  const submit = async (launch: boolean) => {
    if (includeResumeLink && (!resumeLinkUrl.trim() || !resumeLinkUrl.trim().startsWith("http"))) {
      setError("Please enter a valid http(s) resume link URL or uncheck 'Attach resume as a link'.");
      return;
    }
    setError(""); setCreating(true);
    try {
      const created = await apiRequest<Campaign>("/campaigns", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim() || "Targeted Outreach Campaign",
          natural_language_prompt: prompt.trim(),
          resume_id: resumeId || undefined,
          email_integration_id: integrationId || undefined,
          config, daily_limit: config.daily_outreach_limit,
          target_company_count: targetCount, followups_enabled: false,
          auto_send_authorized: autoSend,
          include_resume_link: includeResumeLink,
          resume_link_url: includeResumeLink ? resumeLinkUrl.trim() : undefined,
          resume_link_params: includeResumeLink && resumeLinkParams.trim() ? resumeLinkParams.trim() : undefined,
          launch_immediately: launch,
        }),
      });
      router.push(`/campaigns/${created.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to create campaign");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Create Campaign</h1>
        <p className="mt-1 text-sm text-muted-foreground">Write a brief in plain English, refine it cleanly, and review structured tags before launching.</p>
      </div>
      {error && <AlertBanner tone="red" title="Error" message={error} />}
      {clarifications.length > 0 && <AlertBanner tone="amber" title="Clarification Requested" message={clarifications.join(" ")} />}
      <Card className="border-primary/20 bg-gradient-to-br from-primary/[0.04] via-card to-card">
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-primary" /> Campaign Brief</CardTitle>
          <CardDescription>Describe target roles, startup stages, industries, decision-makers, and geographies.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Textarea rows={3} value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Find early-stage robotics and AI startups in the US, Europe, and India (Seed to Series A). Target founders and CTOs for robotics & backend engineering roles." />
          {refineNotes.length > 0 && (
            <div className="rounded-lg border border-border/80 bg-muted/40 px-3 py-2 text-xs text-muted-foreground space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-medium text-foreground">Prompt refined</span>
                {previousPrompt && (
                  <button type="button" onClick={() => { setPrompt(previousPrompt); setPreviousPrompt(null); setRefineNotes([]); }} className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
                    <RotateCcw className="h-3 w-3" /> Undo
                  </button>
                )}
              </div>
              <ul className="list-disc pl-4 space-y-0.5">{refineNotes.map((n, i) => <li key={i}>{n}</li>)}</ul>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-end gap-2">
            <Button type="button" variant="outline" onClick={handleRefine} disabled={refining || prompt.trim().length < 5}>
              {refining ? <InlineLoader /> : <Wand2 className="h-3.5 w-3.5" />}{refining ? "Refining..." : "Refine Prompt"}
            </Button>
            <Button type="button" onClick={handleInterpret} disabled={interpreting || prompt.trim().length < 10}>
              {interpreting ? <InlineLoader /> : <Sparkles className="h-3.5 w-3.5" />}{interpreting ? "Interpreting..." : "Interpret Brief"}
            </Button>
          </div>
        </CardContent>
      </Card>
      <CampaignConfigForm
        name={name} setName={setName} config={config} setConfig={setConfig}
        resumes={resumes} integrations={integrations}
        resumeId={resumeId} setResumeId={setResumeId} integrationId={integrationId} setIntegrationId={setIntegrationId}
        targetCount={targetCount} setTargetCount={setTargetCount} maxCompanies={maxCompanies}
        autoSend={autoSend} setAutoSend={setAutoSend}
        includeResumeLink={includeResumeLink} setIncludeResumeLink={setIncludeResumeLink}
        resumeLinkUrl={resumeLinkUrl} setResumeLinkUrl={setResumeLinkUrl}
        resumeLinkParams={resumeLinkParams} setResumeLinkParams={setResumeLinkParams}
        creating={creating} canSubmit={prompt.trim().length >= 10}
        onSave={() => submit(false)} onLaunch={() => submit(true)}
      />
    </div>
  );
}
