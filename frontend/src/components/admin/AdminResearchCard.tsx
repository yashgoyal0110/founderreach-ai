"use client";

import { useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { InlineLoader } from "@/components/ui/KestrelLoader";

export interface ResearchCfg {
  search_provider: string;
  daily_search_quota: number;
  max_companies_per_campaign: number;
}

export function AdminResearchCard({
  research,
  setResearch,
  onSaved,
  onError,
}: {
  research: ResearchCfg;
  setResearch: (r: ResearchCfg) => void;
  onSaved: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    onError("");
    try {
      const updated = await apiRequest<ResearchCfg>("/admin/settings/research", {
        method: "PUT",
        body: JSON.stringify(research),
      });
      setResearch(updated);
      onSaved(`Research limits saved (max ${updated.max_companies_per_campaign} companies per campaign).`);
    } catch (err) {
      onError(err instanceof ApiError ? err.detail : "Could not save research limits");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Company Discovery & Research Limits</CardTitle>
        <CardDescription>Configure the maximum number of companies users can discover per campaign (1–500) and daily search quota.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3 text-xs">
          <div>
            <label className="text-muted-foreground">Max Companies per Campaign</label>
            <Input
              type="number"
              min={1}
              max={500}
              value={research.max_companies_per_campaign}
              onChange={(e) => setResearch({ ...research, max_companies_per_campaign: Math.max(1, Math.min(500, Number(e.target.value) || 50)) })}
              className="mt-1"
            />
          </div>
          <div>
            <label className="text-muted-foreground">Daily Search Quota</label>
            <Input
              type="number"
              min={10}
              max={100000}
              value={research.daily_search_quota}
              onChange={(e) => setResearch({ ...research, daily_search_quota: Math.max(10, Number(e.target.value) || 500) })}
              className="mt-1"
            />
          </div>
          <div>
            <label className="text-muted-foreground">Search Grounding Provider</label>
            <Input
              value={research.search_provider}
              onChange={(e) => setResearch({ ...research, search_provider: e.target.value })}
              className="mt-1"
            />
          </div>
        </div>
        <Button onClick={save} disabled={saving}>
          {saving ? <InlineLoader /> : null}{saving ? "Saving..." : "Save Research Limits"}
        </Button>
      </CardContent>
    </Card>
  );
}
