"use client";

import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { LeadSummary } from "@/lib/types";
import { Card, CardContent, EmptyState, Input, StatusBadge } from "@/components/ui/primitives";
import { KestrelLoader } from "@/components/ui/KestrelLoader";
import { LeadDetailCard, type LeadDetail } from "@/components/leads/LeadDetailCard";

export default function LeadsPage() {
  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [minScore, setMinScore] = useState("");
  const [detail, setDetail] = useState<LeadDetail | null>(null);

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search.trim()) params.set("search", search.trim());
    if (minScore) params.set("min_fit_score", minScore);
    apiRequest<LeadSummary[]>(`/leads?${params.toString()}`).then(setLeads).catch(() => {}).finally(() => setLoading(false));
  }, [search, minScore]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Lead Explorer</h1>
          <p className="text-sm text-muted-foreground">Search researched startups, decision-makers, source URLs, and candidate fit scores.</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search companies or founders..." className="pl-8 w-64" />
          </div>
          <Input type="number" min={0} max={100} value={minScore} onChange={(e) => setMinScore(e.target.value)} placeholder="Min Fit %" className="w-28" />
        </div>
      </div>

      {loading ? (
        <KestrelLoader label="Loading researched leads..." />
      ) : leads.length === 0 ? (
        <EmptyState title="No leads discovered yet" description="Launch a campaign to discover and research startups matching your profile." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className={detail ? "lg:col-span-2" : "lg:col-span-3"}>
            <CardContent className="p-0 overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="border-b border-border text-left text-xs text-muted-foreground">
                  <tr>
                    <th className="p-3">Company</th>
                    <th className="p-3">Decision-Maker</th>
                    <th className="p-3">Contact Email</th>
                    <th className="p-3">Fit</th>
                    <th className="p-3">Research</th>
                    <th className="p-3">Email</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {leads.map((l) => (
                    <tr key={l.id} onClick={() => apiRequest<LeadDetail>(`/leads/${l.id}`).then(setDetail)} className="cursor-pointer hover:bg-muted/40">
                      <td className="p-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-medium">{l.company_name}</span>
                          {l.previously_sent_to_company && (
                            <span className="inline-flex items-center rounded-full border border-amber-500/35 bg-amber-500/12 px-2 py-0.5 text-[10px] font-medium text-amber-800 dark:text-amber-300">
                              Previously Sent
                            </span>
                          )}
                        </div>
                        <div className="text-xs text-muted-foreground">{l.industry || "—"} · {l.stage}</div>
                      </td>
                      <td className="p-3">
                        {l.primary_contact ? (
                          <div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-medium">{l.primary_contact.full_name}</span>
                              {l.previously_sent_to_person && (
                                <span className="inline-flex items-center rounded-full border border-orange-500/35 bg-orange-500/12 px-2 py-0.5 text-[10px] font-medium text-orange-800 dark:text-orange-300">
                                  Previously Sent
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-muted-foreground">{l.primary_contact.role_title}</div>
                          </div>
                        ) : <span className="text-xs text-muted-foreground">Not found</span>}
                      </td>
                      <td className="p-3 text-xs">
                        <div>{l.primary_contact?.email || "Missing"}</div>
                        {l.primary_contact && <StatusBadge status={l.primary_contact.email_verification_status} />}
                      </td>
                      <td className="p-3 font-semibold">{l.fit_score !== null ? `${Math.round(l.fit_score)}%` : "—"}</td>
                      <td className="p-3"><StatusBadge status={l.research_status} /></td>
                      <td className="p-3"><StatusBadge status={l.email_status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
          {detail && (
            <LeadDetailCard
              detail={detail}
              onUpdated={() => {
                if (detail.company.id) {
                  apiRequest<LeadDetail>(`/leads/${detail.company.id}`).then(setDetail);
                }
                const params = new URLSearchParams();
                if (search.trim()) params.set("search", search.trim());
                if (minScore) params.set("min_fit_score", minScore);
                apiRequest<LeadSummary[]>(`/leads?${params.toString()}`).then(setLeads);
              }}
            />
          )}
        </div>
      )}
    </div>
  );
}
