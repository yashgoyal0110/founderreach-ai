"use client";

import { ExternalLink, FileCheck2, Globe } from "lucide-react";

function formatUrlHost(url: string): string {
  try {
    const u = new URL(url);
    const path = u.pathname && u.pathname !== "/" ? u.pathname : "";
    return `${u.hostname.replace(/^www\./, "")}${path}`.slice(0, 64);
  } catch {
    return url.slice(0, 64);
  }
}

export function DraftEvidencePanel({
  sourceUrls,
  candidateRefs,
}: {
  sourceUrls: string[];
  candidateRefs: string[];
}) {
  return (
    <div className="grid gap-4 pt-2 md:grid-cols-2">
      <div className="rounded-xl border border-border bg-muted/25 p-4">
        <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
          <Globe className="h-3.5 w-3.5 text-primary" />
          <span>Verified Source Links</span>
          <span className="ml-auto text-[11px] font-normal text-muted-foreground">{sourceUrls.length}</span>
        </div>
        {sourceUrls.length === 0 ? (
          <p className="mt-2.5 text-xs text-muted-foreground">No external source URLs attached.</p>
        ) : (
          <ul className="mt-2.5 space-y-1.5">
            {sourceUrls.map((u) => (
              <li key={u}>
                <a
                  href={u}
                  target="_blank"
                  rel="noreferrer"
                  className="group flex items-center justify-between gap-2 rounded-lg border border-border/70 bg-card px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:border-primary/40 hover:text-primary"
                >
                  <span className="truncate">{formatUrlHost(u)}</span>
                  <ExternalLink className="h-3 w-3 shrink-0 opacity-60 group-hover:opacity-100" />
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="rounded-xl border border-border bg-muted/25 p-4">
        <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
          <FileCheck2 className="h-3.5 w-3.5 text-primary" />
          <span>Candidate Resume Evidence</span>
          <span className="ml-auto text-[11px] font-normal text-muted-foreground">{candidateRefs.length}</span>
        </div>
        {candidateRefs.length === 0 ? (
          <p className="mt-2.5 text-xs text-muted-foreground">No resume claims referenced.</p>
        ) : (
          <ul className="mt-2.5 space-y-2">
            {candidateRefs.map((ref, i) => (
              <li
                key={i}
                className="rounded-lg border-l-2 border-primary/70 bg-card px-3 py-2 text-xs leading-relaxed text-foreground/90 shadow-[0_1px_1px_rgba(15,23,42,0.03)]"
              >
                {ref}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
