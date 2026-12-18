"use client";

import type { CampaignConfig, EmailIntegration, ResumeRecord } from "@/lib/types";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

const toCsv = (arr: string[]) => arr.join(", ");
const fromCsv = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);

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
    <Card>
      <CardHeader>
        <CardTitle>2. Interpreted Configuration</CardTitle>
        <CardDescription>Review and refine structured targets before saving or launching.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="text-xs font-medium">Campaign Name</label>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Seed AI Backend Outreach" className="mt-1" />
          </div>
          <div>
            <label className="text-xs font-medium">Resume Version (locked for campaign)</label>
            <select value={resumeId} onChange={(e) => setResumeId(e.target.value)} className="mt-1 flex h-9 w-full rounded-md border border-border bg-background px-3 text-sm">
              <option value="">Select uploaded resume...</option>
              {resumes.map((r) => <option key={r.id} value={r.id}>v{r.version_number} · {r.original_filename}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs font-medium">Sending Email Account</label>
            <select value={integrationId} onChange={(e) => setIntegrationId(e.target.value)} className="mt-1 flex h-9 w-full rounded-md border border-border bg-background px-3 text-sm">
              <option value="">Default connected account</option>
              {integrations.map((i) => <option key={i.id} value={i.id}>{i.provider.toUpperCase()} · {i.email_address}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs font-medium">Target Companies</label>
            <Input type="number" min={1} max={50} value={targetCount} onChange={(e) => setTargetCount(Number(e.target.value) || 10)} className="mt-1" />
          </div>
          {(
            [
              ["target_roles", "Target Roles"],
              ["industries", "Industries"],
              ["geographies", "Geographies"],
              ["company_stages", "Company Stages"],
              ["target_contacts", "Target Decision-Makers"],
              ["technologies", "Technologies"],
            ] as const
          ).map(([field, label]) => (
            <div key={field}>
              <label className="text-xs font-medium">{label}</label>
              <Input value={toCsv(config[field])} onChange={(e) => setConfig({ ...config, [field]: fromCsv(e.target.value) })} className="mt-1" />
            </div>
          ))}
          <div>
            <label className="text-xs font-medium">Daily Outreach Limit</label>
            <Input type="number" min={1} max={100} value={config.daily_outreach_limit} onChange={(e) => setConfig({ ...config, daily_outreach_limit: Number(e.target.value) || 20 })} className="mt-1" />
          </div>
          <div>
            <label className="text-xs font-medium">Remote Preference</label>
            <Input value={config.remote_preference} onChange={(e) => setConfig({ ...config, remote_preference: e.target.value })} className="mt-1" />
          </div>
        </div>

        <div className="flex flex-wrap gap-6 pt-2 text-xs">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={followupsEnabled} onChange={(e) => setFollowupsEnabled(e.target.checked)} />
            Enable controlled follow-ups (paused automatically on reply or opt-out)
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={autoSend} onChange={(e) => setAutoSend(e.target.checked)} />
            Explicitly authorize auto-sending verified, audit-passed emails
          </label>
        </div>

        <div className="flex items-center gap-3 pt-2">
          <Button onClick={onSave} variant="outline" disabled={creating || !canSubmit}>Save Draft Campaign</Button>
          <Button onClick={onLaunch} disabled={creating || !canSubmit || !resumeId}>
            {creating ? "Launching..." : "Create & Launch Research"}
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
