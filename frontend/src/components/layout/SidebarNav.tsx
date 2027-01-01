"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3, Building2, CheckSquare, Compass, FileText, Inbox, LayoutDashboard,
  LogOut, Mail, PenSquare, Rocket, Send, Settings, Shield,
} from "lucide-react";
import type { User } from "@/lib/types";
import { cn } from "@/lib/utils";

const NAV_GROUPS = [
  {
    label: "Workspace",
    items: [
      { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
      { href: "/campaigns", label: "Campaigns", icon: Rocket },
      { href: "/leads", label: "Lead Explorer", icon: Building2 },
      { href: "/review", label: "Email Review", icon: CheckSquare },
    ],
  },
  {
    label: "Outreach",
    items: [
      { href: "/sent", label: "Sent & Follow-ups", icon: Send },
      { href: "/replies", label: "Replies", icon: Inbox },
      { href: "/analytics", label: "Analytics", icon: BarChart3 },
    ],
  },
  {
    label: "Setup",
    items: [
      { href: "/resumes", label: "Resumes", icon: FileText },
      { href: "/integrations", label: "Email Accounts", icon: Mail },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export function SidebarNav({
  user,
  onNavigate,
  onLogout,
}: {
  user: User | null;
  onNavigate?: () => void;
  onLogout: () => void;
}) {
  const pathname = usePathname();
  return (
    <>
      <div className="flex h-14 items-center gap-2.5 border-b border-border/70 px-4">
        <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-[#C2572B] to-[#E3834A] text-white shadow-sm">
          <Compass className="h-3.5 w-3.5" />
        </div>
        <div className="min-w-0">
          <div className="text-sm font-semibold tracking-tight leading-none">Kestrel</div>
          <div className="mt-0.5 truncate text-[11px] text-muted-foreground">{user?.workspace_name}</div>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/75">
              {group.label}
            </div>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={onNavigate}
                    className={cn(
                      "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors",
                      active ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted/80 hover:text-foreground"
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    {item.label}
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
        {user?.role === "super_admin" && (
          <div>
            <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/75">Platform</div>
            <div className="space-y-0.5">
              <Link
                href="/compose"
                onClick={onNavigate}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors",
                  pathname.startsWith("/compose") ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted/80 hover:text-foreground"
                )}
              >
                <PenSquare className="h-4 w-4 shrink-0" />
                Compose Email
              </Link>
              <Link
                href="/admin"
                onClick={onNavigate}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors",
                  pathname.startsWith("/admin") ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted/80 hover:text-foreground"
                )}
              >
                <Shield className="h-4 w-4 shrink-0" />
                Admin Console
              </Link>
            </div>
          </div>
        )}
      </nav>

      <div className="border-t border-border/70 p-3">
        <div className="flex items-center justify-between rounded-lg bg-muted/50 px-2.5 py-2">
          <div className="min-w-0">
            <div className="truncate text-xs font-medium">{user?.full_name}</div>
            <div className="truncate text-[11px] text-muted-foreground">{user?.email}</div>
          </div>
          <button
            type="button"
            onClick={onLogout}
            aria-label="Sign out"
            title="Sign out"
            className="rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-background hover:text-rose-500"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </>
  );
}
