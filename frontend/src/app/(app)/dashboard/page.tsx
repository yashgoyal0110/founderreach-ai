"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, Building2, CheckSquare, Inbox, MailCheck, Rocket, Send, ThumbsUp, Users } from "lucide-react";
import { apiRequest, fetchHealthStatus } from "@/lib/api";
import type { AnalyticsOverview, Campaign } from "@/lib/types";
import { AlertBanner, Button, Card, CardContent, CardHeader, CardTitle, EmptyState, StatusBadge } from "@/components/ui/primitives";
import { KestrelLoader } from "@/components/ui/KestrelLoader";

export default function DashboardPage() {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [geminiReady, setGeminiReady] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiRequest<AnalyticsOverview>("/analytics/overview"),
      apiRequest<Campaign[]>("/campaigns"),
      fetchHealthStatus().catch(() => null),
    ])
      .then(([ov, cs, h]) => {
        setOverview(ov);
        setCampaigns(cs);
        if (h) setGeminiReady(h.integrations.gemini_configured);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <KestrelLoader label="Loading workspace overview..." />;

  const metrics = [
    { label: "Total Campaigns", value: overview?.total_campaigns ?? 0, icon: Rocket },
    { label: "Companies Discovered", value: overview?.total_companies_discovered ?? 0, icon: Building2 },
    { label: "Leads Researched", value: overview?.total_leads_researched ?? 0, icon: Users },
    { label: "Emails Generated", value: overview?.emails_generated ?? 0, icon: MailCheck },
    { label: "Emails Approved", value: overview?.emails_approved ?? 0, icon: CheckSquare },
    { label: "Emails Sent", value: overview?.emails_sent ?? 0, icon: Send },
    { label: "Replies Received", value: overview?.replies_received ?? 0, icon: Inbox },
    { label: "Positive Replies", value: overview?.positive_replies ?? 0, icon: ThumbsUp },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Overview</h1>
          <p className="text-sm text-muted-foreground">Real-time outreach pipeline and campaign metrics.</p>
        </div>
        <div className="flex items-center gap-2">
          <Link href="/resumes"><Button variant="outline" size="sm">Manage Resume</Button></Link>
          <Link href="/campaigns/new"><Button size="sm">New Campaign</Button></Link>
        </div>
      </div>

      {geminiReady === false && (
        <AlertBanner
          tone="amber"
          title="Gemini API Key Configuration Required"
          message="Configure GEMINI_API_KEY in backend environment or Super Admin settings before running AI parsing or discovery."
        />
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {metrics.map((m) => {
          const Icon = m.icon;
          return (
            <Card key={m.label}>
              <CardHeader className="flex flex-row items-center justify-between pb-1">
                <span className="text-xs font-medium text-muted-foreground">{m.label}</span>
                <Icon className="h-4 w-4 text-muted-foreground" />
              </CardHeader>
              <CardContent><div className="text-2xl font-semibold">{m.value}</div></CardContent>
            </Card>
          );
        })}
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Recent Campaigns</CardTitle>
          <Link href="/campaigns" className="text-xs font-medium text-primary hover:underline">View all</Link>
        </CardHeader>
        <CardContent>
          {campaigns.length === 0 ? (
            <EmptyState
              title="No campaigns yet"
              description="Upload your resume, connect email, and launch a natural-language campaign."
              action={<Link href="/onboarding"><Button size="sm">Start Onboarding</Button></Link>}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="border-b border-border text-left text-xs text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-4">Campaign</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">Companies</th>
                    <th className="py-2 pr-4">Drafts</th>
                    <th className="py-2 pr-4">Sent</th>
                    <th className="py-2 pr-4">Replies</th>
                    <th className="py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {campaigns.slice(0, 6).map((c) => (
                    <tr key={c.id} className="hover:bg-muted/40">
                      <td className="py-3 pr-4 font-medium">{c.name}</td>
                      <td className="py-3 pr-4"><StatusBadge status={c.status} /></td>
                      <td className="py-3 pr-4">{c.stats.companies}</td>
                      <td className="py-3 pr-4">{c.stats.drafts}</td>
                      <td className="py-3 pr-4">{c.stats.sent}</td>
                      <td className="py-3 pr-4">{c.stats.replies}</td>
                      <td className="py-3 text-right">
                        <Link href={`/campaigns/${c.id}`} className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline">
                          Open <ArrowUpRight className="h-3.5 w-3.5" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
