"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { AppShell } from "@/components/layout/AppShell";
import { KestrelLoader } from "@/components/ui/KestrelLoader";

export default function AuthenticatedLayout({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading) {
    return <KestrelLoader fullScreen size="lg" label="Opening Kestrel workspace..." />;
  }
  if (!user) return null;

  return <AppShell>{children}</AppShell>;
}
