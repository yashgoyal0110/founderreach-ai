"use client";

import { Search, X } from "lucide-react";
import { Input } from "@/components/ui/primitives";
import type { DraftStatusFilter, DraftUniqueFilter } from "@/lib/draft-queue";

const PRIMARY_TABS: { id: DraftStatusFilter; label: string }[] = [
  { id: "AWAITING_APPROVAL", label: "Awaiting" },
  { id: "NO_EMAIL", label: "No Email" },
  { id: "SENT", label: "Sent" },
];

const SECONDARY_TABS: { id: DraftStatusFilter; label: string }[] = [
  { id: "ALL", label: "All Drafts" },
  { id: "MANUAL_REVIEW", label: "Needs Review" },
  { id: "REJECTED", label: "Rejected" },
];

interface Props {
  totalCount: number;
  visibleCount: number;
  statusFilter: DraftStatusFilter;
  uniqueFilter: DraftUniqueFilter;
  searchQuery: string;
  statusCounts: Record<DraftStatusFilter, number>;
  uniqueCounts: Record<DraftUniqueFilter, number>;
  onStatusChange: (s: DraftStatusFilter) => void;
  onUniqueChange: (u: DraftUniqueFilter) => void;
  onSearchChange: (q: string) => void;
  onReset: () => void;
}

export function DraftQueueFilterBar({
  statusFilter, uniqueFilter, searchQuery,
  statusCounts, uniqueCounts, onStatusChange, onUniqueChange, onSearchChange,
}: Props) {
  const showUnique = statusFilter !== "SENT" && statusFilter !== "REJECTED";
  const isSecondaryActive = SECONDARY_TABS.some((t) => t.id === statusFilter);
  const availableSecondary = SECONDARY_TABS.filter((t) => t.id !== "MANUAL_REVIEW" || statusCounts.MANUAL_REVIEW > 0 || statusFilter === "MANUAL_REVIEW");

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1.5">
        <div className="relative flex-1 min-w-0">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search company or contact..."
            aria-label="Search drafts"
            className="h-8 pl-8 pr-7 text-xs bg-muted/35 border-border/70 focus:bg-background"
          />
          {searchQuery && (
            <button
              type="button"
              onClick={() => onSearchChange("")}
              aria-label="Clear search"
              className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
            >
              <X className="h-3 w-3" />
            </button>
          )}
        </div>

        {showUnique && (
          <select
            aria-label="Filter by previously sent uniqueness"
            value={uniqueFilter}
            onChange={(e) => onUniqueChange(e.target.value as DraftUniqueFilter)}
            className={`h-8 shrink-0 rounded-lg border px-2 text-[11px] font-medium transition-colors focus:border-primary/60 focus:outline-none ${
              uniqueFilter !== "ALL"
                ? "border-primary/30 bg-primary/10 text-primary"
                : "border-border/70 bg-muted/35 text-muted-foreground hover:text-foreground"
            }`}
          >
            <option value="UNIQUE_BOTH">Unique ({uniqueCounts.UNIQUE_BOTH})</option>
            <option value="UNIQUE_COMPANY">New Co. ({uniqueCounts.UNIQUE_COMPANY})</option>
            <option value="UNIQUE_PERSON">New Person ({uniqueCounts.UNIQUE_PERSON})</option>
            <option value="ALL">Include Prior ({uniqueCounts.ALL})</option>
          </select>
        )}
      </div>

      <div className="flex items-center gap-1 rounded-lg bg-muted/50 p-1" role="group" aria-label="Filter drafts by status">
        {PRIMARY_TABS.map((opt) => {
          const active = statusFilter === opt.id;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => onStatusChange(opt.id)}
              className={`flex-1 inline-flex items-center justify-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-all ${
                active ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <span className="truncate">{opt.label}</span>
              <span className={`text-[10px] tabular-nums ${active ? "text-primary font-semibold" : "opacity-65"}`}>
                {statusCounts[opt.id]}
              </span>
            </button>
          );
        })}

        <select
          aria-label="More draft buckets"
          value={isSecondaryActive ? statusFilter : ""}
          onChange={(e) => {
            if (e.target.value) onStatusChange(e.target.value as DraftStatusFilter);
          }}
          className={`h-[26px] max-w-[102px] rounded-md px-1.5 text-[11px] font-medium transition-all focus:outline-none cursor-pointer ${
            isSecondaryActive
              ? "bg-background text-foreground shadow-sm"
              : "bg-transparent text-muted-foreground hover:text-foreground"
          }`}
        >
          {!isSecondaryActive && <option value="" disabled>More</option>}
          {availableSecondary.map((opt) => (
            <option key={opt.id} value={opt.id}>
              {opt.label} ({statusCounts[opt.id]})
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}

