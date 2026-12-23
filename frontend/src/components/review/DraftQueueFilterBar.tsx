"use client";

import { Filter, Search, Sparkles, X } from "lucide-react";
import { Input } from "@/components/ui/primitives";
import type { DraftStatusFilter, DraftUniqueFilter } from "@/lib/draft-queue";

const STATUS_OPTIONS: { id: DraftStatusFilter; label: string }[] = [
  { id: "ALL", label: "All" },
  { id: "AWAITING_APPROVAL", label: "Awaiting" },
  { id: "MANUAL_REVIEW", label: "Manual Review" },
  { id: "SENT", label: "Sent" },
  { id: "REJECTED", label: "Rejected" },
];

const UNIQUE_OPTIONS: { id: DraftUniqueFilter; label: string; hint: string }[] = [
  { id: "ALL", label: "All", hint: "Show all drafts" },
  { id: "UNIQUE_BOTH", label: "Unique Only", hint: "Not sent to company or person" },
  { id: "UNIQUE_COMPANY", label: "Unique Company", hint: "Not sent to company" },
  { id: "UNIQUE_PERSON", label: "Unique Person", hint: "Not sent to person" },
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
  totalCount, visibleCount, statusFilter, uniqueFilter, searchQuery,
  statusCounts, uniqueCounts, onStatusChange, onUniqueChange, onSearchChange, onReset,
}: Props) {
  const showUnique = statusFilter === "ALL" || statusFilter === "AWAITING_APPROVAL" || statusFilter === "MANUAL_REVIEW";
  const hasFilters = statusFilter !== "ALL" || uniqueFilter !== "ALL" || searchQuery.trim().length > 0;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-sm font-semibold tracking-tight">
          <Filter className="h-3.5 w-3.5 text-primary" />
          <span>Draft Queue</span>
          <span className="ml-1 rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground tabular-nums">
            {visibleCount}{visibleCount !== totalCount ? ` / ${totalCount}` : ""}
          </span>
        </div>
        {hasFilters && (
          <button type="button" onClick={onReset} className="inline-flex items-center gap-1 text-[11px] font-medium text-muted-foreground hover:text-primary">
            <X className="h-3 w-3" /> Reset
          </button>
        )}
      </div>

      <div className="relative">
        <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={searchQuery}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder="Search company, founder, subject..."
          aria-label="Search drafts"
          className="h-8 pl-8 pr-7 text-xs"
        />
        {searchQuery && (
          <button type="button" onClick={() => onSearchChange("")} aria-label="Clear search" className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground">
            <X className="h-3 w-3" />
          </button>
        )}
      </div>

      <div className="space-y-1.5">
        <div className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">Status</div>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter drafts by status">
          {STATUS_OPTIONS.filter((o) => o.id !== "MANUAL_REVIEW" || statusCounts.MANUAL_REVIEW > 0).map((opt) => {
            const active = statusFilter === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => onStatusChange(opt.id)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition-all ${
                  active ? "border-primary/60 bg-primary/15 text-primary shadow-sm" : "border-border/80 bg-background text-muted-foreground hover:border-border hover:text-foreground"
                }`}
              >
                <span>{opt.label}</span>
                <span className={`rounded px-1 text-[10px] tabular-nums ${active ? "bg-primary/15 text-primary" : "bg-muted text-muted-foreground"}`}>{statusCounts[opt.id]}</span>
              </button>
            );
          })}
        </div>
      </div>

      {showUnique && (
        <div className="rounded-lg border border-border/70 bg-muted/30 p-2.5 space-y-1.5">
          <div className="flex items-center gap-1 text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
            <Sparkles className="h-3 w-3 text-primary" />
            <span>{statusFilter === "AWAITING_APPROVAL" ? "Awaiting · Unique Only" : "Unique Only"}</span>
          </div>
          <div className="grid grid-cols-2 gap-1.5" role="group" aria-label="Filter by previously sent uniqueness">
            {UNIQUE_OPTIONS.map((opt) => {
              const active = uniqueFilter === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  title={opt.hint}
                  onClick={() => onUniqueChange(opt.id)}
                  className={`flex items-center justify-between gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition-all ${
                    active ? "border-primary/60 bg-background text-primary shadow-sm" : "border-transparent text-muted-foreground hover:bg-background/70 hover:text-foreground"
                  }`}
                >
                  <span className="truncate">{opt.label}</span>
                  <span className="text-[10px] tabular-nums opacity-75">{uniqueCounts[opt.id]}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
