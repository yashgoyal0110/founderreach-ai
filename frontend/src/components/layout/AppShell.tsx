"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Menu, Moon, Sun, X } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { useTheme } from "@/lib/theme-context";
import { SidebarNav } from "@/components/layout/SidebarNav";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [confirmSignOut, setConfirmSignOut] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  const requestLogout = () => {
    setMobileOpen(false);
    setConfirmSignOut(true);
  };

  const confirmLogout = async () => {
    setSigningOut(true);
    try {
      await logout();
      setConfirmSignOut(false);
      router.push("/login");
    } finally {
      setSigningOut(false);
    }
  };

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-border/80 bg-card/90 backdrop-blur md:flex">
        <SidebarNav user={user} onLogout={requestLogout} />
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="fixed inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 flex w-64 flex-col bg-card border-r border-border shadow-xl">
            <button onClick={() => setMobileOpen(false)} className="absolute right-3 top-3.5 rounded-md p-1 text-muted-foreground">
              <X className="h-4 w-4" />
            </button>
            <SidebarNav user={user} onNavigate={() => setMobileOpen(false)} onLogout={requestLogout} />
          </aside>
        </div>
      )}

      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-border/70 bg-background/85 backdrop-blur px-4 md:px-8">
          <div className="flex items-center gap-3">
            <button onClick={() => setMobileOpen(true)} className="rounded-md p-1.5 text-muted-foreground hover:bg-muted md:hidden" aria-label="Menu">
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-xs font-medium text-muted-foreground">{user?.workspace_name}</span>
          </div>
          <button
            onClick={toggleTheme}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
            aria-label="Toggle theme"
          >
            {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            <span>{theme === "dark" ? "Light" : "Dark"}</span>
          </button>
        </header>
        <main className="flex-1 px-4 py-6 md:px-8 md:py-7 max-w-6xl w-full mx-auto">{children}</main>
      </div>

      <ConfirmDialog
        open={confirmSignOut}
        title="Sign out of Kestrel?"
        description={`You will be signed out of ${user?.email || "your account"} on this browser. Your running campaigns and drafts will remain intact.`}
        confirmLabel={signingOut ? "Signing out..." : "Sign out"}
        cancelLabel="Stay signed in"
        tone="danger"
        busy={signingOut}
        onConfirm={confirmLogout}
        onCancel={() => setConfirmSignOut(false)}
      />
    </div>
  );
}
