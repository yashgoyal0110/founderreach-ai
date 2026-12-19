"use client";

import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import type { AnalyticsOverview } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle, EmptyState, StatusBadge } from "@/components/ui/primitives";
import { KestrelLoader } from "@/components/ui/KestrelLoader";

export default function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsOverview | null>(null);

  useEffect(() => {
    apiRequest<AnalyticsOverview>("/analytics/overview").then(setData).catch(() => {});
  }, []);

  if (!data) return <KestrelLoader label="Loading analytics..." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Analytics</h1>
        <p className="text-sm text-muted-foreground">Delivery outcomes, reply performance, follow-up effectiveness, and campaign comparisons.</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Emails Sent", value: data.emails_sent },
          { label: "Delivery Failures", value: data.delivery_failures },
          { label: "Reply Rate", value: `${data.reply_rate_pct}%` },
          { label: "Positive Reply Rate", value: `${data.positive_reply_rate_pct}%` },
        ].map((k) => (
          <Card key={k.label}>
            <CardHeader className="pb-1"><span className="text-xs text-muted-foreground">{k.label}</span></CardHeader>
            <CardContent><div className="text-2xl font-semibold">{k.value}</div></CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader><CardTitle>Follow-up Performance</CardTitle></CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-3 text-sm">
          <div className="rounded-md border border-border p-3"><div className="text-xs text-muted-foreground">Scheduled</div><div className="text-xl font-semibold">{data.followup_performance.scheduled}</div></div>
          <div className="rounded-md border border-border p-3"><div className="text-xs text-muted-foreground">Sent</div><div className="text-xl font-semibold">{data.followup_performance.sent}</div></div>
          <div className="rounded-md border border-border p-3"><div className="text-xs text-muted-foreground">Cancelled (Reply / Opt-out / User)</div><div className="text-xl font-semibold">{data.followup_performance.cancelled}</div></div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Campaign Comparisons</CardTitle></CardHeader>
        <CardContent>
          {data.campaign_comparisons.length === 0 ? (
            <EmptyState title="No campaigns to compare" description="Launch at least one campaign to analyze performance." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="border-b border-border text-left text-xs text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-4">Campaign</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">Companies</th>
                    <th className="py-2 pr-4">Sent</th>
                    <th className="py-2 pr-4">Replies</th>
                    <th className="py-2 pr-4">Positive</th>
                    <th className="py-2">Reply Rate</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {data.campaign_comparisons.map((c) => (
                    <tr key={c.campaign_id}>
                      <td className="py-2.5 pr-4 font-medium">{c.name}</td>
                      <td className="py-2.5 pr-4"><StatusBadge status={c.status} /></td>
                      <td className="py-2.5 pr-4">{c.companies}</td>
                      <td className="py-2.5 pr-4">{c.sent}</td>
                      <td className="py-2.5 pr-4">{c.replies}</td>
                      <td className="py-2.5 pr-4">{c.positive_replies}</td>
                      <td className="py-2.5 font-semibold">{c.reply_rate_pct}%</td>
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
