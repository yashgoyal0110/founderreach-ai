"use client";

import { Play, RefreshCw } from "lucide-react";
import type { Campaign } from "@/lib/types";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, StatusBadge } from "@/components/ui/primitives";
import { CustomSelect } from "@/components/ui/CustomSelect";
import { InlineLoader } from "@/components/ui/KestrelLoader";

export interface FollowupJobRow {
  id: string;
  status: string;
  stage: string;
  progress_message: string | null;
  error_message: string | null;
  logs: Array<{ ts: string; stage: string; message: string }>;
  created_at: string;
  finished_at: string | null;
}

export function BulkFollowupJobCard({
  campaigns,
  campaignId,
  setCampaignId,
  minDays,
  setMinDays,
  eligibleCount,
  startingAll,
  latestJob,
  syncing = false,
  onStartAll,
  onRefresh,
}: {
  campaigns: Campaign[];
  campaignId: string;
  setCampaignId: (v: string) => void;
  minDays: number;
  setMinDays: (n: number) => void;
  eligibleCount: number;
  startingAll: boolean;
  latestJob: FollowupJobRow | null;
  syncing?: boolean;
  onStartAll: () => void;
  onRefresh: () => void;
}) {
  const isJobActive = latestJob && (latestJob.status === "queued" || latestJob.status === "running");

  return (
    <Card className="border-primary/20 bg-gradient-to-br from-primary/[0.04] via-card to-card">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="text-base">Manual Follow-Up Job Control</CardTitle>
            <CardDescription>
              Automatic cron follow-ups are off. Trigger follow-ups per email below, or start a background follow-up job for all eligible unreplied emails here.
            </CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={onRefresh} disabled={syncing}>
            {syncing ? <InlineLoader /> : <RefreshCw className="h-3.5 w-3.5" />}
            {syncing ? "Syncing..." : "Sync Bounces & Replies"}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <div className="space-y-1 min-w-[190px]">
            <label className="block text-[11px] font-medium text-muted-foreground">Campaign Scope</label>
            <CustomSelect
              size="sm"
              ariaLabel="Campaign Scope"
              value={campaignId}
              onChange={(v) => setCampaignId(v)}
              options={[
                { value: "", label: "All Campaigns" },
                ...campaigns.map((c) => ({ value: c.id, label: c.name })),
              ]}
              className="h-9"
            />
          </div>

          <div className="space-y-1 min-w-[205px]">
            <label className="block text-[11px] font-medium text-muted-foreground">Minimum Wait Since Last Email</label>
            <CustomSelect
              size="sm"
              ariaLabel="Minimum Wait Since Last Email"
              value={String(minDays)}
              onChange={(v) => setMinDays(Number(v))}
              options={[
                { value: "0", label: "Any time (all unreplied)" },
                { value: "2", label: "2+ days since last email" },
                { value: "3", label: "3+ days since last email" },
                { value: "5", label: "5+ days since last email" },
                { value: "7", label: "7+ days since last email" },
              ]}
              className="h-9"
            />
          </div>

          <Button
            onClick={onStartAll}
            disabled={startingAll || Boolean(isJobActive) || eligibleCount === 0}
            className="ml-auto"
          >
            {startingAll || isJobActive ? <InlineLoader /> : <Play className="h-3.5 w-3.5" />}
            {isJobActive
              ? "Follow-Up Job Running..."
              : `Start Follow-Up Job (${eligibleCount} Eligible)`}
          </Button>
        </div>

        {latestJob && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/80 bg-background/80 px-3.5 py-2.5 text-xs">
            <div className="flex items-center gap-2 min-w-0">
              {isJobActive && <InlineLoader />}
              <span className="font-medium text-foreground">Latest Job:</span>
              <span className="truncate text-muted-foreground">{latestJob.progress_message || latestJob.status}</span>
            </div>
            <StatusBadge status={latestJob.status} />
          </div>
        )}
      </CardContent>
    </Card>
  );
}
