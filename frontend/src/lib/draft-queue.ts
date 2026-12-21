import type { EmailDraftItem } from "@/lib/types";

export type DraftStatusFilter = "ALL" | "AWAITING_APPROVAL" | "MANUAL_REVIEW" | "SENT" | "REJECTED";

const STATUS_PRIORITY: Record<string, number> = {
  AWAITING_APPROVAL: 0,
  MANUAL_REVIEW: 1,
  APPROVED: 2,
  SENT: 3,
  REJECTED: 4,
};

export function sortDraftsForQueue(drafts: EmailDraftItem[]): EmailDraftItem[] {
  return [...drafts].sort((a, b) => {
    const pa = STATUS_PRIORITY[a.status] ?? 5;
    const pb = STATUS_PRIORITY[b.status] ?? 5;
    if (pa !== pb) return pa - pb;
    const ta = Date.parse(a.created_at || "") || 0;
    const tb = Date.parse(b.created_at || "") || 0;
    return tb - ta;
  });
}

export function filterAndSortDrafts(drafts: EmailDraftItem[], filter: DraftStatusFilter): EmailDraftItem[] {
  const sorted = sortDraftsForQueue(drafts);
  if (filter === "ALL") return sorted;
  return sorted.filter((d) => d.status === filter);
}

export function pickNextAwaitingDraft(drafts: EmailDraftItem[], excludeId?: string | null): EmailDraftItem | null {
  const sorted = sortDraftsForQueue(drafts);
  const awaiting = sorted.find((d) => d.status === "AWAITING_APPROVAL" && d.id !== excludeId);
  if (awaiting) return awaiting;
  const manual = sorted.find((d) => d.status === "MANUAL_REVIEW" && d.id !== excludeId);
  if (manual) return manual;
  return sorted.find((d) => d.id !== excludeId) || sorted[0] || null;
}

export function countDraftStatuses(drafts: EmailDraftItem[]) {
  const counts = {
    ALL: drafts.length,
    AWAITING_APPROVAL: 0,
    MANUAL_REVIEW: 0,
    SENT: 0,
    REJECTED: 0,
  };
  for (const d of drafts) {
    if (d.status === "AWAITING_APPROVAL") counts.AWAITING_APPROVAL += 1;
    else if (d.status === "MANUAL_REVIEW") counts.MANUAL_REVIEW += 1;
    else if (d.status === "SENT") counts.SENT += 1;
    else if (d.status === "REJECTED") counts.REJECTED += 1;
  }
  return counts;
}
