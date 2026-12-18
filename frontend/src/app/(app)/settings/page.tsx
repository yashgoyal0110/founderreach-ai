"use client";

import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { AlertBanner, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

interface SuppressionItem {
  id: string;
  email: string;
  reason: string;
  source: string;
  created_at: string;
}

export default function SettingsPage() {
  const { user, refreshUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [timezone, setTimezone] = useState(user?.timezone || "UTC");
  const [dailyLimit, setDailyLimit] = useState(user?.daily_send_limit || 20);
  const [suppression, setSuppression] = useState<SuppressionItem[]>([]);
  const [newEmail, setNewEmail] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const loadSuppression = () => apiRequest<SuppressionItem[]>("/outreach/suppression").then(setSuppression).catch(() => {});

  useEffect(() => {
    if (user) {
      setFullName(user.full_name);
      setTimezone(user.timezone);
      setDailyLimit(user.daily_send_limit);
    }
    loadSuppression();
  }, [user]);

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(""); setNotice("");
    try {
      await apiRequest("/auth/me", { method: "PATCH", body: JSON.stringify({ full_name: fullName, timezone, daily_send_limit: Number(dailyLimit) }) });
      await refreshUser();
      setNotice("Profile settings saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Update failed");
    }
  };

  const addSuppression = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newEmail.trim()) return;
    await apiRequest("/outreach/suppression", { method: "POST", body: JSON.stringify({ email: newEmail.trim(), reason: "manual" }) });
    setNewEmail("");
    loadSuppression();
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">User Settings</h1>
        <p className="text-sm text-muted-foreground">Manage your profile, daily sending limits, and workspace suppression list.</p>
      </div>
      {error && <AlertBanner tone="red" title="Error" message={error} />}
      {notice && <AlertBanner tone="green" title="Saved" message={notice} />}

      <Card>
        <CardHeader><CardTitle>Account & Sending Limits</CardTitle></CardHeader>
        <CardContent>
          <form onSubmit={saveProfile} className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="text-xs font-medium">Full Name</label>
                <Input value={fullName} onChange={(e) => setFullName(e.target.value)} className="mt-1" />
              </div>
              <div>
                <label className="text-xs font-medium">Timezone</label>
                <Input value={timezone} onChange={(e) => setTimezone(e.target.value)} className="mt-1" />
              </div>
              <div>
                <label className="text-xs font-medium">Daily Outreach Limit (1-100)</label>
                <Input type="number" min={1} max={100} value={dailyLimit} onChange={(e) => setDailyLimit(Number(e.target.value) || 20)} className="mt-1" />
              </div>
            </div>
            <Button type="submit" size="sm">Save Settings</Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Suppression / Do-Not-Contact List</CardTitle>
          <CardDescription>Emails added here (or via opt-out replies) will never receive outreach or follow-ups.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={addSuppression} className="flex gap-2">
            <Input type="email" value={newEmail} onChange={(e) => setNewEmail(e.target.value)} placeholder="contact@company.com" />
            <Button type="submit" size="sm">Add</Button>
          </form>
          <div className="divide-y divide-border text-sm">
            {suppression.length === 0 ? <p className="text-xs text-muted-foreground">No suppressed addresses.</p> : suppression.map((s) => (
              <div key={s.id} className="flex items-center justify-between py-2">
                <div>
                  <span className="font-medium">{s.email}</span>
                  <span className="ml-2 text-xs text-muted-foreground">({s.reason} · {s.source})</span>
                </div>
                <button onClick={() => apiRequest(`/outreach/suppression/${s.id}`, { method: "DELETE" }).then(loadSuppression)} className="text-red-500 p-1">
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
