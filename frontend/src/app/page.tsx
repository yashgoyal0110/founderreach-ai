import Link from "next/link";
import { ArrowRight, CheckCircle2, FileCheck2, Lock, MailCheck, Search, Sparkles } from "lucide-react";

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-primary text-primary-foreground">
              <Sparkles className="h-4 w-4" />
            </div>
            <span className="text-sm font-semibold tracking-tight">FounderReach AI</span>
          </div>
          <div className="flex items-center gap-3">
            <Link href="/login" className="text-sm font-medium text-muted-foreground hover:text-foreground">
              Sign in
            </Link>
            <Link
              href="/register"
              className="inline-flex h-9 items-center gap-1.5 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
            >
              Get Started
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-20">
        <div className="max-w-3xl">
          <span className="inline-flex items-center rounded-full border border-border bg-muted px-3 py-1 text-xs font-medium text-muted-foreground">
            Multi-tenant • Resume-agnostic • Powered by Google Gemini
          </span>
          <h1 className="mt-5 text-4xl font-semibold tracking-tight sm:text-5xl">
            Research-backed outreach to startup founders, CTOs, and hiring leaders.
          </h1>
          <p className="mt-5 text-base leading-relaxed text-muted-foreground">
            Upload any resume, connect your own Gmail, Outlook, or SMTP mailbox, and describe the roles and startups
            you want to target in plain English. Every email is grounded in verifiable company URLs and your real
            experience, deterministically audited before you approve sending.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Link
              href="/register"
              className="inline-flex h-11 items-center gap-2 rounded-md bg-primary px-6 text-sm font-medium text-primary-foreground hover:opacity-90"
            >
              Create Free Workspace
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/login"
              className="inline-flex h-11 items-center rounded-md border border-border px-6 text-sm font-medium hover:bg-muted"
            >
              Sign in to Workspace
            </Link>
          </div>
        </div>

        <div className="mt-20 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              icon: FileCheck2,
              title: "Universal Resume Intelligence",
              desc: "Parse any PDF or DOCX into a versioned candidate profile distinguishing explicit facts from inferred skills.",
            },
            {
              icon: Search,
              title: "Evidence-Tracked Research",
              desc: "Gemini discovers real startups and decision-makers, storing verifiable source URLs for every factual claim.",
            },
            {
              icon: MailCheck,
              title: "Deterministic + AI Auditing",
              desc: "Zero em dashes, zero generic filler, 70–130 words, and strict checks against unsupported claims.",
            },
            {
              icon: Lock,
              title: "Approval-First Sending",
              desc: "Multi-tenant isolation, encrypted OAuth tokens, duplicate prevention, and automatic follow-up pause on reply.",
            },
          ].map((f) => {
            const Icon = f.icon;
            return (
              <div key={f.title} className="rounded-lg border border-border bg-card p-5">
                <Icon className="h-5 w-5 text-primary" />
                <h2 className="mt-3 text-sm font-semibold">{f.title}</h2>
                <p className="mt-1.5 text-sm text-muted-foreground">{f.desc}</p>
              </div>
            );
          })}
        </div>

        <div className="mt-16 rounded-lg border border-border bg-muted/40 p-6">
          <h3 className="text-sm font-semibold">Built for factual accuracy and human control</h3>
          <div className="mt-3 grid gap-2 text-sm text-muted-foreground sm:grid-cols-3">
            <div className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-500" /> Never fabricates company or candidate facts</div>
            <div className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-500" /> Explicit user approval before every send</div>
            <div className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-500" /> Strict tenant isolation across workspaces</div>
          </div>
        </div>
      </main>
    </div>
  );
}
