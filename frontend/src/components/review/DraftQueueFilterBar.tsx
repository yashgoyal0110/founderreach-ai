"use client";

import { Search, Sparkles, X } from "lucide-react";
import { Input } from "@/components/ui/primitives";
import type { DraftStatusFilter, DraftUniqueFilter } from "@/lib/draft-queue";

const STATUS_OPTIONS: { id: DraftStatusFilter; label: string }[] = [
  { id: "ALL", label: "All" },
  { id: "AWAITING_APPROVAL", label: "Awaiting" },
  { id: "MANUAL_REVIEW", label: "Review" },
  { id: "SENT", label: "Sent" },
  { id: "REJECTED", label: "Rejected" },
];

const UNIQUE_OPTIONS: { id: DraftUniqueFilter; label: string; hint: string }[] = [
  { id: "ALL", label: "All", hint: "Show all drafts" },
  { id: "UNIQUE_BOTH", label: "Unique Only", hint: "Not sent to company or person" },
  { id: "UNIQUE_COMPANY", label: "Company", hint: "Not sent to company" },
  { id: "UNIQUE_PERSON", label: "Person", hint: "Not sent to person" },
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
    <div className="space-y-2.5">
      <div className="flex items-center gap-2">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search company, founder, subject..."
            aria-label="Search drafts"
            className="h-8 pl-8 pr-7 text-xs bg-muted/35 border-border/70 focus:bg-background"
          />
          {searchQuery && (
            <button type="button" onClick={() => onSearchChange("")} aria-label="Clear search" className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground">
              <X className="h-3 w-3" />
            </button>
          )}
        </div>
        <span className="shrink-0 text-[11px] font-medium text-muted-foreground tabular-nums">
          {visibleCount}{visibleCount !== totalCount ? `/${totalCount}` : ""}
        </span>
        {hasFilters && (
          <button type="button" onClick={onReset} title="Reset filters" className="shrink-0 rounded-md px-1.5 py-1 text-[11px] font-medium text-muted-foreground hover:bg-muted hover:text-primary">
            Reset
          </button>
        )}
      </div>

      <div className="flex items-center gap-1 rounded-lg bg-muted/50 p-1" role="group" aria-label="Filter drafts by status">
        {STATUS_OPTIONS.filter((o) => o.id !== "MANUAL_REVIEW" || statusCounts.MANUAL_REVIEW > 0).map((opt) => {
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
              <span>{opt.label}</span>
              <span className={`text-[10px] tabular-nums ${active ? "text-primary font-semibold" : "opacity-70"}`}>{statusCounts[opt.id]}</span>
            </button>
          );
        })}
      </div>

      {showUnique && (
        <div className="flex items-center gap-1.5 text-[11px]" role="group" aria-label="Filter by previously sent uniqueness">
          <Sparkles className="h-3 w-3 shrink-0 text-primary" />
          <div className="flex flex-1 flex-wrap items-center gap-1">
            {UNIQUE_OPTIONS.map((opt) => {
              const active = uniqueFilter === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  title={opt.hint}
                  onClick={() => onUniqueChange(opt.id)}
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium transition-colors ${
                    active
                      ? "bg-primary/15 text-primary"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground"
                  }`}
                >
                  <span>{opt.label}</span>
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
