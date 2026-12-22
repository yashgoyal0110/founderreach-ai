"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import type { EmailDraftItem } from "@/lib/types";
import { countDraftStatuses, filterAndSortDrafts, pickNextAwaitingDraft, sortDraftsForQueue, type DraftStatusFilter } from "@/lib/draft-queue";
import { AlertBanner, Card, CardContent, CardHeader, CardTitle, EmptyState, StatusBadge } from "@/components/ui/primitives";
import { KestrelLoader } from "@/components/ui/KestrelLoader";
import { Toast, type ToastMessage } from "@/components/ui/Toast";
import { DraftDetailPane } from "@/components/review/DraftDetailPane";

const FILTER_OPTIONS: { id: DraftStatusFilter; label: string }[] = [
  { id: "ALL", label: "All" },
  { id: "AWAITING_APPROVAL", label: "Awaiting" },
  { id: "MANUAL_REVIEW", label: "Manual Review" },
  { id: "SENT", label: "Sent" },
  { id: "REJECTED", label: "Rejected" },
];

export default function EmailReviewPage() {
  const [drafts, setDrafts] = useState<EmailDraftItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<DraftStatusFilter>("ALL");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [toast, setToast] = useState<ToastMessage | null>(null);

  const dismissToast = useCallback(() => setToast(null), []);

  const showToast = (tone: "success" | "error", title: string, message: string) => {
    setToast({ id: Date.now(), tone, title, message });
  };

  const select = (d: EmailDraftItem) => {
    setSelectedId(d.id);
    setSubject(d.subject);
    setBody(d.body);
  };

  const load = async (opts?: { advanceFromId?: string }) => {
    const raw = await apiRequest<EmailDraftItem[]>("/drafts");
    const sorted = sortDraftsForQueue(raw);
    setDrafts(sorted);

    if (opts?.advanceFromId) {
      const nextAwaiting = pickNextAwaitingDraft(sorted, opts.advanceFromId);
      if (nextAwaiting) {
        select(nextAwaiting);
        if (typeof window !== "undefined") {
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      }
      return sorted;
    }

    const visible = filterAndSortDrafts(sorted, statusFilter);
    const match = (selectedId && visible.find((d) => d.id === selectedId)) || visible[0] || sorted[0] || null;
    if (match) select(match);
    return sorted;
  };

  useEffect(() => {
    load().catch(() => {}).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const counts = useMemo(() => countDraftStatuses(drafts), [drafts]);
  const visibleDrafts = useMemo(() => filterAndSortDrafts(drafts, statusFilter), [drafts, statusFilter]);

  const handleFilterChange = (next: DraftStatusFilter) => {
    setStatusFilter(next);
    const nextList = filterAndSortDrafts(drafts, next);
    if (nextList.length > 0 && !nextList.some((d) => d.id === selectedId)) {
      select(nextList[0]);
    }
  };

  const runAction = async (
    fn: () => Promise<unknown>,
    successMsg: string,
    opts?: { advanceFromId?: string; toastTitle?: string },
  ) => {
    setBusy(true); setError(""); setNotice("");
    try {
      await fn();
      const updated = await load({ advanceFromId: opts?.advanceFromId });
      const remainingAwaiting = updated.filter((d) => d.status === "AWAITING_APPROVAL").length;
      const fullMsg = opts?.advanceFromId
        ? remainingAwaiting > 0
          ? `${successMsg} Showing next awaiting draft (${remainingAwaiting} left).`
          : `${successMsg} All awaiting drafts have been reviewed.`
        : successMsg;
      setNotice(fullMsg);
      showToast("success", opts?.toastTitle || "Success", fullMsg);
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : "Action failed";
      setError(msg);
      showToast("error", "Action Blocked", msg);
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
            <CardHeader className="space-y-3">
              <CardTitle>Draft Queue ({visibleDrafts.length}{statusFilter !== "ALL" ? ` / ${drafts.length}` : ""})</CardTitle>
              <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter drafts by status">
                {FILTER_OPTIONS.filter((opt) => opt.id !== "MANUAL_REVIEW" || counts.MANUAL_REVIEW > 0).map((opt) => {
                  const active = statusFilter === opt.id;
                  const count = counts[opt.id];
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => handleFilterChange(opt.id)}
                      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                        active
                          ? "border-primary bg-primary/15 text-primary"
                          : "border-border bg-background text-muted-foreground hover:text-foreground"
                      }`}
                    >
                      <span>{opt.label}</span>
                      <span className="opacity-75">({count})</span>
                    </button>
                  );
                })}
              </div>
            </CardHeader>
            <CardContent className="space-y-2 max-h-[72vh] overflow-y-auto">
              {visibleDrafts.length === 0 ? (
                <p className="py-6 text-center text-xs text-muted-foreground">No drafts match this filter.</p>
              ) : (
                visibleDrafts.map((d) => (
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
                    {(d.previously_sent_to_company || d.previously_sent_to_person) && (
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {d.previously_sent_to_company && (
                          <span className="inline-flex items-center rounded-full border border-amber-500/35 bg-amber-500/12 px-2 py-0.5 text-[10px] font-medium text-amber-800 dark:text-amber-300">
                            Previously Sent · Company
                          </span>
                        )}
                        {d.previously_sent_to_person && (
                          <span className="inline-flex items-center rounded-full border border-orange-500/35 bg-orange-500/12 px-2 py-0.5 text-[10px] font-medium text-orange-800 dark:text-orange-300">
                            Previously Sent · Person
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          {selected && (
            <DraftDetailPane
              key={selected.id}
              draft={selected} subject={subject} setSubject={setSubject} body={body} setBody={setBody} busy={busy}
              onSave={() => runAction(() => apiRequest(`/drafts/${selected.id}`, { method: "PATCH", body: JSON.stringify({ subject, body }) }), "Draft saved.")}
              onReformat={() => runAction(() => apiRequest(`/drafts/${selected.id}/reformat`, { method: "POST" }), "Draft formatted with salutation, body paragraphs, and closing.")}
              onRegenerate={() => runAction(() => apiRequest(`/drafts/${selected.id}/regenerate`, { method: "POST" }), "Draft regenerated and audited.")}
              onReject={() => runAction(
                () => apiRequest(`/drafts/${selected.id}/reject`, { method: "POST", body: JSON.stringify({}) }),
                `Draft for ${selected.company_name} rejected.`,
                { advanceFromId: selected.id, toastTitle: "Draft Rejected" },
              )}
              onApproveAndSend={() => runAction(
                async () => {
                  // Save any inline edits before authorizing & sending
                  if (subject !== selected.subject || body !== selected.body) {
                    await apiRequest(`/drafts/${selected.id}`, { method: "PATCH", body: JSON.stringify({ subject, body }) });
                  }
                  if (selected.status !== "APPROVED") {
                    await apiRequest(`/drafts/${selected.id}/approve`, { method: "POST", body: JSON.stringify({ notes: "Approved & sent from Email Review" }) });
                  }
                  await apiRequest(`/drafts/${selected.id}/send`, { method: "POST" });
                },
                `Email sent to ${selected.contact_name} (${selected.company_name}).`,
                { advanceFromId: selected.id, toastTitle: "Approved & Sent" },
              )}
              onUpdateContactEmail={(email) => runAction(() => apiRequest(`/leads/contacts/${selected.contact_id}`, { method: "PATCH", body: JSON.stringify({ email, email_verification_status: "verified" }) }), "Recipient email updated.")}
              onEnrichContactEmail={() => runAction(async () => {
                const res = await apiRequest<{ email: string | null; email_verification_status: string; detail: string }>(`/leads/contacts/${selected.contact_id}/enrich-email`, { method: "POST" });
                if (!res.email) throw new ApiError(404, "No public email or MX-valid address found for this contact.");
              }, "Contact email lookup completed.")}
            />
          )}
        </div>
      )}
      <Toast toast={toast} onClose={dismissToast} />
    </div>
  );
}
