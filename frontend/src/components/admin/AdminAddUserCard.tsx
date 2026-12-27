"use client";

import { useState } from "react";
import { Check, Copy, UserPlus } from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import { AlertBanner, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { CustomSelect } from "@/components/ui/CustomSelect";
import { InlineLoader } from "@/components/ui/KestrelLoader";

export function AdminAddUserCard({ onCreated }: { onCreated: () => void }) {
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ full_name: "", email: "", password: "", role: "user", daily_send_limit: "20" });
  const [msg, setMsg] = useState("");
  const [createdToken, setCreatedToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [err, setErr] = useState("");

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(""); setMsg(""); setCreatedToken(null); setCopied(false); setCreating(true);
    try {
      const created = await apiRequest<{ email: string; login_token?: string | null }>("/admin/users", {
        method: "POST",
        body: JSON.stringify({
          full_name: form.full_name.trim() || undefined,
          email: form.email.trim(),
          password: form.password,
          role: form.role,
          daily_send_limit: Number(form.daily_send_limit) || 20,
        }),
      });
      setMsg(`Created account for ${created.email}. They can sign in with email & password or paste their access token at /login.`);
      if (created.login_token) setCreatedToken(created.login_token);
      setForm({ full_name: "", email: "", password: "", role: "user", daily_send_limit: "20" });
      onCreated();
    } catch (error) {
      setErr(error instanceof ApiError ? error.detail : "Failed to create user");
    } finally {
      setCreating(false);
    }
  };

  const copyToken = async () => {
    if (!createdToken || typeof navigator === "undefined" || !navigator.clipboard) return;
    await navigator.clipboard.writeText(createdToken);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><UserPlus className="h-4 w-4 text-primary" /> Add New User</CardTitle>
        <CardDescription>Create a new account with email, password, and an automatic one-paste login token.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {err && <AlertBanner tone="red" title="Error" message={err} />}
        {msg && <AlertBanner tone="green" title="User Created" message={msg} />}
        {createdToken && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/25 bg-primary/5 px-3 py-2 text-xs">
            <div className="min-w-0">
              <span className="font-medium text-foreground">Access Token: </span>
              <code className="font-mono text-primary break-all">{createdToken}</code>
            </div>
            <Button type="button" size="sm" variant="outline" onClick={copyToken}>
              {copied ? <><Check className="h-3.5 w-3.5 text-emerald-600" /> Copied</> : <><Copy className="h-3.5 w-3.5" /> Copy Token</>}
            </Button>
          </div>
        )}
        <form onSubmit={createUser} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <Input placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          <Input type="email" required placeholder="Email address" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          <Input type="password" required minLength={8} placeholder="Password (8+ chars)" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <CustomSelect
            size="sm"
            ariaLabel="New user role"
            value={form.role}
            onChange={(v) => setForm({ ...form, role: v })}
            options={[
              { value: "user", label: "User" },
              { value: "super_admin", label: "Super Admin" },
            ]}
            className="h-9"
          />
          <Input type="number" min={1} max={200} placeholder="Daily limit" value={form.daily_send_limit} onChange={(e) => setForm({ ...form, daily_send_limit: e.target.value })} />
          <Button type="submit" disabled={creating}>{creating ? <><InlineLoader /> Adding...</> : "Create User"}</Button>
        </form>
      </CardContent>
    </Card>
  );
}
