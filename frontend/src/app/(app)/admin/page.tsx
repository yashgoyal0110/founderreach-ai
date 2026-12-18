"use client";

import { useEffect, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { AlertBanner, Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { AdminPolicyCard, type WritingPolicyState } from "@/components/admin/AdminPolicyCard";
import { AdminUsersCard, type AdminUser } from "@/components/admin/AdminUsersCard";

interface GeminiCfg {
  api_key_configured: boolean;
  api_key_source: string;
  default_model: string;
  fallback_model: string;
  temperature: number;
  max_output_tokens: number;
  timeout_seconds: number;
  requests_per_minute_limit: number;
  enable_search_grounding: boolean;
  enable_url_context: boolean;
}

interface AdminMetrics {
  total_users: number;
  total_campaigns: number;
  total_ai_calls: number;
  failed_ai_calls: number;
  total_tokens: number;
  estimated_cost_usd: number;
  jobs_running: number;
  jobs_failed: number;
}

export default function AdminDashboardPage() {
  const { user } = useAuth();
  const [gemini, setGemini] = useState<GeminiCfg | null>(null);
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [policy, setPolicy] = useState<WritingPolicyState | null>(null);
  const [metrics, setMetrics] = useState<AdminMetrics | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const [g, p, m, u] = await Promise.all([
        apiRequest<GeminiCfg>("/admin/settings/gemini"),
        apiRequest<{ active: WritingPolicyState }>("/admin/writing-policy"),
        apiRequest<AdminMetrics>("/admin/metrics"),
        apiRequest<AdminUser[]>("/admin/users"),
      ]);
      setGemini(g); setPolicy(p.active); setMetrics(m); setUsers(u);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Admin data unavailable");
    }
  };

  useEffect(() => {
    if (user?.role === "super_admin") load();
  }, [user]);

  if (user?.role !== "super_admin") {
    return <AlertBanner tone="red" title="Access Denied" message="Super Admin privileges are required to view platform configuration." />;
  }

  const saveGemini = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!gemini) return;
    setError(""); setNotice("");
    try {
      const updated = await apiRequest<GeminiCfg>("/admin/settings/gemini", {
        method: "PUT",
        body: JSON.stringify({ ...gemini, api_key: apiKeyInput.trim() || undefined }),
      });
      setGemini(updated);
      setApiKeyInput("");
      setNotice("Gemini settings saved (API key encrypted at rest).");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to save Gemini settings");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Platform Admin Console</h1>
        <p className="text-sm text-muted-foreground">Manage Gemini models, versioned writing policies, and operational health. Private user resumes and email contents are never accessible here.</p>
      </div>
      {error && <AlertBanner tone="red" title="Error" message={error} />}
      {notice && <AlertBanner tone="green" title="Saved" message={notice} />}

      {metrics && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["Total Users", metrics.total_users],
            ["Total Campaigns", metrics.total_campaigns],
            ["Gemini Tokens", metrics.total_tokens.toLocaleString()],
            ["Est. AI Spend", `$${metrics.estimated_cost_usd}`],
          ].map(([k, v]) => (
            <Card key={String(k)}>
              <CardHeader className="pb-1"><span className="text-xs text-muted-foreground">{k}</span></CardHeader>
              <CardContent><div className="text-2xl font-semibold">{v}</div></CardContent>
            </Card>
          ))}
        </div>
      )}

      {gemini && (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Gemini AI Configuration</CardTitle>
              <Badge tone={gemini.api_key_configured ? "green" : "amber"}>
                {gemini.api_key_configured ? `Key Set (${gemini.api_key_source})` : "API Key Missing"}
              </Badge>
            </div>
            <CardDescription>Primary & fallback models apply dynamically across all AI agents.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={saveGemini} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Input type="password" placeholder="New Gemini API Key (optional)" value={apiKeyInput} onChange={(e) => setApiKeyInput(e.target.value)} />
              <Input placeholder="Default Model" value={gemini.default_model} onChange={(e) => setGemini({ ...gemini, default_model: e.target.value })} />
              <Input placeholder="Fallback Model" value={gemini.fallback_model} onChange={(e) => setGemini({ ...gemini, fallback_model: e.target.value })} />
              <Input type="number" step="0.1" placeholder="Temperature" value={gemini.temperature} onChange={(e) => setGemini({ ...gemini, temperature: Number(e.target.value) })} />
              <Input type="number" placeholder="RPM Limit" value={gemini.requests_per_minute_limit} onChange={(e) => setGemini({ ...gemini, requests_per_minute_limit: Number(e.target.value) })} />
              <Button type="submit">Save Gemini Settings</Button>
            </form>
          </CardContent>
        </Card>
      )}

      {policy && <AdminPolicyCard policy={policy} setPolicy={setPolicy} onSaved={setNotice} onError={setError} />}
      <AdminUsersCard users={users} onToggle={(u) => apiRequest(`/admin/users/${u.id}`, { method: "PATCH", body: JSON.stringify({ is_active: !u.is_active }) }).then(load)} />
    </div>
  );
}
