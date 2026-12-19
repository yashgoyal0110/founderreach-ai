import Link from "next/link";
import { ArrowRight, CheckCircle2, Compass, FileCheck2, Lock, MailCheck, Search } from "lucide-react";

export default function LandingPage() {
  return (
    <div className="min-h-screen text-foreground">
      <header className="border-b border-border/80 bg-background/80 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-[#C2572B] to-[#E3834A] text-white shadow-sm">
              <Compass className="h-4 w-4" />
            </div>
            <div>
              <span className="text-sm font-semibold tracking-tight">Kestrel</span>
              <span className="ml-2 hidden text-[11px] text-muted-foreground sm:inline">Precision Founder Outreach</span>
            </div>
          </div>
          <Link
            href="/login"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-gradient-to-r from-[#C2572B] to-[#D66F33] px-4 text-sm font-medium text-white shadow-sm hover:brightness-105"
          >
            Sign In
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-20">
        <div className="max-w-3xl">
          <span className="inline-flex items-center rounded-full border border-primary/25 bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
            Invite-Only Workspace • Gemini Deep Research • Evidence-Backed Outreach
          </span>
          <h1 className="mt-6 text-4xl font-semibold tracking-tight sm:text-5xl leading-[1.12]">
            Research-backed outreach to startup founders, CTOs, and engineering leaders.
          </h1>
          <p className="mt-5 text-base leading-relaxed text-muted-foreground">
            Upload your resume, connect your own Gmail, Outlook, or SMTP inbox, and describe the startups and roles
            you want to target in plain English. Kestrel researches real companies with source URLs, matches your
            actual experience, and drafts concise outreach ready for your approval.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-4">
            <Link
              href="/login"
              className="inline-flex h-11 items-center gap-2 rounded-lg bg-gradient-to-r from-[#C2572B] to-[#D66F33] px-6 text-sm font-medium text-white shadow-sm hover:brightness-105"
            >
              Sign in to Kestrel
              <ArrowRight className="h-4 w-4" />
            </Link>
            <span className="text-xs text-muted-foreground">
              Need access? Ask your workspace administrator to provision your account.
            </span>
          </div>
        </div>

        <div className="mt-20 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { icon: FileCheck2, title: "Universal Resume Intelligence", desc: "Parse any PDF or DOCX into a versioned candidate profile separating explicit facts from inferred skills." },
            { icon: Search, title: "Deep Research Grounding", desc: "Gemini Deep Research discovers real startups and verified decision-makers with stored source URLs." },
            { icon: MailCheck, title: "Deterministic + AI Auditing", desc: "Clean salutation, body, and closing layout with zero em dashes, zero generic filler, and strict claim checks." },
            { icon: Lock, title: "Approval-First Sending", desc: "Multi-tenant isolation, encrypted OAuth credentials, duplicate prevention, and automatic follow-up pause on reply." },
          ].map((f) => {
            const Icon = f.icon;
            return (
              <div key={f.title} className="rounded-xl border border-border bg-card p-5 shadow-[0_1px_2px_rgba(28,25,23,0.04)]">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/10 text-primary">
                  <Icon className="h-4 w-4" />
                </div>
                <h2 className="mt-3.5 text-sm font-semibold">{f.title}</h2>
                <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{f.desc}</p>
              </div>
            );
          })}
        </div>

        <div className="mt-16 rounded-xl border border-border bg-card/80 p-6">
          <h3 className="text-sm font-semibold">Built for factual accuracy and human control</h3>
          <div className="mt-3 grid gap-2 text-xs text-muted-foreground sm:grid-cols-3">
            <div className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-700 dark:text-emerald-400" /> Never fabricates company or candidate facts</div>
            <div className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-700 dark:text-emerald-400" /> Explicit user authorization before every send</div>
            <div className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-700 dark:text-emerald-400" /> Isolated workspaces provisioned by admin</div>
          </div>
        </div>
      </main>
    </div>
  );
}
