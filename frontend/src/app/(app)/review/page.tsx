"use client";

import { useEffect, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import type { EmailDraftItem } from "@/lib/types";
import { AlertBanner, Card, CardContent, CardHeader, CardTitle, EmptyState, StatusBadge } from "@/components/ui/primitives";
import { KestrelLoader } from "@/components/ui/KestrelLoader";
import { DraftDetailPane } from "@/components/review/DraftDetailPane";

export default function EmailReviewPage() {
  const [drafts, setDrafts] = useState<EmailDraftItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const select = (d: EmailDraftItem) => {
    setSelectedId(d.id);
    setSubject(d.subject);
    setBody(d.body);
  };

  const load = async () => {
    const list = await apiRequest<EmailDraftItem[]>("/drafts");
    setDrafts(list);
    const match = (selectedId && list.find((d) => d.id === selectedId)) || list[0] || null;
    if (match) select(match);
  };

  useEffect(() => {
    load().catch(() => {}).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const runAction = async (fn: () => Promise<unknown>, successMsg: string) => {
    setBusy(true); setError(""); setNotice("");
    try {
      await fn();
      setNotice(successMsg);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Action failed");
    } finally {
      setBusy(false);
    }
  };

  const selected = drafts.find((d) => d.id === selectedId) || null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Email Review & Approval</h1>
        <p className="text-sm text-muted-foreground">Inspect evidence links and audit scores, edit drafts, explicitly approve, and send through your connected inbox.</p>
      </div>
      {error && <AlertBanner tone="red" title="Action Blocked" message={error} />}
      {notice && <AlertBanner tone="green" title="Done" message={notice} />}

      {loading ? (
        <KestrelLoader label="Loading outreach drafts..." />
      ) : drafts.length === 0 ? (
        <EmptyState title="No drafts awaiting review" description="Launch a campaign to generate audited, personalized outreach drafts." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card>
            <CardHeader><CardTitle>Draft Queue ({drafts.length})</CardTitle></CardHeader>
            <CardContent className="space-y-2">
              {drafts.map((d) => (
                <div
                  key={d.id}
                  onClick={() => select(d)}
                  className={`cursor-pointer rounded-md border p-3 text-xs ${d.id === selectedId ? "border-primary bg-primary/5" : "border-border hover:bg-muted/50"}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-sm truncate">{d.company_name}</span>
                    <StatusBadge status={d.status} />
                  </div>
                  <p className="mt-0.5 text-muted-foreground truncate">{d.contact_name} · {d.subject}</p>
                </div>
              ))}
            </CardContent>
          </Card>

          {selected && (
            <DraftDetailPane
              key={selected.id}
              draft={selected} subject={subject} setSubject={setSubject} body={body} setBody={setBody} busy={busy}
              onSave={() => runAction(() => apiRequest(`/drafts/${selected.id}`, { method: "PATCH", body: JSON.stringify({ subject, body }) }), "Draft saved.")}
              onReformat={() => runAction(() => apiRequest(`/drafts/${selected.id}/reformat`, { method: "POST" }), "Draft formatted with salutation, body paragraphs, and closing.")}
              onRegenerate={() => runAction(() => apiRequest(`/drafts/${selected.id}/regenerate`, { method: "POST" }), "Draft regenerated and audited.")}
              onReject={() => runAction(() => apiRequest(`/drafts/${selected.id}/reject`, { method: "POST", body: JSON.stringify({}) }), "Draft rejected.")}
              onApproveAndSend={() => runAction(async () => {
                // Save any inline edits before authorizing & sending
                if (subject !== selected.subject || body !== selected.body) {
                  await apiRequest(`/drafts/${selected.id}`, { method: "PATCH", body: JSON.stringify({ subject, body }) });
                }
                if (selected.status !== "APPROVED") {
                  await apiRequest(`/drafts/${selected.id}/approve`, { method: "POST", body: JSON.stringify({ notes: "Approved & sent from Email Review" }) });
                }
                await apiRequest(`/drafts/${selected.id}/send`, { method: "POST" });
              }, "Email approved and sent through your connected inbox.")}
              onUpdateContactEmail={(email) => runAction(() => apiRequest(`/leads/contacts/${selected.contact_id}`, { method: "PATCH", body: JSON.stringify({ email, email_verification_status: "verified" }) }), "Recipient email updated.")}
              onEnrichContactEmail={() => runAction(async () => {
                const res = await apiRequest<{ email: string | null; email_verification_status: string; detail: string }>(`/leads/contacts/${selected.contact_id}/enrich-email`, { method: "POST" });
                if (!res.email) throw new ApiError(404, "No public email or MX-valid address found for this contact.");
              }, "Contact email lookup completed.")}
            />
          )}
        </div>
      )}
    </div>
  );
}
