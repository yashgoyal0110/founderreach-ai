"use client";

import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Check, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export interface SelectOption {
  value: string;
  label: string;
  badge?: string | number;
  disabled?: boolean;
}

export interface CustomSelectProps {
  value: string;
  onChange: (value: string) => void;
  options: SelectOption[];
  placeholder?: string;
  ariaLabel?: string;
  disabled?: boolean;
  size?: "xs" | "sm" | "md";
  variant?: "default" | "pill" | "segmented";
  align?: "left" | "right";
  activeHighlight?: boolean;
  className?: string;
}

export function CustomSelect({
  value,
  onChange,
  options,
  placeholder = "Select...",
  ariaLabel,
  disabled = false,
  size = "md",
  variant = "default",
  align = "left",
  activeHighlight = false,
  className,
}: CustomSelectProps) {
  const [open, setOpen] = useState(false);
  const [focusIdx, setFocusIdx] = useState(-1);
  const [coords, setCoords] = useState<{ top: number; left: number; minWidth: number }>({ top: 0, left: 0, minWidth: 160 });
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  const selected = options.find((o) => o.value === value) || null;

  const updatePosition = useCallback(() => {
    const el = triggerRef.current;
    if (!el || typeof window === "undefined") return;
    const rect = el.getBoundingClientRect();
    const minWidth = Math.max(rect.width, 168);
    const estHeight = Math.min(options.length * 36 + 12, 280);
    const spaceBelow = window.innerHeight - rect.bottom;
    const top = spaceBelow < estHeight && rect.top > estHeight ? Math.max(8, rect.top - estHeight - 6) : rect.bottom + 6;
    const rawLeft = align === "right" ? rect.right - minWidth : rect.left;
    const left = Math.max(8, Math.min(rawLeft, Math.max(8, window.innerWidth - minWidth - 8)));
    setCoords({ top, left, minWidth });
  }, [align, options.length]);

  useLayoutEffect(() => {
    if (!open) return;
    updatePosition();
    const curIdx = options.findIndex((o) => o.value === value && !o.disabled);
    setFocusIdx(curIdx >= 0 ? curIdx : options.findIndex((o) => !o.disabled));
  }, [open, options, updatePosition, value]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (triggerRef.current?.contains(target) || menuRef.current?.contains(target)) return;
      setOpen(false);
    };
    const onScrollOrResize = () => updatePosition();
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("resize", onScrollOrResize);
    window.addEventListener("scroll", onScrollOrResize, true);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("resize", onScrollOrResize);
      window.removeEventListener("scroll", onScrollOrResize, true);
    };
  }, [open, updatePosition]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (disabled) return;
    if (e.key === "Escape") {
      setOpen(false);
      triggerRef.current?.focus();
      return;
    }
    if (!open && (e.key === "Enter" || e.key === " " || e.key === "ArrowDown")) {
      e.preventDefault();
      setOpen(true);
      return;
    }
    if (!open) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setFocusIdx((cur) => {
        for (let i = 1; i <= options.length; i++) {
          const idx = (cur + i) % options.length;
          if (!options[idx].disabled) return idx;
        }
        return cur;
      });
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setFocusIdx((cur) => {
        for (let i = 1; i <= options.length; i++) {
          const idx = (cur - i + options.length) % options.length;
          if (!options[idx].disabled) return idx;
        }
        return cur;
      });
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      const opt = options[focusIdx];
      if (opt && !opt.disabled) {
        onChange(opt.value);
        setOpen(false);
        triggerRef.current?.focus();
      }
    }
  };

  const sizeStyles = {
    xs: "h-[26px] px-2 text-[11px] gap-1 rounded-md",
    sm: "h-8 px-2.5 text-xs gap-1.5 rounded-lg",
    md: "h-9 px-3 text-sm gap-2 rounded-lg",
  }[size];

  const variantStyles =
    variant === "pill"
      ? activeHighlight
        ? "border border-primary/30 bg-primary/10 text-primary font-medium hover:bg-primary/15"
        : "border border-border/70 bg-muted/35 text-muted-foreground font-medium hover:text-foreground hover:border-border"
      : variant === "segmented"
      ? activeHighlight
        ? "bg-background text-foreground font-medium shadow-sm"
        : "bg-transparent text-muted-foreground font-medium hover:text-foreground"
      : "w-full border border-border bg-background text-foreground shadow-[0_1px_2px_rgba(15,23,42,0.03)] hover:border-primary/45 focus:border-primary/60 focus:ring-2 focus:ring-primary/20";

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => !disabled && setOpen((o) => !o)}
        onKeyDown={handleKeyDown}
        className={cn(
          "inline-flex items-center justify-between transition-all focus:outline-none disabled:opacity-50 disabled:pointer-events-none",
          sizeStyles,
          variantStyles,
          open && variant === "default" && "border-primary/60 ring-2 ring-primary/20",
          className,
        )}
      >
        <span className="inline-flex items-center gap-1.5 truncate">
          <span className={cn("truncate", !selected && "text-muted-foreground")}>
            {selected ? selected.label : placeholder}
          </span>
          {selected?.badge !== undefined && (
            <span className={cn("text-[10px] tabular-nums", activeHighlight ? "font-semibold text-primary" : "opacity-75")}>
              {selected.badge}
            </span>
          )}
        </span>
        <ChevronDown className={cn("h-3.5 w-3.5 shrink-0 opacity-65 transition-transform duration-150", open && "rotate-180")} />
      </button>

      {open &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            ref={menuRef}
            role="listbox"
            aria-label={ariaLabel || placeholder}
            onKeyDown={handleKeyDown}
            style={{ position: "fixed", top: coords.top, left: coords.left, minWidth: coords.minWidth }}
            className="z-[100] max-h-64 overflow-y-auto rounded-xl border border-border bg-card p-1 text-card-foreground shadow-xl ring-1 ring-black/5 dark:ring-white/10"
          >
            {options.map((opt, idx) => {
              const isSelected = opt.value === value;
              const isFocused = idx === focusIdx;
              return (
                <button
                  key={opt.value}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  disabled={opt.disabled}
                  onMouseEnter={() => !opt.disabled && setFocusIdx(idx)}
                  onClick={() => {
                    if (opt.disabled) return;
                    onChange(opt.value);
                    setOpen(false);
                    triggerRef.current?.focus();
                  }}
                  className={cn(
                    "flex w-full items-center justify-between gap-2.5 rounded-lg px-2.5 py-1.5 text-left text-xs transition-colors disabled:opacity-45 disabled:pointer-events-none",
                    isSelected
                      ? "bg-primary/10 font-medium text-primary"
                      : isFocused
                      ? "bg-muted/80 text-foreground"
                      : "text-foreground/90 hover:bg-muted/70",
                  )}
                >
                  <span className="truncate">{opt.label}</span>
                  <span className="inline-flex shrink-0 items-center gap-1.5">
                    {opt.badge !== undefined && (
                      <span className="text-[10px] tabular-nums text-muted-foreground">{opt.badge}</span>
                    )}
                    {isSelected && <Check className="h-3.5 w-3.5 text-primary" />}
                  </span>
                </button>
              );
            })}
          </div>,
          document.body,
        )}
    </>
  );
}
