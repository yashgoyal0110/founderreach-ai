"use client";

import { useState } from "react";
import { UserPlus } from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import { AlertBanner, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";
import { InlineLoader } from "@/components/ui/KestrelLoader";

export function AdminAddUserCard({ onCreated }: { onCreated: () => void }) {
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({ full_name: "", email: "", password: "", role: "user", daily_send_limit: "20" });
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(""); setMsg(""); setCreating(true);
    try {
      await apiRequest("/admin/users", {
        method: "POST",
        body: JSON.stringify({
          full_name: form.full_name.trim() || undefined,
          email: form.email.trim(),
          password: form.password,
          role: form.role,
          daily_send_limit: Number(form.daily_send_limit) || 20,
        }),
      });
      setMsg(`Created account for ${form.email.trim()}. They can now sign in at /login.`);
      setForm({ full_name: "", email: "", password: "", role: "user", daily_send_limit: "20" });
      onCreated();
    } catch (error) {
      setErr(error instanceof ApiError ? error.detail : "Failed to create user");
    } finally {
      setCreating(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><UserPlus className="h-4 w-4 text-primary" /> Add New User</CardTitle>
        <CardDescription>Create a new account with email and password. The user gets an isolated Kestrel workspace immediately.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {err && <AlertBanner tone="red" title="Error" message={err} />}
        {msg && <AlertBanner tone="green" title="User Created" message={msg} />}
        <form onSubmit={createUser} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <Input placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          <Input type="email" required placeholder="Email address" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          <Input type="password" required minLength={8} placeholder="Password (8+ chars)" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} className="flex h-9 rounded-lg border border-border bg-background px-2.5 text-xs">
            <option value="user">User</option>
            <option value="super_admin">Super Admin</option>
          </select>
          <Input type="number" min={1} max={200} placeholder="Daily limit" value={form.daily_send_limit} onChange={(e) => setForm({ ...form, daily_send_limit: e.target.value })} />
          <Button type="submit" disabled={creating}>{creating ? <><InlineLoader /> Adding...</> : "Create User"}</Button>
        </form>
      </CardContent>
    </Card>
  );
}
