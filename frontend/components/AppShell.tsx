"use client";

import React, { createContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Asterisk,
  Bell,
  Bot,
  BriefcaseBusiness,
  FileCheck2,
  FlaskConical,
  LayoutDashboard,
  Menu,
  Search,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";
import { api, HealthData } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/research", label: "Research", icon: Search },
  { href: "/debate", label: "AI Agents", icon: Bot },
  { href: "/evidence", label: "Evidence", icon: FileCheck2 },
  { href: "/forecasts", label: "Forecasts", icon: TrendingUp },
  { href: "/portfolio", label: "Portfolio", icon: BriefcaseBusiness },
  { href: "/threats", label: "Threat Monitor", icon: ShieldAlert },
];

export type ExplanationMode = "simple" | "technical";
export const ExplanationModeContext = createContext<ExplanationMode>("simple");

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [health, setHealth] = useState<HealthData | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [explanationMode, setExplanationMode] = useState<ExplanationMode>("simple");

  useEffect(() => {
    let active = true;
    setHealthError(null);
    api.health()
      .then((result) => {
        if (active) setHealth(result);
      })
      .catch((error: unknown) => {
        if (!active) return;
        setHealth(null);
        setHealthError(
          error instanceof Error ? error.message : "The backend health check failed."
        );
      });
    return () => {
      active = false;
    };
  }, [pathname]);

  const navContent = (
    <nav aria-label="Primary navigation" className="flex flex-col gap-1.5 rounded-2xl border border-[#8EB69B]/20 bg-[#0B2B26]/95 p-2 sm:grid sm:grid-cols-2 xl:flex xl:flex-row xl:items-center xl:gap-1 xl:rounded-full xl:p-1.5">
      {NAV_ITEMS.map((item) => {
        const active = pathname === item.href;
        const Icon = item.icon;
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={() => setMobileOpen(false)}
            aria-current={active ? "page" : undefined}
            className={`inline-flex items-center gap-2 rounded-full px-3 py-2 text-sm font-medium transition-colors duration-150 ${
              active
                ? "bg-[#DAF1DE] text-[#051F20]"
                : "text-[#8EB69B] hover:bg-[#235347]/60 hover:text-[#DAF1DE]"
            }`}
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );

  return (
    <ExplanationModeContext.Provider value={explanationMode}>
    <div className="min-h-screen text-[#DAF1DE]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-[#DAF1DE] focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-[#051F20]"
      >
        Skip to main content
      </a>

      <header className="sticky top-0 z-30 border-b border-[#8EB69B]/15 bg-[#051F20]/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3.5 sm:px-7">
          <Link
            href="/"
            aria-label={`SIFT${health ? `, backend ${health.status}` : ""}`}
            className="flex shrink-0 items-center gap-2 rounded-full pr-2"
          >
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-[#8EB69B]/30 bg-[#235347] text-[#DAF1DE]">
              <Asterisk className="h-5 w-5" aria-hidden="true" />
            </span>
            <span className="text-lg font-bold tracking-tight">SIFT</span>
          </Link>

          <div className="hidden min-w-0 flex-1 justify-center px-2 xl:flex">
            {navContent}
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <div role="group" aria-label="Explanation mode" className="inline-flex rounded-full border border-[#8EB69B]/20 bg-[#163832]/80 p-1">
              {(["simple", "technical"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  aria-pressed={explanationMode === mode}
                  onClick={() => setExplanationMode(mode)}
                  className={`rounded-full px-2.5 py-1.5 text-xs capitalize transition-colors ${
                    explanationMode === mode
                      ? "bg-[#DAF1DE] font-semibold text-[#051F20]"
                      : "text-[#8EB69B] hover:text-[#DAF1DE]"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
            <Link
              href="/research"
              aria-label="Quick search"
              className="hidden h-10 w-10 items-center justify-center rounded-full border border-[#8EB69B]/20 bg-[#163832]/80 text-[#8EB69B] transition-colors hover:border-[#8EB69B]/50 hover:text-[#DAF1DE] sm:inline-flex"
            >
              <Search className="h-5 w-5" aria-hidden="true" />
            </Link>
            <Link
              href="/threats"
              aria-label="Notifications and threat monitor"
              className="relative hidden h-10 w-10 items-center justify-center rounded-full border border-[#8EB69B]/20 bg-[#163832]/80 text-[#8EB69B] transition-colors hover:border-[#8EB69B]/50 hover:text-[#DAF1DE] sm:inline-flex"
            >
              <Bell className="h-5 w-5" aria-hidden="true" />
              {health && !health.database_connected && (
                <span
                  className="absolute right-2 top-2 h-2 w-2 rounded-full bg-[#FBBF24]"
                  aria-label="Backend needs attention"
                />
              )}
            </Link>
            <span
              aria-label="SIFT workspace"
              className="hidden h-10 w-10 items-center justify-center rounded-full border border-[#8EB69B]/30 bg-[#235347] text-sm font-semibold text-[#DAF1DE] sm:inline-flex"
            >
              SF
            </span>
            <button
              type="button"
              aria-label={mobileOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen((open) => !open)}
              className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-[#8EB69B]/25 bg-[#163832] text-[#DAF1DE] xl:hidden"
            >
              {mobileOpen ? (
                <X className="h-5 w-5" aria-hidden="true" />
              ) : (
                <Menu className="h-5 w-5" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>

        {healthError && (
          <p
            role="alert"
            className="border-t border-[#F87171]/25 bg-[#F87171]/10 px-4 py-2 text-center text-xs text-[#F87171]"
          >
            Backend health unavailable: {healthError}
          </p>
        )}

        {mobileOpen && (
          <div className="px-4 pb-4 xl:hidden">
            {navContent}
            <Link
              href="/shock-lab"
              onClick={() => setMobileOpen(false)}
              className="mt-2 inline-flex w-full items-center gap-2 rounded-full px-3 py-2 text-sm font-medium text-[#8EB69B] hover:bg-[#235347]/60 hover:text-[#DAF1DE]"
            >
              <FlaskConical className="h-4 w-4" aria-hidden="true" />
              Market Shock Lab
            </Link>
          </div>
        )}
      </header>

      <main
        id="main-content"
        className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-7"
      >
        <svg key={`filter-${pathname}`} aria-hidden="true" className="pointer-events-none absolute h-0 w-0" focusable="false">
          <defs>
            <filter id="sift-liquid-warp" x="-4%" y="-4%" width="108%" height="108%">
              <feTurbulence
                type="fractalNoise"
                baseFrequency="0.012 0.045"
                numOctaves="2"
                seed="8"
                result="water"
              >
                <animate
                  attributeName="baseFrequency"
                  dur="720ms"
                  values="0.012 0.045;0.025 0.08;0.012 0.045"
                  fill="freeze"
                />
              </feTurbulence>
              <feDisplacementMap in="SourceGraphic" in2="water" scale="20" xChannelSelector="R" yChannelSelector="G">
                <animate attributeName="scale" from="18" to="0" dur="720ms" fill="freeze" />
              </feDisplacementMap>
            </filter>
          </defs>
        </svg>
        <div key={pathname} className="route-surface">
          {children}
        </div>
      </main>
    </div>
    </ExplanationModeContext.Provider>
  );
}
