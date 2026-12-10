"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api, HealthData } from "@/lib/api";

export type ExplanationMode = "simple" | "technical";
export const ExplanationModeContext = createContext<ExplanationMode>("simple");

export function useExplanationMode(): ExplanationMode {
  return useContext(ExplanationModeContext);
}

const NAV_ITEMS = [
  { href: "/", label: "Start Here", icon: "home" },
  { href: "/company-analysis", label: "Company Guide", icon: "manage_search" },
  { href: "/ai-intelligence", label: "AI Team & Proofs", icon: "hub" },
  { href: "/forecasts", label: "Price Odds", icon: "monitoring" },
  { href: "/portfolio", label: "Paper Practice", icon: "account_balance_wallet" },
  { href: "/shock-lab", label: "Fake-News Test", icon: "science" },
  { href: "/markets", label: "All Stocks", icon: "candlestick_chart" },
  { href: "/news", label: "News Feed", icon: "newspaper" },
];

export function StitchShell({
  title,
  subtitle,
  headerRight,
  children,
}: {
  title: string;
  subtitle: string;
  headerRight?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [health, setHealth] = useState<HealthData | null>(null);
  const [explanationMode, setExplanationMode] = useState<ExplanationMode>("simple");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("sift_explanation_mode");
      if (saved === "simple" || saved === "technical") {
        setExplanationMode(saved);
      }
    } catch {
      // Ignore storage access errors in constrained contexts
    }
  }, []);

  const updateExplanationMode = (mode: ExplanationMode) => {
    setExplanationMode(mode);
    try {
      window.localStorage.setItem("sift_explanation_mode", mode);
    } catch {
      // Ignore storage errors
    }
  };

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, [pathname]);

  const isNavActive = (href: string) => {
    if (href.includes("#")) return false;
    if (href === "/") return pathname === "/";
    return pathname === href || pathname.startsWith(href + "/");
  };

  return (
    <div className="min-h-screen w-full bg-surface p-3 md:p-5">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-button focus:bg-primary focus:px-4 focus:py-2 focus:text-label-lg focus:text-on-primary"
      >
        Skip to main content
      </a>

      <div className="min-h-[calc(100vh-2.5rem)] w-full rounded-container bg-surface-dark border border-divider p-3 md:p-5 flex flex-col lg:flex-row gap-4 md:gap-5">
        {/* Left Monochrome Sidebar */}
        <aside className="hidden lg:flex lg:w-60 shrink-0 flex-col justify-between rounded-card bg-surface-secondary border border-divider p-4">
          <div className="flex flex-col gap-6">
            {/* Brand Mark */}
            <Link
              href="/"
              className="flex items-center gap-3 px-3 py-2 rounded-button bg-surface-charcoal border border-divider"
            >
              <span className="w-8 h-8 rounded-label bg-primary text-on-primary flex items-center justify-center font-display text-title-sm font-bold">
                S
              </span>
              <div className="flex flex-col">
                <span className="font-display text-title-md text-pure-white tracking-tight">
                  SIFT
                </span>
                <span className="font-mono text-mono-sm text-text-secondary">
                  INDIA • NSE/BSE
                </span>
              </div>
            </Link>

            {/* Navigation */}
            <nav aria-label="Primary" className="flex flex-col gap-1.5">
              {NAV_ITEMS.map((item) => {
                const active = isNavActive(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={
                      active
                        ? "flex items-center gap-3 px-3.5 py-2.5 rounded-button bg-surface-raised text-on-surface-raised font-label text-label-lg shadow-sm"
                        : "flex items-center gap-3 px-3.5 py-2.5 rounded-button text-text-secondary hover:bg-surface-charcoal hover:text-pure-white transition-colors font-label text-label-lg"
                    }
                  >
                    <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                      {item.icon}
                    </span>
                    <span>{item.label}</span>
                  </Link>
                );
              })}

              <button
                type="button"
                onClick={() => setSettingsOpen(true)}
                className="flex items-center gap-3 px-3.5 py-2.5 rounded-button text-text-secondary hover:bg-surface-charcoal hover:text-pure-white transition-colors font-label text-label-lg text-left"
              >
                <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                  tune
                </span>
                <span>Settings</span>
              </button>
            </nav>
          </div>

          {/* Bottom User & System Status */}
          <div className="flex flex-col gap-3 pt-4 border-t border-divider">
            <div className="rounded-widget bg-surface-charcoal border border-divider p-2 flex flex-col gap-1.5">
              <span className="font-mono text-mono-sm text-text-secondary px-1">
                EXPLANATION MODE
              </span>
              <div className="grid grid-cols-2 gap-1" role="group" aria-label="Explanation mode">
                {(["simple", "technical"] as const).map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    aria-pressed={explanationMode === mode}
                    onClick={() => updateExplanationMode(mode)}
                    className={
                      explanationMode === mode
                        ? "px-2.5 py-1.5 rounded-label bg-surface-raised text-on-surface-raised font-label text-label-sm capitalize"
                        : "px-2.5 py-1.5 rounded-label text-text-secondary hover:text-pure-white font-label text-label-sm capitalize"
                    }
                  >
                    {mode}
                  </button>
                ))}
              </div>
            </div>

            <div className="rounded-widget bg-surface-charcoal border border-divider p-3 flex items-center gap-3">
              <div className="w-9 h-9 rounded-full bg-surface-raised text-on-surface-raised flex items-center justify-center font-display text-title-sm font-bold shrink-0">
                AV
              </div>
              <div className="min-w-0">
                <p className="font-label text-label-lg text-pure-white truncate">SIFT Desk</p>
                <p className="font-mono text-mono-sm text-text-secondary truncate">
                  {health?.llm.configured
                    ? `${health.llm.provider.toUpperCase()} READY`
                    : "DETERMINISTIC MODE"}
                </p>
              </div>
            </div>
            <p className="font-mono text-mono-sm text-text-secondary px-1">
              {health?.dataset_loaded
                ? health.fixture_count > 0
                  ? "Synthetic Test Fixtures"
                  : "Dataset Loaded"
                : "No Dataset Loaded"}
            </p>
          </div>
        </aside>

        {/* Main Workspace */}
        <div className="flex-1 flex flex-col gap-4 md:gap-5 min-w-0">
          {/* Top Header */}
          <header className="rounded-card bg-surface-secondary border border-divider px-4 py-3 md:px-6 md:py-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setDrawerOpen(true)}
                aria-label="Open navigation"
                className="lg:hidden inline-flex items-center justify-center w-10 h-10 rounded-full bg-surface-charcoal text-pure-white border border-divider"
              >
                <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                  menu
                </span>
              </button>
              <div>
                <h1 className="font-headline text-headline-md md:text-headline-lg text-pure-white">
                  {title}
                </h1>
                <p className="font-mono text-mono-sm text-text-secondary">{subtitle}</p>
              </div>
            </div>

            {headerRight && (
              <div className="flex items-center gap-3 flex-wrap justify-end">{headerRight}</div>
            )}
          </header>

          <main id="main-content" className="flex flex-col gap-4 md:gap-5">
            <ExplanationModeContext.Provider value={explanationMode}>
              {children}
            </ExplanationModeContext.Provider>
            <footer
              aria-label="Research and Risk Disclosure"
              className="mt-2 rounded-card bg-surface-secondary border border-divider px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-body-sm text-text-secondary"
            >
              <span>
                Educational &amp; research desk only — not investment advice. Paper trading only; no brokerage links or guaranteed returns.
              </span>
              <span className="font-mono text-mono-sm text-pure-white">
                PAPER DESK • RISK DISCLOSED
              </span>
            </footer>
          </main>
        </div>
      </div>

      {/* Mobile Navigation Drawer */}
      {drawerOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="mobile-drawer-title"
          className="fixed inset-0 z-50 flex lg:hidden"
        >
          <div
            className="fixed inset-0 bg-surface/80"
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 w-72 min-h-screen rounded-r-container bg-surface-secondary text-on-surface-secondary border-r border-divider p-6 flex flex-col justify-between">
            <div>
              <header className="flex items-center justify-between pb-6 border-b border-divider">
                <h2 id="mobile-drawer-title" className="font-headline text-title-md text-pure-white">
                  SIFT
                </h2>
                <button
                  type="button"
                  onClick={() => setDrawerOpen(false)}
                  aria-label="Close navigation"
                  className="inline-flex items-center justify-center w-9 h-9 rounded-full bg-surface-charcoal text-pure-white"
                >
                  <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                    close
                  </span>
                </button>
              </header>
              <nav aria-label="Mobile Navigation" className="py-4 flex flex-col gap-2">
                {NAV_ITEMS.map((item) => {
                  const active = isNavActive(item.href);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setDrawerOpen(false)}
                      className={
                        active
                          ? "px-4 py-2.5 rounded-button bg-surface-raised text-on-surface-raised font-label text-label-lg"
                          : "px-4 py-2.5 rounded-button text-text-secondary hover:bg-surface-charcoal hover:text-pure-white font-label text-label-lg"
                      }
                    >
                      {item.label}
                    </Link>
                  );
                })}
              </nav>
            </div>
          </div>
        </div>
      )}

      {/* Settings Modal */}
      {settingsOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="settings-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-surface/80 p-4"
        >
          <div className="rounded-container bg-surface-charcoal text-on-surface-charcoal border border-border p-6 max-w-md w-full shadow-2xl">
            <header className="flex items-start justify-between gap-4 pb-4 border-b border-divider">
              <div>
                <h2 id="settings-title" className="font-headline text-title-md text-pure-white">
                  SIFT Preferences
                </h2>
                <p className="font-body text-body-sm text-text-secondary mt-1">
                  Indian exchange defaults &amp; provider status.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSettingsOpen(false)}
                aria-label="Close dialog"
                className="inline-flex items-center justify-center w-9 h-9 rounded-full bg-surface-dark text-pure-white"
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  close
                </span>
              </button>
            </header>
            <div className="py-5 flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-pure-white">Default Exchange</span>
                <span className="font-mono text-mono-sm px-3 py-1 rounded-label bg-surface-dark border border-divider">
                  NSE / BSE
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-pure-white">Number Format</span>
                <span className="font-mono text-mono-sm px-3 py-1 rounded-label bg-surface-dark border border-divider">
                  INR (₹ / Lakhs / Cr)
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-pure-white">Timezone</span>
                <span className="font-mono text-mono-sm px-3 py-1 rounded-label bg-surface-dark border border-divider">
                  Asia/Kolkata (IST)
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="font-body text-body-md text-pure-white">AI Provider</span>
                <span className="font-mono text-mono-sm px-3 py-1 rounded-label bg-surface-dark border border-divider">
                  {health?.llm.configured
                    ? `${health.llm.provider} (${health.llm.model})`
                    : "Unconfigured (Deterministic)"}
                </span>
              </div>
            </div>
            <footer className="pt-4 border-t border-divider flex justify-end">
              <button
                type="button"
                onClick={() => setSettingsOpen(false)}
                className="px-4 py-2 rounded-button bg-primary text-on-primary font-label text-label-lg"
              >
                Done
              </button>
            </footer>
          </div>
        </div>
      )}
    </div>
  );
}
