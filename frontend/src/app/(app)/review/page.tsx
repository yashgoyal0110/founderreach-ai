"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import type { EmailDraftItem } from "@/lib/types";
import {
  countDraftStatuses,
  countUniqueDrafts,
  filterAndSortDrafts,
  getDraftBucket,
  sortDraftsForQueue,
  type DraftStatusFilter,
  type DraftUniqueFilter,
} from "@/lib/draft-queue";
import { Button, Card, CardContent, CardHeader, EmptyState } from "@/components/ui/primitives";
import { KestrelLoader } from "@/components/ui/KestrelLoader";
import { Toast, type ToastMessage } from "@/components/ui/Toast";
import { DraftDetailPane } from "@/components/review/DraftDetailPane";
import { DraftQueueFilterBar } from "@/components/review/DraftQueueFilterBar";

export default function EmailReviewPage() {
  const [drafts, setDrafts] = useState<EmailDraftItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState<DraftStatusFilter>("AWAITING_APPROVAL");
  const [uniqueFilter, setUniqueFilter] = useState<DraftUniqueFilter>("UNIQUE_BOTH");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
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

    const visible = filterAndSortDrafts(sorted, statusFilter, { uniqueFilter, search: searchQuery });
    if (opts?.advanceFromId) {
      const nextInView = visible.find((d) => d.id !== opts.advanceFromId) || null;
      if (nextInView) {
        select(nextInView);
        if (typeof window !== "undefined") {
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      } else {
        setSelectedId(null);
      }
      return sorted;
    }

    const match = (selectedId && visible.find((d) => d.id === selectedId)) || visible[0] || null;
    if (match) select(match);
    else setSelectedId(null);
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
    if (nextList.length === 0) {
      setSelectedId(null);
    } else if (!nextList.some((d) => d.id === selectedId)) {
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
    setBusy(true);
    try {
      await fn();
      const updated = await load({ advanceFromId: opts?.advanceFromId });
      const remainingInView = filterAndSortDrafts(updated, statusFilter, { uniqueFilter, search: searchQuery }).length;
      const fullMsg = opts?.advanceFromId
        ? remainingInView > 0
          ? `${successMsg} Showing next draft (${remainingInView} left in view).`
          : `${successMsg} All drafts in this filter have been reviewed.`
        : successMsg;
      showToast("success", opts?.toastTitle || "Success", fullMsg);
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : "Action failed";
      showToast("error", "Action Blocked", msg);
    } finally {
      setBusy(false);
    }
  };

  const selected = visibleDrafts.find((d) => d.id === selectedId) || null;

  const bucketDot = (d: EmailDraftItem) => {
    const b = getDraftBucket(d);
    if (b === "AWAITING_APPROVAL") return "bg-emerald-500";
    if (b === "GUESSED") return "bg-amber-500";
    if (b === "NO_EMAIL") return "bg-slate-400";
    if (b === "SENT") return "bg-primary";
    if (b === "REJECTED") return "bg-rose-400";
    if (b === "MANUAL_REVIEW") return "bg-orange-500";
    return "bg-primary";
  };

  const bucketLabel = (d: EmailDraftItem) => {
    const b = getDraftBucket(d);
    if (b === "AWAITING_APPROVAL") return "Verified";
    if (b === "GUESSED") return "Guessed";
    if (b === "NO_EMAIL") return "No Email";
    if (b === "MANUAL_REVIEW") return "Review";
    if (b === "SENT") return "Sent";
    if (b === "REJECTED") return "Rejected";
    return d.status.toLowerCase();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Email Review</h1>
          <p className="text-xs text-muted-foreground">Awaiting shows verified emails; pattern-guessed addresses are separated into Guessed.</p>
        </div>
        {!loading && drafts.length > 0 && (
          <div className="flex items-center gap-3 text-xs text-muted-foreground tabular-nums">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              <strong className="font-semibold text-foreground">{counts.AWAITING_APPROVAL}</strong> Verified Awaiting
            </span>
            {counts.GUESSED > 0 && (
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-amber-500" />
                <strong className="font-semibold text-foreground">{counts.GUESSED}</strong> Guessed
              </span>
            )}
            {counts.NO_EMAIL > 0 && (
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-slate-400" />
                <strong className="font-semibold text-foreground">{counts.NO_EMAIL}</strong> No Email
              </span>
            )}
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-primary" />
              <strong className="font-semibold text-foreground">{counts.SENT}</strong> Sent
            </span>
          </div>
        )}
      </div>

      {loading ? (
        <KestrelLoader label="Loading outreach drafts..." />
      ) : drafts.length === 0 ? (
        <EmptyState title="No drafts awaiting review" description="Launch a campaign to generate audited, personalized outreach drafts." />
      ) : (
        <div className="grid items-start gap-5 lg:grid-cols-[360px_minmax(0,1fr)]">
          <Card className="overflow-hidden lg:sticky lg:top-4">
            <CardHeader className="border-b border-border/70 p-3.5">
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
            <CardContent className="p-0 max-h-[70vh] overflow-y-auto divide-y divide-border/60">
              {visibleDrafts.length === 0 ? (
                <p className="py-10 text-center text-xs text-muted-foreground">No drafts match this filter.</p>
              ) : (
                visibleDrafts.map((d) => {
                  const isSelected = d.id === selectedId;
                  return (
                    <button
                      type="button"
                      key={d.id}
                      onClick={() => select(d)}
                      className={`w-full text-left px-3.5 py-3 transition-colors border-l-2 ${
                        isSelected
                          ? "border-l-primary bg-primary/[0.06]"
                          : "border-l-transparent hover:bg-muted/45"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-[13px] text-foreground truncate">{d.company_name}</span>
                        <span className="inline-flex shrink-0 items-center gap-1 text-[10px] font-medium text-muted-foreground">
                          <span className={`h-1.5 w-1.5 rounded-full ${bucketDot(d)}`} />
                          {bucketLabel(d)}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-muted-foreground truncate">
                        <span className="text-foreground/80">{d.contact_name}</span>
                        {d.contact_role ? <span className="text-muted-foreground/80"> ({d.contact_role})</span> : null} · {d.subject}
                      </p>
                      {(typeof d.fit_score === "number" || d.has_active_hiring || d.is_role_inbox) && (
                        <div className="mt-1 flex flex-wrap items-center gap-1 text-[10px]">
                          {typeof d.fit_score === "number" && (
                            <span className="rounded bg-primary/10 px-1.5 py-0.5 font-medium text-primary tabular-nums">
                              {Math.round(d.fit_score)}% fit
                            </span>
                          )}
                          {d.has_active_hiring && (
                            <span className="rounded bg-emerald-700/10 px-1.5 py-0.5 font-medium text-emerald-800 dark:text-emerald-300">
                              Hiring
                            </span>
                          )}
                          {d.is_role_inbox && (
                            <span className="rounded bg-amber-500/12 px-1.5 py-0.5 font-medium text-amber-800 dark:text-amber-300">
                              Role inbox
                            </span>
                          )}
                        </div>
                      )}
                      {(d.previously_sent_to_company || d.previously_sent_to_person) && (
                        <div className="mt-1.5 flex flex-wrap gap-1">
                          {d.previously_sent_to_company && (
                            <span className="inline-flex items-center rounded-full bg-amber-500/12 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:text-amber-300">
                              Previously Sent · Company
                            </span>
                          )}
                          {d.previously_sent_to_person && (
                            <span className="inline-flex items-center rounded-full bg-orange-500/12 px-1.5 py-0.5 text-[10px] font-medium text-orange-800 dark:text-orange-300">
                              Previously Sent · Person
                            </span>
                          )}
                        </div>
                      )}
                    </button>
                  );
                })
              )}
            </CardContent>
          </Card>

          {selected ? (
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
              onSendFollowup={() => runAction(
                () => apiRequest(`/drafts/${selected.id}/followup`, { method: "POST" }),
                `Follow-up sent in thread to ${selected.contact_name} (${selected.company_name}).`,
                { toastTitle: "Follow-Up Sent" },
              )}
              onUpdateContactEmail={(email) => runAction(() => apiRequest(`/leads/contacts/${selected.contact_id}`, { method: "PATCH", body: JSON.stringify({ email, email_verification_status: "verified" }) }), "Recipient email updated.")}
              onEnrichContactEmail={() => runAction(async () => {
                const res = await apiRequest<{ email: string | null; email_verification_status: string; detail: string }>(`/leads/contacts/${selected.contact_id}/enrich-email`, { method: "POST" });
                if (!res.email) throw new ApiError(404, "No public email or MX-valid address found for this contact.");
              }, "Contact email lookup completed.")}
              onSwitchContact={(contactId) => runAction(
                () => apiRequest(`/drafts/${selected.id}/contact`, { method: "PATCH", body: JSON.stringify({ contact_id: contactId, regenerate: false }) }),
                "Switched recipient and updated greeting.",
                { toastTitle: "Recipient Switched" },
              )}
              onSendMultiple={(contactIds, aiPersonalize) => runAction(
                async () => {
                  const res = await apiRequest<{ sent_count: number; recipients: Array<{ contact_name: string }> }>(
                    `/drafts/${selected.id}/send-multiple`,
                    {
                      method: "POST",
                      body: JSON.stringify({
                        contact_ids: contactIds,
                        subject,
                        body,
                        ai_personalize_per_person: aiPersonalize,
                      }),
                    },
                  );
                  return res;
                },
                `Sent personalized emails to ${contactIds.length} people at ${selected.company_name}.`,
                { advanceFromId: selected.id, toastTitle: "Multi-Person Outreach Sent" },
              )}
            />
          ) : (
            <EmptyState
              title="No drafts match this filter"
              description="All awaiting unique drafts in this view have been reviewed. Switch filters or reset to inspect previously contacted or sent drafts."
              action={<Button variant="outline" size="sm" onClick={handleResetFilters}>Show All Drafts</Button>}
            />
          )}
        </div>
      )}
      <Toast toast={toast} onClose={dismissToast} />
    </div>
  );
}
