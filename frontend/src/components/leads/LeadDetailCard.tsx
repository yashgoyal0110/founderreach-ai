"use client";

import { useState } from "react";
import { ExternalLink, Search } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, StatusBadge } from "@/components/ui/primitives";

export interface LeadDetail {
  company: { id?: string; name: string; website: string; industry: string; stage: string; location: string; description: string };
  research: { summary: string; products: string[]; technical_direction: string; hiring_signals: string[]; unknown_fields: string[] } | null;
  evidence: Array<{ id: string; source_url: string; source_title: string; extracted_claim: string; verification_status: string }>;
  contacts: Array<{ id: string; full_name: string; role_title: string; linkedin_url: string | null; email: string | null; email_verification_status: string; identity_verification_status: string }>;
  match: { fit_score: number; matching_skills: string[]; relevant_projects: string[]; experience_evidence: string[]; gaps: string[]; reasoning: string } | null;
}

export function LeadDetailCard({ detail, onUpdated }: { detail: LeadDetail; onUpdated?: () => void }) {
  const [busyId, setBusyId] = useState<string | null>(null);
  const [editId, setEditId] = useState<string | null>(null);
  const [editVal, setEditVal] = useState("");

  const enrich = async (contactId: string) => {
    setBusyId(contactId);
    try {
      await apiRequest(`/leads/contacts/${contactId}/enrich-email`, { method: "POST" });
      onUpdated?.();
    } finally {
      setBusyId(null);
    }
  };

  const saveEmail = async (contactId: string) => {
    setBusyId(contactId);
    try {
      await apiRequest(`/leads/contacts/${contactId}`, {
        method: "PATCH",
        body: JSON.stringify({ email: editVal, email_verification_status: "verified" }),
      });
      setEditId(null);
      onUpdated?.();
    } finally {
      setBusyId(null);
    }
  };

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
        <div>
          <p className="font-semibold mb-1.5">Decision-Makers ({detail.contacts.length})</p>
          <div className="space-y-2">
            {detail.contacts.map((c) => (
              <div key={c.id} className="rounded border border-border p-2.5 space-y-1.5">
                <div className="flex items-center justify-between gap-1">
                  <span className="font-semibold">{c.full_name}</span>
                  <StatusBadge status={c.email_verification_status} />
                </div>
                <div className="text-muted-foreground">{c.role_title}</div>
                <div className="font-mono text-[11px]">{c.email || "No email found yet"}</div>
                {editId === c.id ? (
                  <div className="flex gap-1.5 pt-1">
                    <Input value={editVal} onChange={(e) => setEditVal(e.target.value)} placeholder="email@company.com" className="h-7 text-xs" />
                    <Button size="sm" onClick={() => saveEmail(c.id)} disabled={busyId === c.id}>Save</Button>
                  </div>
                ) : (
                  <div className="flex items-center gap-2 pt-1">
                    <Button variant="outline" size="sm" onClick={() => enrich(c.id)} disabled={busyId === c.id}>
                      <Search className="h-3 w-3" /> {busyId === c.id ? "Searching..." : "Find Email"}
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => { setEditId(c.id); setEditVal(c.email || ""); }}>Edit</Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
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
