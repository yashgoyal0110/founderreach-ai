"use client";

import { Check, FileText, Trash2 } from "lucide-react";
import type { ResumeRecord } from "@/lib/types";
import { Badge, Card, CardContent, CardHeader, CardTitle, StatusBadge } from "@/components/ui/primitives";

export function ResumeVersionList({
  resumes,
  selectedId,
  onSelect,
  onActivate,
  onDelete,
}: {
  resumes: ResumeRecord[];
  selectedId: string | null;
  onSelect: (r: ResumeRecord) => void;
  onActivate: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  return (
    <Card>
      <CardHeader><CardTitle>Resume Versions</CardTitle></CardHeader>
      <CardContent className="space-y-2">
        {resumes.map((r) => (
          <div
            key={r.id}
            onClick={() => onSelect(r)}
            className={`cursor-pointer rounded-md border p-3 text-sm ${r.id === selectedId ? "border-primary bg-primary/5" : "border-border hover:bg-muted/50"}`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 font-medium truncate">
                <FileText className="h-4 w-4 text-primary shrink-0" />v{r.version_number} · {r.original_filename}
              </span>
              {r.is_active && <Badge tone="green">Active</Badge>}
            </div>
            <div className="mt-2 flex items-center justify-between text-xs">
              <StatusBadge status={r.parse_status} />
              <div className="flex gap-1">
                {!r.is_active && (
                  <button onClick={(e) => { e.stopPropagation(); onActivate(r.id); }} className="rounded p-1 hover:bg-muted" title="Set active">
                    <Check className="h-3.5 w-3.5" />
                  </button>
                )}
                <button onClick={(e) => { e.stopPropagation(); onDelete(r.id); }} className="rounded p-1 text-red-500 hover:bg-muted" title="Delete">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
