"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import type { Campaign, CampaignConfig, EmailIntegration, ResumeRecord } from "@/lib/types";
import { AlertBanner, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Textarea } from "@/components/ui/primitives";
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
  const [name, setName] = useState("");
  const [config, setConfig] = useState<CampaignConfig>(DEFAULT_CONFIG);
  const [clarifications, setClarifications] = useState<string[]>([]);
  const [resumes, setResumes] = useState<ResumeRecord[]>([]);
  const [integrations, setIntegrations] = useState<EmailIntegration[]>([]);
  const [resumeId, setResumeId] = useState("");
  const [integrationId, setIntegrationId] = useState("");
  const [targetCount, setTargetCount] = useState(10);
  const [followupsEnabled, setFollowupsEnabled] = useState(true);
  const [autoSend, setAutoSend] = useState(false);
  const [interpreting, setInterpreting] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest<ResumeRecord[]>("/resumes").catch(() => []),
      apiRequest<EmailIntegration[]>("/integrations").catch(() => []),
    ]).then(([rs, is]) => {
      setResumes(rs);
      setIntegrations(is);
      const act = rs.find((r) => r.is_active) || rs[0];
      if (act) setResumeId(act.id);
      const def = is.find((i) => i.is_default) || is[0];
      if (def) setIntegrationId(def.id);
    });
  }, []);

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
          target_company_count: targetCount, followups_enabled: followupsEnabled,
          auto_send_authorized: autoSend, launch_immediately: launch,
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
        <p className="mt-1 text-sm text-muted-foreground">Describe who you want to reach in plain English. Gemini extracts structured tags you can refine before launching.</p>
      </div>
      {error && <AlertBanner tone="red" title="Error" message={error} />}
      {clarifications.length > 0 && <AlertBanner tone="amber" title="Clarification Requested" message={clarifications.join(" ")} />}
      <Card className="border-primary/20 bg-gradient-to-b from-primary/[0.03] to-card">
        <CardHeader>
          <CardTitle className="flex items-center gap-2"><Sparkles className="h-4 w-4 text-primary" /> Campaign Brief</CardTitle>
          <CardDescription>Write one instruction covering target roles, startup stages, industries, and locations.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Textarea rows={3} value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Find early-stage robotics and AI startups in the US, Europe, and India (Seed to Series A). Target founders and CTOs for robotics & backend engineering roles." />
          <div className="flex justify-end">
            <Button type="button" onClick={handleInterpret} disabled={interpreting}>
              <Sparkles className="h-4 w-4" />{interpreting ? "Interpreting..." : "Interpret Brief"}
            </Button>
          </div>
        </CardContent>
      </Card>
      <CampaignConfigForm
        name={name} setName={setName} config={config} setConfig={setConfig}
        resumes={resumes} integrations={integrations}
        resumeId={resumeId} setResumeId={setResumeId} integrationId={integrationId} setIntegrationId={setIntegrationId}
        targetCount={targetCount} setTargetCount={setTargetCount}
        followupsEnabled={followupsEnabled} setFollowupsEnabled={setFollowupsEnabled}
        autoSend={autoSend} setAutoSend={setAutoSend}
        creating={creating} canSubmit={prompt.trim().length >= 10}
        onSave={() => submit(false)} onLaunch={() => submit(true)}
      />
    </div>
  );
}
