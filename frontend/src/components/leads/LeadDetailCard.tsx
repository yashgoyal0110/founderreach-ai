"use client";

import { ExternalLink } from "lucide-react";
import { Badge, Card, CardContent, CardHeader, CardTitle, StatusBadge } from "@/components/ui/primitives";

export interface LeadDetail {
  company: { name: string; website: string; industry: string; stage: string; location: string; description: string };
  research: { summary: string; products: string[]; technical_direction: string; hiring_signals: string[]; unknown_fields: string[] } | null;
  evidence: Array<{ id: string; source_url: string; source_title: string; extracted_claim: string; verification_status: string }>;
  contacts: Array<{ id: string; full_name: string; role_title: string; linkedin_url: string | null; email: string | null; email_verification_status: string; identity_verification_status: string }>;
  match: { fit_score: number; matching_skills: string[]; relevant_projects: string[]; experience_evidence: string[]; gaps: string[]; reasoning: string } | null;
}

export function LeadDetailCard({ detail }: { detail: LeadDetail }) {
  return (
    <Card className="lg:col-span-1">
      <CardHeader>
        <CardTitle className="flex items-center justify-between">
          <span>{detail.company.name}</span>
          <a href={detail.company.website} target="_blank" rel="noreferrer" className="text-primary"><ExternalLink className="h-4 w-4" /></a>
        </CardTitle>
        <p className="text-xs text-muted-foreground">{detail.company.industry} · {detail.company.stage} · {detail.company.location}</p>
      </CardHeader>
      <CardContent className="space-y-4 text-xs">
        {detail.match && (
          <div className="rounded-md bg-muted/50 p-3 space-y-1.5">
            <div className="font-semibold">Candidate Fit: {Math.round(detail.match.fit_score)}%</div>
            <p className="text-muted-foreground">{detail.match.reasoning}</p>
            <div className="flex flex-wrap gap-1 pt-1">
              {detail.match.matching_skills.map((s) => <Badge key={s} tone="blue">{s}</Badge>)}
            </div>
          </div>
        )}
        <div>
          <p className="font-semibold mb-1.5">Evidence Sources ({detail.evidence.length})</p>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {detail.evidence.map((ev) => (
              <div key={ev.id} className="rounded border border-border p-2">
                <div className="flex items-center justify-between gap-1">
                  <a href={ev.source_url} target="_blank" rel="noreferrer" className="text-primary underline truncate">{ev.source_title || ev.source_url}</a>
                  <StatusBadge status={ev.verification_status} />
                </div>
                <p className="mt-1 text-muted-foreground">{ev.extracted_claim}</p>
              </div>
            ))}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
