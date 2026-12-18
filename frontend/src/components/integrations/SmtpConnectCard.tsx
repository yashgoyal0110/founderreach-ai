"use client";

import { useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

export function SmtpConnectCard({
  onConnected,
  onError,
}: {
  onConnected: (msg: string) => void;
  onError: (msg: string) => void;
}) {
  const [form, setForm] = useState({
    email_address: "", smtp_host: "", smtp_port: "587",
    smtp_username: "", smtp_password: "", imap_host: "", imap_port: "993",
  });
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await apiRequest("/integrations/smtp", {
        method: "POST",
        body: JSON.stringify({
          email_address: form.email_address,
          smtp_host: form.smtp_host,
          smtp_port: Number(form.smtp_port) || 587,
          smtp_username: form.smtp_username,
          smtp_password: form.smtp_password,
          smtp_use_tls: true,
          imap_host: form.imap_host || undefined,
          imap_port: form.imap_host ? Number(form.imap_port) || 993 : undefined,
          is_default: true,
        }),
      });
      setForm({ email_address: "", smtp_host: "", smtp_port: "587", smtp_username: "", smtp_password: "", imap_host: "", imap_port: "993" });
      onConnected("SMTP account connected and credentials encrypted at rest.");
    } catch (err) {
      onError(err instanceof ApiError ? err.detail : "SMTP connection failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Custom SMTP / IMAP Account (Optional)</CardTitle>
        <CardDescription>Connect any custom mail provider with TLS. Credentials are encrypted with Fernet at rest.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Input placeholder="From Email" type="email" required value={form.email_address} onChange={(e) => setForm({ ...form, email_address: e.target.value })} />
          <Input placeholder="SMTP Host" required value={form.smtp_host} onChange={(e) => setForm({ ...form, smtp_host: e.target.value })} />
          <Input placeholder="SMTP Port (587)" value={form.smtp_port} onChange={(e) => setForm({ ...form, smtp_port: e.target.value })} />
          <Input placeholder="SMTP Username" required value={form.smtp_username} onChange={(e) => setForm({ ...form, smtp_username: e.target.value })} />
          <Input placeholder="SMTP App Password" type="password" required value={form.smtp_password} onChange={(e) => setForm({ ...form, smtp_password: e.target.value })} />
          <Input placeholder="IMAP Host (optional)" value={form.imap_host} onChange={(e) => setForm({ ...form, imap_host: e.target.value })} />
          <Input placeholder="IMAP Port (993)" value={form.imap_port} onChange={(e) => setForm({ ...form, imap_port: e.target.value })} />
          <Button type="submit" disabled={busy}>{busy ? "Connecting..." : "Connect SMTP"}</Button>
        </form>
      </CardContent>
    </Card>
  );
}
