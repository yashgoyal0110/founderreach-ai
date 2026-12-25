import type { EmailDraftItem } from "@/lib/types";

export type DraftStatusFilter = "ALL" | "AWAITING_APPROVAL" | "MANUAL_REVIEW" | "SENT" | "REJECTED";
export type DraftUniqueFilter = "ALL" | "UNIQUE_BOTH" | "UNIQUE_COMPANY" | "UNIQUE_PERSON";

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
    if (a.status === "AWAITING_APPROVAL" || a.status === "MANUAL_REVIEW") {
      const ca = typeof a.conversion_score === "number" ? a.conversion_score : -1;
      const cb = typeof b.conversion_score === "number" ? b.conversion_score : -1;
      if (ca !== cb) return cb - ca;
    }
    const ta = Date.parse(a.created_at || "") || 0;
    const tb = Date.parse(b.created_at || "") || 0;
    return tb - ta;
  });
}

export function matchesUniqueFilter(d: EmailDraftItem, uniqueFilter: DraftUniqueFilter): boolean {
  if (uniqueFilter === "UNIQUE_BOTH") {
    return !d.previously_sent_to_company && !d.previously_sent_to_person;
  }
  if (uniqueFilter === "UNIQUE_COMPANY") {
    return !d.previously_sent_to_company;
  }
  if (uniqueFilter === "UNIQUE_PERSON") {
    return !d.previously_sent_to_person;
  }
  return true;
}

export function filterAndSortDrafts(
  drafts: EmailDraftItem[],
  filter: DraftStatusFilter,
  opts?: { uniqueFilter?: DraftUniqueFilter; search?: string },
): EmailDraftItem[] {
  const sorted = sortDraftsForQueue(drafts);
  const uniqueFilter = opts?.uniqueFilter || "ALL";
  const q = (opts?.search || "").trim().toLowerCase();

  return sorted.filter((d) => {
    if (filter !== "ALL" && d.status !== filter) return false;
    if (!matchesUniqueFilter(d, uniqueFilter)) return false;
    if (q) {
      const hay = `${d.company_name} ${d.contact_name} ${d.contact_email || ""} ${d.subject}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export function pickNextAwaitingDraft(
  drafts: EmailDraftItem[],
  excludeId?: string | null,
  uniqueFilter: DraftUniqueFilter = "ALL",
): EmailDraftItem | null {
  const sorted = sortDraftsForQueue(drafts);
  const awaiting = sorted.find(
    (d) => d.status === "AWAITING_APPROVAL" && d.id !== excludeId && matchesUniqueFilter(d, uniqueFilter),
  );
  if (awaiting) return awaiting;
  const anyAwaiting = sorted.find((d) => d.status === "AWAITING_APPROVAL" && d.id !== excludeId);
  if (anyAwaiting) return anyAwaiting;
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

export function countUniqueDrafts(drafts: EmailDraftItem[], statusFilter: DraftStatusFilter) {
  const scoped = statusFilter === "ALL" ? drafts : drafts.filter((d) => d.status === statusFilter);
  return {
    ALL: scoped.length,
    UNIQUE_BOTH: scoped.filter((d) => matchesUniqueFilter(d, "UNIQUE_BOTH")).length,
    UNIQUE_COMPANY: scoped.filter((d) => matchesUniqueFilter(d, "UNIQUE_COMPANY")).length,
    UNIQUE_PERSON: scoped.filter((d) => matchesUniqueFilter(d, "UNIQUE_PERSON")).length,
  };
}
