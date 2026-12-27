"use client";

import type { CampaignConfig, EmailIntegration, ResumeRecord } from "@/lib/types";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { CustomSelect } from "@/components/ui/CustomSelect";
import { CampaignTargetingCard } from "@/components/campaigns/CampaignTargetingCard";

export function CampaignConfigForm({
  name, setName, config, setConfig, resumes, integrations,
  resumeId, setResumeId, integrationId, setIntegrationId,
  targetCount, setTargetCount, maxCompanies = 50,
  autoSend, setAutoSend, includeResumeLink, setIncludeResumeLink,
  resumeLinkUrl, setResumeLinkUrl, resumeLinkParams = "", setResumeLinkParams,
  creating, canSubmit, onSave, onLaunch,
}: {
  name: string; setName: (s: string) => void;
  config: CampaignConfig; setConfig: (c: CampaignConfig) => void;
  resumes: ResumeRecord[]; integrations: EmailIntegration[];
  resumeId: string; setResumeId: (s: string) => void;
  integrationId: string; setIntegrationId: (s: string) => void;
  targetCount: number; setTargetCount: (n: number) => void;
  maxCompanies?: number;
  autoSend: boolean; setAutoSend: (b: boolean) => void;
  includeResumeLink: boolean; setIncludeResumeLink: (b: boolean) => void;
  resumeLinkUrl: string; setResumeLinkUrl: (s: string) => void;
  resumeLinkParams?: string; setResumeLinkParams?: (s: string) => void;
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
              <CustomSelect
                ariaLabel="Locked Resume Version"
                value={resumeId}
                onChange={setResumeId}
                placeholder="Select uploaded resume..."
                options={[
                  { value: "", label: "Select uploaded resume..." },
                  ...resumes.map((r) => ({ value: r.id, label: `v${r.version_number} · ${r.original_filename}` })),
                ]}
                className="mt-1"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Sending Email Account</label>
              <CustomSelect
                ariaLabel="Sending Email Account"
                value={integrationId}
                onChange={setIntegrationId}
                options={[
                  { value: "", label: "Default connected account" },
                  ...integrations.map((i) => ({ value: i.id, label: `${i.provider.toUpperCase()} · ${i.email_address}` })),
                ]}
                className="mt-1"
              />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Companies to Discover (max {maxCompanies})</label>
              <Input type="number" min={1} max={maxCompanies} value={targetCount} onChange={(e) => setTargetCount(Math.max(1, Math.min(maxCompanies, Number(e.target.value) || 10)))} className="mt-1" />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Daily Sending Limit</label>
              <Input type="number" min={1} max={100} value={config.daily_outreach_limit} onChange={(e) => setConfig({ ...config, daily_outreach_limit: Number(e.target.value) || 20 })} className="mt-1" />
            </div>
            <div>
              <label className="text-xs font-medium text-muted-foreground">Remote Preference</label>
              <CustomSelect
                ariaLabel="Remote Preference"
                value={config.remote_preference}
                onChange={(v) => setConfig({ ...config, remote_preference: v })}
                options={[
                  { value: "any", label: "Any (Remote / Onsite / Hybrid)" },
                  { value: "remote", label: "Remote Preferred" },
                  { value: "remote_or_relocation", label: "Remote or Relocation" },
                  { value: "onsite", label: "Onsite / Hybrid" },
                ]}
                className="mt-1"
              />
            </div>
          </div>

          <div className="flex flex-col gap-3 rounded-xl border border-border/70 bg-muted/35 p-4 text-xs">
            <label className="flex items-center gap-2.5 cursor-pointer font-medium text-foreground">
              <input type="checkbox" checked={includeResumeLink} onChange={(e) => setIncludeResumeLink(e.target.checked)} className="rounded border-border accent-primary" />
              <span>Attach resume as a link in every email</span>
            </label>
            {includeResumeLink && (
              <div className="pl-6 grid gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <label className="block text-[11px] text-muted-foreground">Public Resume Link (Portfolio PDF, Google Drive, etc.)</label>
                  <Input
                    type="url"
                    value={resumeLinkUrl}
                    onChange={(e) => setResumeLinkUrl(e.target.value)}
                    placeholder="https://cv.yoursite.site/ or https://drive.google.com/..."
                  />
                </div>
                {setResumeLinkParams && (
                  <div className="space-y-1">
                    <label className="block text-[11px] text-muted-foreground">Optional URL Parameter (merged with ?v=cm-XXXXX)</label>
                    <Input
                      value={resumeLinkParams}
                      onChange={(e) => setResumeLinkParams(e.target.value)}
                      placeholder="Optional — e.g. ref=outreach or role=ai"
                    />
                  </div>
                )}
              </div>
            )}
            <label className="flex items-center gap-2.5 cursor-pointer">
              <input type="checkbox" checked={autoSend} onChange={(e) => setAutoSend(e.target.checked)} className="rounded border-border accent-primary" />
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
