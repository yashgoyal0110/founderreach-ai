import type { EmailDraftItem } from "@/lib/types";

export type DraftStatusFilter = "ALL" | "AWAITING_APPROVAL" | "GUESSED" | "NO_EMAIL" | "MANUAL_REVIEW" | "SENT" | "REJECTED";
export type DraftUniqueFilter = "ALL" | "UNIQUE_BOTH" | "UNIQUE_COMPANY" | "UNIQUE_PERSON";

export function isMissingEmailDraft(d: EmailDraftItem): boolean {
  if (d.status === "SENT" || d.status === "REJECTED") return false;
  return !d.contact_email || !d.contact_email.trim() || d.contact_email_status === "missing";
}

export function isGuessedEmailDraft(d: EmailDraftItem): boolean {
  if (d.status === "SENT" || d.status === "REJECTED" || isMissingEmailDraft(d)) return false;
  return d.contact_email_status === "unverified" || d.contact_email_status === "unknown";
}

export function getDraftBucket(d: EmailDraftItem): Exclude<DraftStatusFilter, "ALL"> {
  if (d.status === "SENT") return "SENT";
  if (d.status === "REJECTED") return "REJECTED";
  if (isMissingEmailDraft(d)) return "NO_EMAIL";
  if (d.status === "MANUAL_REVIEW") return "MANUAL_REVIEW";
  if (isGuessedEmailDraft(d)) return "GUESSED";
  return "AWAITING_APPROVAL";
}

const BUCKET_PRIORITY: Record<string, number> = {
  AWAITING_APPROVAL: 0,
  GUESSED: 1,
  MANUAL_REVIEW: 2,
  NO_EMAIL: 3,
  SENT: 4,
  REJECTED: 5,
};

export function sortDraftsForQueue(drafts: EmailDraftItem[]): EmailDraftItem[] {
  return [...drafts].sort((a, b) => {
    const ba = getDraftBucket(a);
    const bb = getDraftBucket(b);
    const pa = BUCKET_PRIORITY[ba] ?? 6;
    const pb = BUCKET_PRIORITY[bb] ?? 6;
    if (pa !== pb) return pa - pb;
    if (ba === "AWAITING_APPROVAL" || ba === "GUESSED" || ba === "MANUAL_REVIEW" || ba === "NO_EMAIL") {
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
    if (filter !== "ALL" && getDraftBucket(d) !== filter) return false;
    if (!matchesUniqueFilter(d, uniqueFilter)) return false;
    if (q) {
      const hay = `${d.company_name} ${d.contact_name} ${d.contact_role || ""} ${d.contact_email || ""} ${d.subject}`.toLowerCase();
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
    (d) => getDraftBucket(d) === "AWAITING_APPROVAL" && d.id !== excludeId && matchesUniqueFilter(d, uniqueFilter),
  );
  if (awaiting) return awaiting;
  const anyAwaiting = sorted.find((d) => getDraftBucket(d) === "AWAITING_APPROVAL" && d.id !== excludeId);
  if (anyAwaiting) return anyAwaiting;
  const manual = sorted.find((d) => getDraftBucket(d) === "MANUAL_REVIEW" && d.id !== excludeId);
  if (manual) return manual;
  return sorted.find((d) => d.id !== excludeId) || sorted[0] || null;
}

export function countDraftStatuses(drafts: EmailDraftItem[]): Record<DraftStatusFilter, number> {
  const counts: Record<DraftStatusFilter, number> = {
    ALL: drafts.length,
    AWAITING_APPROVAL: 0,
    GUESSED: 0,
    NO_EMAIL: 0,
    MANUAL_REVIEW: 0,
    SENT: 0,
    REJECTED: 0,
  };
  for (const d of drafts) {
    counts[getDraftBucket(d)] += 1;
  }
  return counts;
}

export function countUniqueDrafts(drafts: EmailDraftItem[], statusFilter: DraftStatusFilter) {
  const scoped = statusFilter === "ALL" ? drafts : drafts.filter((d) => getDraftBucket(d) === statusFilter);
  return {
    ALL: scoped.length,
    UNIQUE_BOTH: scoped.filter((d) => matchesUniqueFilter(d, "UNIQUE_BOTH")).length,
    UNIQUE_COMPANY: scoped.filter((d) => matchesUniqueFilter(d, "UNIQUE_COMPANY")).length,
    UNIQUE_PERSON: scoped.filter((d) => matchesUniqueFilter(d, "UNIQUE_PERSON")).length,
  };
}

