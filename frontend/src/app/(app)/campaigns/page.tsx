"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, Pause, Play, Plus, XCircle } from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { Campaign } from "@/lib/types";
import { Button, Card, CardContent, CardHeader, CardTitle, EmptyState, StatusBadge } from "@/components/ui/primitives";
import { KestrelLoader } from "@/components/ui/KestrelLoader";

export default function CampaignsListPage() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    const data = await apiRequest<Campaign[]>("/campaigns");
    setCampaigns(data);
    setLoading(false);
  };

  useEffect(() => {
    load().catch(() => setLoading(false));
  }, []);

  const act = async (id: string, action: "launch" | "pause" | "resume" | "cancel") => {
    await apiRequest(`/campaigns/${id}/${action}`, { method: "POST" });
    await load();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Campaigns</h1>
          <p className="text-sm text-muted-foreground">Manage natural-language outreach campaigns, execution states, and daily limits.</p>
        </div>
        <Link href="/campaigns/new">
          <Button size="sm"><Plus className="h-4 w-4" /> New Campaign</Button>
        </Link>
      </div>

      {loading ? (
        <KestrelLoader label="Loading campaigns..." />
      ) : campaigns.length === 0 ? (
        <EmptyState
          title="No campaigns created"
          description="Write one natural-language instruction and Gemini will build a validated campaign config."
          action={<Link href="/campaigns/new"><Button size="sm">Create First Campaign</Button></Link>}
        />
      ) : (
        <div className="grid gap-4">
          {campaigns.map((c) => (
            <Card key={c.id}>
              <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <CardTitle>{c.name}</CardTitle>
                    <StatusBadge status={c.status} />
                  </div>
                  <p className="mt-1 max-w-3xl text-xs text-muted-foreground">{c.natural_language_prompt}</p>
                </div>
                <div className="flex items-center gap-2">
                  {c.status === "PENDING" && (
                    <Button size="sm" onClick={() => act(c.id, "launch")}><Play className="h-3.5 w-3.5" /> Launch</Button>
                  )}
                  {["DISCOVERY", "RESEARCH", "CONTACT_IDENTIFICATION", "MATCHING", "EMAIL_GENERATION"].includes(c.status) && (
                    <Button variant="outline" size="sm" onClick={() => act(c.id, "pause")}><Pause className="h-3.5 w-3.5" /> Pause</Button>
                  )}
                  {c.status === "PAUSED" && (
                    <Button size="sm" onClick={() => act(c.id, "resume")}><Play className="h-3.5 w-3.5" /> Resume</Button>
                  )}
                  {!["CANCELLED", "SENT"].includes(c.status) && (
                    <Button variant="ghost" size="sm" onClick={() => act(c.id, "cancel")} title="Cancel">
                      <XCircle className="h-3.5 w-3.5 text-red-500" />
                    </Button>
                  )}
                  <Link href={`/campaigns/${c.id}`}>
                    <Button variant="outline" size="sm">Details <ArrowUpRight className="h-3.5 w-3.5" /></Button>
                  </Link>
                </div>
              </CardHeader>
              <CardContent className="pt-0">
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
                  <div className="h-full bg-primary transition-all" style={{ width: `${c.progress_percent}%` }} />
                </div>
                <div className="mt-3 flex flex-wrap gap-5 text-xs text-muted-foreground">
                  <span>Companies: <strong className="text-foreground">{c.stats.companies}</strong></span>
                  <span>Contacts: <strong className="text-foreground">{c.stats.contacts}</strong></span>
                  <span>Drafts: <strong className="text-foreground">{c.stats.drafts}</strong></span>
                  <span>Approved: <strong className="text-foreground">{c.stats.approved}</strong></span>
                  <span>Sent: <strong className="text-foreground">{c.stats.sent}</strong></span>
                  <span>Replies: <strong className="text-foreground">{c.stats.replies}</strong></span>
                  <span>Daily limit: <strong className="text-foreground">{c.daily_limit}</strong></span>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
