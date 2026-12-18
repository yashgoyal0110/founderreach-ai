"use client";

import { useEffect, useState } from "react";
import { Mail, RefreshCw, Star, Trash2 } from "lucide-react";
import { apiRequest, ApiError } from "@/lib/api";
import type { EmailIntegration, ProviderConfigStatus } from "@/lib/types";
import { AlertBanner, Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, EmptyState, StatusBadge } from "@/components/ui/primitives";
import { SmtpConnectCard } from "@/components/integrations/SmtpConnectCard";

export default function IntegrationsPage() {
  const [accounts, setAccounts] = useState<EmailIntegration[]>([]);
  const [providers, setProviders] = useState<ProviderConfigStatus[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = async () => {
    const [accs, provs] = await Promise.all([
      apiRequest<EmailIntegration[]>("/integrations"),
      apiRequest<ProviderConfigStatus[]>("/integrations/providers/status"),
    ]);
    setAccounts(accs);
    setProviders(provs);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const startOAuth = async (provider: "gmail" | "outlook") => {
    setError("");
    try {
      const res = await apiRequest<{ authorization_url: string }>(`/integrations/${provider}/authorize`);
      window.location.href = res.authorization_url;
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : `Unable to start ${provider} OAuth`);
    }
  };

  const gmail = providers.find((p) => p.provider === "gmail");
  const outlook = providers.find((p) => p.provider === "outlook");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Email Integrations</h1>
        <p className="text-sm text-muted-foreground">Connect your own Gmail, Outlook, or SMTP mailbox. Tokens are encrypted at rest and never exposed.</p>
      </div>

      {error && <AlertBanner tone="red" title="Error" message={error} />}
      {notice && <AlertBanner tone="green" title="Success" message={notice} />}

      <div className="grid gap-4 md:grid-cols-2">
        {[
          { key: "gmail" as const, title: "Gmail (OAuth 2.0)", desc: "Send approved outreach and sync replies via Gmail API.", info: gmail },
          { key: "outlook" as const, title: "Microsoft Outlook (Graph)", desc: "Send outreach and sync replies via Microsoft Graph.", info: outlook },
        ].map((p) => (
          <Card key={p.key}>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle>{p.title}</CardTitle>
                <Badge tone={p.info?.configured ? "green" : "amber"}>{p.info?.configured ? "Configured" : "Config Required"}</Badge>
              </div>
              <CardDescription>{p.desc}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {p.info && !p.info.configured && (
                <p className="text-xs text-amber-600 dark:text-amber-400">
                  Missing env vars: {p.info.missing_env_vars.join(", ")}. {p.info.setup_instructions}
                </p>
              )}
              <Button onClick={() => startOAuth(p.key)} disabled={!p.info?.configured}>
                <Mail className="h-4 w-4" /> Connect {p.key === "gmail" ? "Gmail" : "Outlook"}
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Connected Accounts</CardTitle>
          <CardDescription>Authorized sending identities for your workspace.</CardDescription>
        </CardHeader>
        <CardContent>
          {accounts.length === 0 ? (
            <EmptyState title="No connected accounts" description="Connect Gmail, Outlook, or SMTP before sending approved drafts." />
          ) : (
            <div className="divide-y divide-border">
              {accounts.map((a) => (
                <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                  <div>
                    <div className="flex items-center gap-2 font-medium">
                      <span className="uppercase text-xs text-muted-foreground">{a.provider}</span>
                      <span>{a.email_address}</span>
                      {a.is_default && <Badge tone="blue">Default</Badge>}
                      <StatusBadge status={a.status} />
                    </div>
                    {a.last_error && <p className="mt-0.5 text-xs text-red-500">{a.last_error}</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    {!a.is_default && (
                      <Button variant="outline" size="sm" onClick={() => apiRequest(`/integrations/${a.id}/set-default`, { method: "POST" }).then(load)}>
                        <Star className="h-3.5 w-3.5" /> Default
                      </Button>
                    )}
                    <Button variant="outline" size="sm" onClick={() => apiRequest<{ new_replies: number }>(`/integrations/${a.id}/sync-replies`, { method: "POST" }).then((r) => setNotice(`Synced ${r.new_replies} new replies.`)).catch((e) => setError(e.detail || "Sync failed"))}>
                      <RefreshCw className="h-3.5 w-3.5" /> Sync Replies
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => apiRequest(`/integrations/${a.id}`, { method: "DELETE" }).then(load)}>
                      <Trash2 className="h-3.5 w-3.5 text-red-500" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <SmtpConnectCard onConnected={(m) => { setNotice(m); setError(""); load(); }} onError={(m) => setError(m)} />
    </div>
  );
}
