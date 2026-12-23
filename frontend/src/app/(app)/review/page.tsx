"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import type { EmailDraftItem } from "@/lib/types";
import {
  countDraftStatuses,
  countUniqueDrafts,
  filterAndSortDrafts,
  pickNextAwaitingDraft,
  sortDraftsForQueue,
  type DraftStatusFilter,
  type DraftUniqueFilter,
} from "@/lib/draft-queue";
import { AlertBanner, Card, CardContent, CardHeader, EmptyState, StatusBadge } from "@/components/ui/primitives";
import { KestrelLoader } from "@/components/ui/KestrelLoader";
import { Toast, type ToastMessage } from "@/components/ui/Toast";
import { DraftDetailPane } from "@/components/review/DraftDetailPane";
import { DraftQueueFilterBar } from "@/components/review/DraftQueueFilterBar";

export default function EmailReviewPage() {
  const [drafts, setDrafts] = useState<EmailDraftItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<DraftStatusFilter>("ALL");
  const [uniqueFilter, setUniqueFilter] = useState<DraftUniqueFilter>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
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
      const nextAwaiting = pickNextAwaitingDraft(sorted, opts.advanceFromId, uniqueFilter);
      if (nextAwaiting) {
        select(nextAwaiting);
        if (typeof window !== "undefined") {
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      }
      return sorted;
    }

    const visible = filterAndSortDrafts(sorted, statusFilter, { uniqueFilter, search: searchQuery });
    const match = (selectedId && visible.find((d) => d.id === selectedId)) || visible[0] || sorted[0] || null;
    if (match) select(match);
    return sorted;
  };

  useEffect(() => {
    load().catch(() => {}).finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const counts = useMemo(() => countDraftStatuses(drafts), [drafts]);
  const uniqueCounts = useMemo(() => countUniqueDrafts(drafts, statusFilter), [drafts, statusFilter]);
  const visibleDrafts = useMemo(
    () => filterAndSortDrafts(drafts, statusFilter, { uniqueFilter, search: searchQuery }),
    [drafts, statusFilter, uniqueFilter, searchQuery],
  );

  const syncSelectionForFilters = (nextStatus: DraftStatusFilter, nextUnique: DraftUniqueFilter, nextSearch: string) => {
    const nextList = filterAndSortDrafts(drafts, nextStatus, { uniqueFilter: nextUnique, search: nextSearch });
    if (nextList.length > 0 && !nextList.some((d) => d.id === selectedId)) {
      select(nextList[0]);
    }
  };

  const handleFilterChange = (next: DraftStatusFilter) => {
    const nextUnique = next === "SENT" || next === "REJECTED" ? "ALL" : uniqueFilter;
    setStatusFilter(next);
    setUniqueFilter(nextUnique);
    syncSelectionForFilters(next, nextUnique, searchQuery);
  };

  const handleUniqueChange = (next: DraftUniqueFilter) => {
    setUniqueFilter(next);
    syncSelectionForFilters(statusFilter, next, searchQuery);
  };

  const handleSearchChange = (q: string) => {
    setSearchQuery(q);
    syncSelectionForFilters(statusFilter, uniqueFilter, q);
  };

  const handleResetFilters = () => {
    setStatusFilter("ALL");
    setUniqueFilter("ALL");
    setSearchQuery("");
    syncSelectionForFilters("ALL", "ALL", "");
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
          <Card className="overflow-hidden">
            <CardHeader className="border-b border-border/70 pb-3.5">
              <DraftQueueFilterBar
                totalCount={drafts.length}
                visibleCount={visibleDrafts.length}
                statusFilter={statusFilter}
                uniqueFilter={uniqueFilter}
                searchQuery={searchQuery}
                statusCounts={counts}
                uniqueCounts={uniqueCounts}
                onStatusChange={handleFilterChange}
                onUniqueChange={handleUniqueChange}
                onSearchChange={handleSearchChange}
                onReset={handleResetFilters}
              />
            </CardHeader>
            <CardContent className="space-y-2 max-h-[64vh] overflow-y-auto pt-3">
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
