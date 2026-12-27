"use client";

import { useMemo, useState } from "react";
import { Check, Send, Sparkles, Users } from "lucide-react";
import { Button } from "@/components/ui/primitives";
import { InlineLoader } from "@/components/ui/KestrelLoader";

export interface AlternateContactOption {
  id: string;
  full_name: string;
  role_title: string;
  email: string | null;
  email_verification_status: string;
  is_role_inbox?: boolean;
  is_current?: boolean;
  already_sent?: boolean;
}

function greetingPreview(fullName: string, companyName: string, email: string | null): string {
  const local = email && email.includes("@") ? email.trim().toLowerCase().split("@")[0].split("+")[0] : "";
  if (["careers", "hiring", "jobs", "talent"].includes(local) && companyName.trim()) {
    return `Hi ${companyName.trim()} team,`;
  }
  const cleanParts = (fullName || "").trim().split(/\s+/).filter((p) => !["dr.", "dr", "prof.", "prof"].includes(p.toLowerCase()));
  const first = cleanParts[0] || "";
  return first ? `Hi ${first},` : "Hi there,";
}

export function RecipientPeopleStrip({
  companyName, currentContactId, contacts, isSent, busy, onSwitchContact, onSendMultiple,
}: {
  companyName: string;
  currentContactId: string;
  contacts: AlternateContactOption[];
  isSent: boolean;
  busy: boolean;
  onSwitchContact?: (contactId: string) => void;
  onSendMultiple?: (contactIds: string[], aiPersonalize: boolean) => void;
}) {
  const [multiOpen, setMultiOpen] = useState(false);
  const [aiPersonalize, setAiPersonalize] = useState(false);

  const contactEligibility = useMemo(() => {
    const seenEmails = new Set<string>();
    return contacts.map((ct) => {
      const emailLow = (ct.email || "").trim().toLowerCase();
      if (!emailLow || !emailLow.includes("@") || ct.email_verification_status === "missing") {
        return { ct, eligible: false, reason: "No email" };
      }
      if (ct.already_sent) return { ct, eligible: false, reason: "Sent" };
      if (seenEmails.has(emailLow)) return { ct, eligible: false, reason: `Shares ${emailLow}` };
      seenEmails.add(emailLow);
      return { ct, eligible: true, reason: "" };
    });
  }, [contacts]);

  const defaultSelected = useMemo(() => {
    const verified = contactEligibility.filter((x) => x.eligible && x.ct.email_verification_status === "verified").map((x) => x.ct.id);
    return verified.length > 0 ? verified : contactEligibility.filter((x) => x.eligible).slice(0, 1).map((x) => x.ct.id);
  }, [contactEligibility]);
  const [selectedIds, setSelectedIds] = useState<string[]>(defaultSelected);
  const eligibleCount = defaultSelected.length;

  if (!contacts || contacts.length <= 1) return null;

  const toggleMultiOpen = () => {
    if (!multiOpen) setSelectedIds(defaultSelected);
    setMultiOpen(!multiOpen);
  };
  const togglePerson = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <div className="space-y-2 pt-1">
      <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Company people navigation">
        <span className="mr-0.5 inline-flex items-center gap-1 text-[11px] font-medium text-muted-foreground">
          <Users className="h-3 w-3" /> People ({contacts.length}):
        </span>

        {contacts.map((ct) => {
          const active = ct.id === currentContactId;
          const hasEmail = Boolean(ct.email && ct.email_verification_status !== "missing");
          const dot = ct.already_sent
            ? "bg-emerald-500"
            : !hasEmail
            ? "bg-slate-300 dark:bg-slate-600"
            : ct.email_verification_status === "verified" && !ct.is_role_inbox
            ? "bg-emerald-500"
            : "bg-amber-500";
          return (
            <button
              key={ct.id}
              type="button"
              disabled={busy || (isSent && !onSwitchContact)}
              onClick={() => { if (!isSent && onSwitchContact && ct.id !== currentContactId) onSwitchContact(ct.id); }}
              title={ct.email ? `${ct.full_name} (${ct.role_title}) · ${ct.email}` : `${ct.full_name} (${ct.role_title}) · No email`}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs transition-all ${
                active
                  ? "border-primary bg-primary/10 font-medium text-foreground shadow-sm"
                  : isSent
                  ? "border-border/60 bg-background/60 text-muted-foreground cursor-default"
                  : "border-border/80 bg-background text-muted-foreground hover:border-primary/40 hover:text-foreground"
              }`}
            >
              <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${dot}`} />
              <span className="truncate max-w-[130px]">{ct.full_name}</span>
              <span className="text-[10px] opacity-75 truncate max-w-[115px]">· {ct.role_title}</span>
              {ct.already_sent && <span className="rounded bg-emerald-600/15 px-1 text-[9px] font-semibold text-emerald-700 dark:text-emerald-300">Sent</span>}
              {!hasEmail && !ct.already_sent && <span className="text-[9px] opacity-60">(no email)</span>}
            </button>
          );
        })}

        {onSendMultiple && eligibleCount >= 2 && (
          <button
            type="button"
            disabled={busy}
            onClick={toggleMultiOpen}
            className={`ml-auto inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
              multiOpen ? "border-primary bg-primary text-white" : "border-primary/35 bg-primary/10 text-primary hover:bg-primary/15"
            }`}
          >
            <Users className="h-3 w-3" /> Send to Multiple ({eligibleCount})
          </button>
        )}
      </div>

      {multiOpen && onSendMultiple && (
        <div className="rounded-xl border border-primary/25 bg-background p-3.5 space-y-2.5 shadow-sm">
          <div>
            <p className="text-xs font-semibold text-foreground">Send individualized 1-to-1 emails</p>
            <p className="text-[11px] text-muted-foreground">
              Each checked person receives their own separate email addressed with their name and a unique tracked resume link.
            </p>
          </div>

          <div className="divide-y divide-border/60 rounded-lg border border-border/70">
            {contactEligibility.map(({ ct, eligible, reason }) => {
              const checked = eligible && selectedIds.includes(ct.id);
              return (
                <label
                  key={ct.id}
                  className={`flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs ${
                    eligible ? "cursor-pointer hover:bg-muted/35" : "opacity-55 cursor-not-allowed bg-muted/20"
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={!eligible || busy}
                      onChange={() => togglePerson(ct.id)}
                      className="rounded border-border accent-primary"
                    />
                    <span className="font-medium text-foreground">{ct.full_name}</span>
                    <span className="text-muted-foreground">({ct.role_title})</span>
                    {ct.email && <span className="text-[11px] text-muted-foreground font-mono">· {ct.email}</span>}
                    {ct.email_verification_status === "unverified" && (
                      <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:text-amber-300">
                        Guessed
                      </span>
                    )}
                  </div>
                  <div className="text-[11px]">
                    {eligible ? (
                      <span className="inline-flex items-center gap-1 rounded bg-primary/10 px-1.5 py-0.5 font-medium text-primary">
                        <Check className="h-3 w-3" /> {greetingPreview(ct.full_name, companyName, ct.email)}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">{reason}</span>
                    )}
                  </div>
                </label>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
            <label className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground cursor-pointer hover:text-foreground">
              <input
                type="checkbox"
                checked={aiPersonalize}
                disabled={busy}
                onChange={(e) => setAiPersonalize(e.target.checked)}
                className="rounded border-border accent-primary"
              />
              <Sparkles className="h-3 w-3 text-primary" />
              <span>Also tailor body angle to each person&apos;s role with AI</span>
            </label>

            <div className="flex items-center gap-2">
              <Button variant="ghost" size="sm" onClick={() => setMultiOpen(false)} disabled={busy}>
                Cancel
              </Button>
              <Button
                size="sm"
                disabled={busy || selectedIds.length === 0}
                onClick={() => onSendMultiple(selectedIds, aiPersonalize)}
              >
                {busy ? <InlineLoader /> : <Send className="h-3.5 w-3.5" />}
                Send to {selectedIds.length} {selectedIds.length === 1 ? "Person" : "People"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
