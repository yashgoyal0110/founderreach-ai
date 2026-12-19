"use client";

import type { CampaignConfig, EmailIntegration, ResumeRecord } from "@/lib/types";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { CampaignTargetingCard } from "@/components/campaigns/CampaignTargetingCard";

export function CampaignConfigForm({
  name, setName, config, setConfig, resumes, integrations,
  resumeId, setResumeId, integrationId, setIntegrationId,
  targetCount, setTargetCount, followupsEnabled, setFollowupsEnabled,
  autoSend, setAutoSend, creating, canSubmit, onSave, onLaunch,
}: {
  name: string; setName: (s: string) => void;
  config: CampaignConfig; setConfig: (c: CampaignConfig) => void;
  resumes: ResumeRecord[]; integrations: EmailIntegration[];
  resumeId: string; setResumeId: (s: string) => void;
  integrationId: string; setIntegrationId: (s: string) => void;
  targetCount: number; setTargetCount: (n: number) => void;
  followupsEnabled: boolean; setFollowupsEnabled: (b: boolean) => void;
  autoSend: boolean; setAutoSend: (b: boolean) => void;
  creating: boolean; canSubmit: boolean;
  onSave: () => void; onLaunch: () => void;
}) {
  return (
    <div className="space-y-5">
      <CampaignTargetingCard config={config} setConfig={setConfig} />

      <Card>
        <CardHeader>
          <CardTitle>Execution & Delivery Settings</CardTitle>
          <CardDescription>Choose your locked resume version, mailbox, and pacing limits.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="text-xs font-medium text-muted-foreground">Campaign Name</label>
              <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Seed AI Backend Outreach" className="mt-1" />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Locked Resume Version</label>
              <select value={resumeId} onChange={(e) => setResumeId(e.target.value)} className="mt-1 flex h-9 w-full rounded-lg border border-border bg-background px-3 text-sm focus:border-primary/60 focus:outline-none">
                <option value="">Select uploaded resume...</option>
                {resumes.map((r) => <option key={r.id} value={r.id}>v{r.version_number} · {r.original_filename}</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Sending Email Account</label>
              <select value={integrationId} onChange={(e) => setIntegrationId(e.target.value)} className="mt-1 flex h-9 w-full rounded-lg border border-border bg-background px-3 text-sm focus:border-primary/60 focus:outline-none">
                <option value="">Default connected account</option>
                {integrations.map((i) => <option key={i.id} value={i.id}>{i.provider.toUpperCase()} · {i.email_address}</option>)}
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Companies to Discover</label>
              <Input type="number" min={1} max={50} value={targetCount} onChange={(e) => setTargetCount(Number(e.target.value) || 10)} className="mt-1" />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Daily Sending Limit</label>
              <Input type="number" min={1} max={100} value={config.daily_outreach_limit} onChange={(e) => setConfig({ ...config, daily_outreach_limit: Number(e.target.value) || 20 })} className="mt-1" />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Remote Preference</label>
              <select value={config.remote_preference} onChange={(e) => setConfig({ ...config, remote_preference: e.target.value })} className="mt-1 flex h-9 w-full rounded-lg border border-border bg-background px-3 text-sm focus:border-primary/60 focus:outline-none">
                <option value="any">Any (Remote / Onsite / Hybrid)</option>
                <option value="remote">Remote Preferred</option>
                <option value="remote_or_relocation">Remote or Relocation</option>
                <option value="onsite">Onsite / Hybrid</option>
              </select>
            </div>
          </div>

          <div className="flex flex-col gap-2.5 rounded-xl bg-muted/40 p-3.5 text-xs">
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input type="checkbox" checked={followupsEnabled} onChange={(e) => setFollowupsEnabled(e.target.checked)} className="rounded border-border text-primary" />
              <span>Enable controlled follow-ups (automatically stopped on reply or opt-out)</span>
            </label>
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input type="checkbox" checked={autoSend} onChange={(e) => setAutoSend(e.target.checked)} className="rounded border-border text-primary" />
              <span>Explicitly authorize auto-sending verified, audit-passed emails (off by default)</span>
            </label>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2.5 pt-2">
            <Button onClick={onSave} variant="outline" disabled={creating || !canSubmit}>Save Draft</Button>
            <Button onClick={onLaunch} disabled={creating || !canSubmit || !resumeId}>
              {creating ? "Launching..." : "Create & Launch Research"}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
