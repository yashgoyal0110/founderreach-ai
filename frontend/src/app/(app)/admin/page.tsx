"use client";

import { useEffect, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { AlertBanner, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { KestrelLoader } from "@/components/ui/KestrelLoader";
import { AdminGeminiCard, type GeminiCfg } from "@/components/admin/AdminGeminiCard";
import { AdminResearchCard, type ResearchCfg } from "@/components/admin/AdminResearchCard";
import { AdminPolicyCard, type WritingPolicyState } from "@/components/admin/AdminPolicyCard";
import { AdminUsersCard, type AdminUser } from "@/components/admin/AdminUsersCard";
import { AdminOpsPanel, type AdminAIRequestRow, type AdminCampaignRow, type AdminJobRow } from "@/components/admin/AdminOpsPanel";

interface AdminMetrics { total_users: number; total_campaigns: number; total_tokens: number; estimated_cost_usd: number; }
interface PolicyVersionRow { id: string; version_number: number; is_active: boolean; change_notes: string | null; }

export default function AdminDashboardPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState<"models" | "users" | "ops">("models");
  const [gemini, setGemini] = useState<GeminiCfg | null>(null);
  const [research, setResearch] = useState<ResearchCfg | null>(null);
  const [models, setModels] = useState<string[]>([]);
  const [policy, setPolicy] = useState<WritingPolicyState | null>(null);
  const [versions, setVersions] = useState<PolicyVersionRow[]>([]);
  const [metrics, setMetrics] = useState<AdminMetrics | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [campaigns, setCampaigns] = useState<AdminCampaignRow[]>([]);
  const [jobs, setJobs] = useState<AdminJobRow[]>([]);
  const [aiRequests, setAiRequests] = useState<AdminAIRequestRow[]>([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = async () => {
    try {
      const [g, rs, mList, p, m, u, c, j, r] = await Promise.all([
        apiRequest<GeminiCfg>("/admin/settings/gemini"),
        apiRequest<ResearchCfg>("/admin/settings/research"),
        apiRequest<{ models: string[] }>("/admin/models"),
        apiRequest<{ active: WritingPolicyState; versions: PolicyVersionRow[] }>("/admin/writing-policy"),
        apiRequest<AdminMetrics>("/admin/metrics"),
        apiRequest<AdminUser[]>("/admin/users"),
        apiRequest<AdminCampaignRow[]>("/admin/campaigns"),
        apiRequest<AdminJobRow[]>("/admin/jobs"),
        apiRequest<AdminAIRequestRow[]>("/admin/ai-requests"),
      ]);
      setGemini(g); setResearch(rs); setModels(mList.models || []); setPolicy(p.active); setVersions(p.versions || []);
      setMetrics(m); setUsers(u); setCampaigns(c); setJobs(j); setAiRequests(r);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Admin data unavailable");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { if (user?.role === "super_admin") load(); }, [user]);
  if (user?.role !== "super_admin") return <AlertBanner tone="red" title="Access Denied" message="Super Admin privileges required." />;
  if (loading && !metrics) return <KestrelLoader label="Loading Kestrel Admin Console..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Super Admin Console</h1>
          <p className="text-sm text-muted-foreground">Full platform control over Gemini multi-model routing, writing policies, users, campaigns, and jobs.</p>
        </div>
        <div className="inline-flex rounded-xl border border-border bg-card p-1 text-xs">
          {([["models", "Models & Policy"], ["users", "Users & Access"], ["ops", "Campaigns, Jobs & AI Logs"]] as const).map(([id, label]) => (
            <button key={id} onClick={() => setTab(id)} className={`rounded-lg px-3 py-1.5 font-medium transition-colors ${tab === id ? "bg-primary/15 text-primary" : "text-muted-foreground hover:text-foreground"}`}>{label}</button>
          ))}
        </div>
      </div>

      {error && <AlertBanner tone="red" title="Error" message={error} />}
      {notice && <AlertBanner tone="green" title="Success" message={notice} />}

      {metrics && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[["Total Users", metrics.total_users], ["Total Campaigns", metrics.total_campaigns], ["Gemini Tokens", metrics.total_tokens.toLocaleString()], ["Est. AI Spend", `$${metrics.estimated_cost_usd}`]].map(([k, v]) => (
            <Card key={String(k)}>
              <CardHeader className="pb-1"><span className="text-xs text-muted-foreground">{k}</span></CardHeader>
              <CardContent><div className="text-2xl font-semibold">{v}</div></CardContent>
            </Card>
          ))}
        </div>
      )}

      {tab === "models" && (
        <div className="space-y-5">
          {gemini && <AdminGeminiCard gemini={gemini} setGemini={setGemini} availableModels={models} onSaved={setNotice} onError={setError} />}
          {research && <AdminResearchCard research={research} setResearch={setResearch} onSaved={setNotice} onError={setError} />}
          {policy && <AdminPolicyCard policy={policy} setPolicy={setPolicy} onSaved={(m) => { setNotice(m); load(); }} onError={setError} />}
          {versions.length > 0 && (
            <Card>
              <CardHeader><CardTitle>Policy Version History</CardTitle></CardHeader>
              <CardContent className="space-y-2 text-xs">
                {versions.map((v) => (
                  <div key={v.id} className="flex items-center justify-between rounded-lg border border-border px-3 py-2">
                    <div><span className="font-semibold">v{v.version_number}</span> · {v.change_notes || "Update"}</div>
                    {v.is_active ? <span className="font-medium text-emerald-700 dark:text-emerald-300">Active</span> : (
                      <Button variant="outline" size="sm" onClick={() => apiRequest(`/admin/writing-policy/${v.id}/activate`, { method: "POST" }).then(() => { setNotice(`Activated policy v${v.version_number}`); load(); })}>Activate</Button>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
      )}
      {tab === "users" && <AdminUsersCard users={users} onReload={load} />}
      {tab === "ops" && <AdminOpsPanel campaigns={campaigns} jobs={jobs} aiRequests={aiRequests} onReload={load} onNotice={setNotice} />}
    </div>
  );
}
