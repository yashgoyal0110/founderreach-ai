"use client";

import { cn } from "@/lib/utils";

/**
 * Kestrel's signature kinetic orbital loader used consistently across the app.
 */
export function KestrelLoader({
  label = "Loading workspace...",
  size = "md",
  fullScreen = false,
  className,
}: {
  label?: string;
  size?: "sm" | "md" | "lg";
  fullScreen?: boolean;
  className?: string;
}) {
  const dims = size === "sm" ? "h-7 w-7" : size === "lg" ? "h-14 w-14" : "h-10 w-10";

  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "flex flex-col items-center justify-center gap-3 text-center",
        fullScreen ? "min-h-screen w-full" : "py-14",
        className
      )}
    >
      <div className={cn("relative flex items-center justify-center", dims)}>
        {/* Ambient breathing halo */}
        <span className="absolute inset-0 rounded-full bg-primary/15 animate-ping [animation-duration:1.8s]" />
        {/* Outer kinetic terracotta orbital arc */}
        <svg className="h-full w-full animate-spin [animation-duration:1.1s]" viewBox="0 0 48 48" fill="none">
          <circle cx="24" cy="24" r="20" stroke="currentColor" strokeOpacity="0.14" strokeWidth="3" />
          <path
            d="M24 4 A20 20 0 0 1 44 24"
            stroke="url(#kestrelGrad)"
            strokeWidth="3.2"
            strokeLinecap="round"
          />
          <defs>
            <linearGradient id="kestrelGrad" x1="24" y1="4" x2="44" y2="24" gradientUnits="userSpaceOnUse">
              <stop stopColor="#C2572B" />
              <stop offset="1" stopColor="#E3834A" />
            </linearGradient>
          </defs>
        </svg>
        {/* Counter-rotating inner compass ring */}
        <svg
          className="absolute h-[62%] w-[62%] animate-spin [animation-direction:reverse] [animation-duration:1.6s]"
          viewBox="0 0 32 32"
          fill="none"
        >
          <path
            d="M16 4 A12 12 0 0 0 4 16"
            stroke="hsl(var(--primary))"
            strokeOpacity="0.65"
            strokeWidth="2.5"
            strokeLinecap="round"
          />
        </svg>
        {/* Center beacon */}
        <span className="absolute h-2 w-2 rounded-full bg-primary shadow-[0_0_8px_rgba(194,87,43,0.7)]" />
      </div>
      {label && <p className="text-xs font-medium tracking-wide text-muted-foreground">{label}</p>}
    </div>
  );
}

export function InlineLoader({ className }: { className?: string }) {
  return (
    <svg
      className={cn("h-3.5 w-3.5 animate-spin [animation-duration:0.85s]", className)}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.22" strokeWidth="2.8" />
      <path d="M12 3 A9 9 0 0 1 21 12" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" />
    </svg>
  );
}
