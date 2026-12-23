"use client";

import { useState } from "react";
import { ChevronDown, ChevronRight, ExternalLink, FileCheck2, Globe } from "lucide-react";

function formatUrlHost(url: string): string {
  try {
    const u = new URL(url);
    const path = u.pathname && u.pathname !== "/" ? u.pathname : "";
    return `${u.hostname.replace(/^www\./, "")}${path}`.slice(0, 56);
  } catch {
    return url.slice(0, 56);
  }
}

export function DraftEvidencePanel({
  sourceUrls,
  candidateRefs,
}: {
  sourceUrls: string[];
  candidateRefs: string[];
}) {
  const [open, setOpen] = useState(true);

  return (
    <div className="border-t border-border/70 pt-3">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between text-left text-xs font-medium text-muted-foreground hover:text-foreground"
      >
        <span className="inline-flex items-center gap-1.5">
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          <span>Evidence &amp; Grounding</span>
          <span className="text-[11px] font-normal text-muted-foreground/80">
            · {sourceUrls.length} source{sourceUrls.length === 1 ? "" : "s"} · {candidateRefs.length} resume ref{candidateRefs.length === 1 ? "" : "s"}
          </span>
        </span>
      </button>

      {open && (
        <div className="mt-3 grid gap-4 md:grid-cols-2">
          <div className="space-y-1.5">
            <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
              <Globe className="h-3 w-3 text-primary" />
              <span>Verified Sources</span>
            </div>
            {sourceUrls.length === 0 ? (
              <p className="text-xs text-muted-foreground/80">No external source URLs attached.</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {sourceUrls.map((u) => (
                  <a
                    key={u}
                    href={u}
                    target="_blank"
                    rel="noreferrer"
                    className="group inline-flex max-w-full items-center gap-1.5 rounded-md border border-border/70 bg-muted/30 px-2.5 py-1 text-[11px] text-muted-foreground transition-colors hover:border-primary/40 hover:text-primary"
                  >
                    <span className="truncate">{formatUrlHost(u)}</span>
                    <ExternalLink className="h-2.5 w-2.5 shrink-0 opacity-60 group-hover:opacity-100" />
                  </a>
                ))}
              </div>
            )}
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
              <FileCheck2 className="h-3 w-3 text-primary" />
              <span>Resume Proof Points</span>
            </div>
            {candidateRefs.length === 0 ? (
              <p className="text-xs text-muted-foreground/80">No resume claims referenced.</p>
            ) : (
              <ul className="space-y-1.5">
                {candidateRefs.map((ref, i) => (
                  <li key={i} className="border-l-2 border-primary/50 pl-2.5 text-xs leading-relaxed text-foreground/85">
                    {ref}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
