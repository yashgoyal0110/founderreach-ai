"use client";

import { RefreshCw } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, StatusBadge } from "@/components/ui/primitives";

export interface AdminCampaignRow {
  id: string;
  name: string;
  owner_email: string;
  status: string;
  progress_percent: number;
  target_company_count: number;
  error_message: string | null;
}

export interface AdminJobRow {
  id: string;
  job_type: string;
  stage: string;
  status: string;
  attempts: number;
  progress_message: string | null;
  error_message: string | null;
}

export interface AdminAIRequestRow {
  id: string;
  agent_name: string;
  model_name: string;
  used_fallback: boolean;
  used_search_grounding: boolean;
  status: string;
  latency_ms: number;
  created_at: string;
}

export function AdminOpsPanel({
  campaigns,
  jobs,
  aiRequests,
  onReload,
  onNotice,
}: {
  campaigns: AdminCampaignRow[];
  jobs: AdminJobRow[];
  aiRequests: AdminAIRequestRow[];
  onReload: () => void;
  onNotice: (msg: string) => void;
}) {
  const controlCampaign = async (id: string, action: "pause" | "resume" | "cancel") => {
    await apiRequest(`/admin/campaigns/${id}/${action}`, { method: "POST" });
    onNotice(`Campaign ${action}d.`);
    onReload();
  };

  const recoverJobs = async () => {
    const res = await apiRequest<{ recovered: number }>("/admin/jobs/recover", { method: "POST" });
    onNotice(`Job recovery completed (${res.recovered} re-queued).`);
    onReload();
  };

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader><CardTitle>All Platform Campaigns ({campaigns.length})</CardTitle></CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-border text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-3">Campaign</th>
                <th className="py-2 pr-3">Owner</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Progress</th>
                <th className="py-2 text-right">Controls</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {campaigns.map((c) => (
                <tr key={c.id}>
                  <td className="py-2.5 pr-3 font-medium">{c.name}</td>
                  <td className="py-2.5 pr-3 text-xs text-muted-foreground">{c.owner_email}</td>
                  <td className="py-2.5 pr-3"><StatusBadge status={c.status} /></td>
                  <td className="py-2.5 pr-3 text-xs">{c.progress_percent}%</td>
                  <td className="py-2.5 text-right space-x-1">
                    {c.status === "PAUSED" ? (
                      <Button variant="outline" size="sm" onClick={() => controlCampaign(c.id, "resume")}>Resume</Button>
                    ) : (
                      <Button variant="outline" size="sm" onClick={() => controlCampaign(c.id, "pause")}>Pause</Button>
                    )}
                    <Button variant="ghost" size="sm" onClick={() => controlCampaign(c.id, "cancel")}>Cancel</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Background Jobs ({jobs.length})</CardTitle>
            <Button variant="outline" size="sm" onClick={recoverJobs}><RefreshCw className="h-3.5 w-3.5" /> Recover Stalled</Button>
          </CardHeader>
          <CardContent className="space-y-2 max-h-72 overflow-y-auto text-xs">
            {jobs.map((j) => (
              <div key={j.id} className="rounded-lg border border-border p-2.5 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-medium truncate">{j.job_type} · {j.stage}</div>
                  <div className="text-muted-foreground truncate">{j.progress_message || j.error_message || "—"}</div>
                </div>
                <StatusBadge status={j.status} />
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Recent Gemini Calls ({aiRequests.length})</CardTitle></CardHeader>
          <CardContent className="space-y-2 max-h-72 overflow-y-auto text-xs">
            {aiRequests.map((r) => (
              <div key={r.id} className="rounded-lg border border-border p-2.5 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-medium truncate">{r.agent_name}</div>
                  <div className="text-muted-foreground flex flex-wrap items-center gap-1.5 mt-0.5">
                    <Badge tone="blue">{r.model_name}</Badge>
                    <span>{r.latency_ms}ms</span>
                    {r.used_search_grounding && <Badge tone="neutral">Search</Badge>}
                    {r.used_fallback && <Badge tone="amber">Fallback</Badge>}
                  </div>
                </div>
                <StatusBadge status={r.status} />
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
