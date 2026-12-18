"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { CheckCircle2, Circle, FileText, Mail, Rocket } from "lucide-react";
import { apiRequest } from "@/lib/api";
import type { Campaign, EmailIntegration, ResumeRecord } from "@/lib/types";
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/primitives";

export default function OnboardingPage() {
  const [resumes, setResumes] = useState<ResumeRecord[]>([]);
  const [integrations, setIntegrations] = useState<EmailIntegration[]>([]);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);

  useEffect(() => {
    Promise.all([
      apiRequest<ResumeRecord[]>("/resumes").catch(() => []),
      apiRequest<EmailIntegration[]>("/integrations").catch(() => []),
      apiRequest<Campaign[]>("/campaigns").catch(() => []),
    ]).then(([r, i, c]) => {
      setResumes(r);
      setIntegrations(i);
      setCampaigns(c);
    });
  }, []);

  const steps = [
    {
      done: resumes.length > 0,
      title: "1. Upload your resume (PDF or DOCX)",
      desc: "Extract your structured candidate profile, review explicit vs inferred skills, and make any corrections.",
      href: "/resumes",
      cta: resumes.length > 0 ? "Manage Resume" : "Upload Resume",
      icon: FileText,
    },
    {
      done: integrations.some((i) => i.status === "connected"),
      title: "2. Connect your email account",
      desc: "Authorize Gmail, Outlook, or SMTP so approved emails send directly from your real inbox.",
      href: "/integrations",
      cta: integrations.length > 0 ? "Manage Accounts" : "Connect Email",
      icon: Mail,
    },
    {
      done: campaigns.length > 0,
      title: "3. Launch your first natural-language campaign",
      desc: "Describe your target roles, startup stages, and locations in one sentence and let Gemini research real leads.",
      href: "/campaigns/new",
      cta: "Create Campaign",
      icon: Rocket,
    },
  ];

  return (
    <div className="min-h-screen bg-background p-6">
      <div className="mx-auto max-w-3xl py-10 space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Workspace Onboarding</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Complete these three steps to generate personalized, evidence-backed founder outreach.
            </p>
          </div>
          <Link href="/dashboard">
            <Button variant="outline">Go to Dashboard</Button>
          </Link>
        </div>

        <div className="space-y-4">
          {steps.map((s) => {
            const Icon = s.icon;
            return (
              <Card key={s.title}>
                <CardHeader className="flex flex-row items-start justify-between gap-4">
                  <div className="flex items-start gap-3">
                    {s.done ? (
                      <CheckCircle2 className="mt-0.5 h-5 w-5 text-emerald-500 shrink-0" />
                    ) : (
                      <Circle className="mt-0.5 h-5 w-5 text-muted-foreground shrink-0" />
                    )}
                    <div>
                      <CardTitle className="flex items-center gap-2 text-base">
                        <Icon className="h-4 w-4 text-primary" />
                        {s.title}
                      </CardTitle>
                      <CardDescription className="mt-1">{s.desc}</CardDescription>
                    </div>
                  </div>
                  <Link href={s.href}>
                    <Button variant={s.done ? "outline" : "primary"} size="sm">
                      {s.cta}
                    </Button>
                  </Link>
                </CardHeader>
                <CardContent className="pt-0" />
              </Card>
            );
          })}
        </div>
      </div>
    </div>
  );
}
