"use client";

import React from "react";
import { cn } from "@/lib/utils";

export function Button({
  className,
  variant = "primary",
  size = "md",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "outline" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
}) {
  const variants = {
    primary: "bg-gradient-to-r from-[#C2572B] to-[#D66F33] text-white hover:brightness-105 shadow-sm dark:from-[#D96B3D] dark:to-[#E3834A]",
    secondary: "bg-muted text-foreground hover:bg-muted/80",
    outline: "border border-border bg-card hover:bg-muted/70 text-foreground",
    ghost: "hover:bg-muted/70 text-muted-foreground hover:text-foreground",
    danger: "bg-red-600 text-white hover:bg-red-700 shadow-sm",
  };
  const sizes = {
    sm: "h-8 px-3 text-xs",
    md: "h-9 px-4 text-sm",
    lg: "h-10 px-5 text-sm",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-all disabled:opacity-50 disabled:pointer-events-none",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    />
  );
}

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-xl border border-border bg-card text-card-foreground shadow-[0_1px_2px_rgba(15,23,42,0.04)]", className)} {...props} />;
}

export function CardHeader({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex flex-col space-y-1 p-5 pb-3", className)} {...props} />;
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-sm font-semibold tracking-tight", className)} {...props} />;
}

export function CardDescription({ className, ...props }: React.HTMLAttributes<HTMLParagraphElement>) {
  return <p className={cn("text-xs text-muted-foreground leading-relaxed", className)} {...props} />;
}

export function CardContent({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5 pt-2", className)} {...props} />;
}

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => (
    <input
      ref={ref}
      className={cn(
        "flex h-9 w-full rounded-lg border border-border bg-background px-3 py-1 text-sm placeholder:text-muted-foreground transition-shadow focus:border-primary/60 focus:outline-none focus:ring-2 focus:ring-primary/20 disabled:opacity-50",
        className
      )}
      {...props}
    />
  )
);
Input.displayName = "Input";

export const Textarea = React.forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  ({ className, ...props }, ref) => (
    <textarea
      ref={ref}
      className={cn(
        "flex min-h-[88px] w-full rounded-lg border border-border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground transition-shadow focus:border-primary/60 focus:outline-none focus:ring-2 focus:ring-primary/20 disabled:opacity-50",
        className
      )}
      {...props}
    />
  )
);
Textarea.displayName = "Textarea";

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: React.ReactNode;
  tone?: "neutral" | "blue" | "green" | "amber" | "red";
  className?: string;
}) {
  const tones = {
    neutral: "bg-muted text-muted-foreground border-border",
    blue: "bg-primary/10 text-primary border-primary/25",
    green: "bg-emerald-700/10 text-emerald-800 dark:text-emerald-300 border-emerald-700/20",
    amber: "bg-amber-600/10 text-amber-800 dark:text-amber-300 border-amber-600/25",
    red: "bg-rose-600/10 text-rose-700 dark:text-rose-300 border-rose-600/25",
  };
  return (
    <span className={cn("inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium", tones[tone], className)}>
      {children}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = (status || "").toUpperCase();
  const tone =
    ["SENT", "APPROVED", "CONNECTED", "PARSED", "VERIFIED", "POSITIVE", "COMPLETED"].includes(s)
      ? "green"
      : ["FAILED", "BOUNCED", "HARD_BOUNCE", "REJECTED", "EXPIRED", "REVOKED", "SUPPRESSED", "OPT_OUT", "NEGATIVE", "CANCELLED", "CANCELLED_BOUNCE"].includes(s)
      ? "red"
      : ["AWAITING_APPROVAL", "MANUAL_REVIEW", "PAUSED", "UNVERIFIED", "AUTO_REPLY", "ROLE_INBOX", "PARTIAL_CONFIG_REQUIRED"].includes(s)
      ? "amber"
      : ["DISCOVERY", "RESEARCH", "CONTACT_IDENTIFICATION", "MATCHING", "EMAIL_GENERATION", "QUALITY_CHECK", "SENDING", "RUNNING"].includes(s)
      ? "blue"
      : "neutral";
  return <Badge tone={tone}>{status.replace(/_/g, " ")}</Badge>;
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-card/50 py-14 px-6 text-center">
      <p className="text-sm font-semibold">{title}</p>
      <p className="mt-1 max-w-md text-xs text-muted-foreground leading-relaxed">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function AlertBanner({
  tone = "amber",
  title,
  message,
}: {
  tone?: "amber" | "red" | "blue" | "green";
  title: string;
  message: string;
}) {
  const styles = {
    amber: "border-amber-500/25 bg-amber-500/10 text-amber-800 dark:text-amber-300",
    red: "border-rose-500/25 bg-rose-500/10 text-rose-800 dark:text-rose-300",
    blue: "border-indigo-500/25 bg-indigo-500/10 text-indigo-800 dark:text-indigo-300",
    green: "border-emerald-500/25 bg-emerald-500/10 text-emerald-800 dark:text-emerald-300",
  };
  return (
    <div className={cn("rounded-xl border px-4 py-3 text-xs", styles[tone])}>
      <p className="font-semibold">{title}</p>
      <p className="mt-0.5 opacity-90 leading-relaxed">{message}</p>
    </div>
  );
}

