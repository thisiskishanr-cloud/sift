"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Search } from "lucide-react";
import { api, type CompanySummary } from "@/lib/api";
import { getDisplayCompanyName } from "@/lib/companyData";
import { SiftLogo } from "@/components/SiftLogo";

export function TopBar({
  searchValue,
  onSearchChange,
}: {
  searchValue?: string;
  onSearchChange?: (value: string) => void;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const [localQuery, setLocalQuery] = useState(searchValue ?? "");
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [focused, setFocused] = useState(false);

  useEffect(() => {
    if (searchValue !== undefined) {
      setLocalQuery(searchValue);
    }
  }, [searchValue]);

  useEffect(() => {
    let active = true;
    api
      .companies()
      .then((res) => {
        if (active) setCompanies(res.companies || []);
      })
      .catch(() => {
        // Non-blocking search autocomplete
      });
    return () => {
      active = false;
    };
  }, []);

  const query = searchValue !== undefined ? searchValue : localQuery;
  const trimmed = query.trim().toLowerCase();
  const suggestions = trimmed
    ? companies
        .filter((c) => {
          const name = getDisplayCompanyName(c.company_id).toLowerCase();
          return (
            c.company_id.toLowerCase().includes(trimmed) ||
            c.code.toLowerCase().includes(trimmed) ||
            name.includes(trimmed)
          );
        })
        .slice(0, 6)
    : [];

  const handleInput = (val: string) => {
    if (onSearchChange) {
      onSearchChange(val);
    } else {
      setLocalQuery(val);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!trimmed) return;
    const match = suggestions[0];
    const target = match
      ? match.company_id
      : trimmed.toUpperCase().replace(/\.(NS|BO)$/i, "");
    setFocused(false);
    router.push(`/company/${encodeURIComponent(target)}`);
  };

  return (
    <header className="sticky top-0 z-30 border-b border-divider bg-surface/95 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1320px] items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link
          href="/"
          className="flex shrink-0 items-center gap-2.5 text-pure-white hover:opacity-90 transition-opacity"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-surface-highlight p-1.5 text-on-surface-highlight">
            <SiftLogo className="h-full w-full" />
          </span>
          <span className="font-headline text-base font-bold tracking-tight">SIFT</span>
        </Link>

        <div role="search" className="relative flex-1 max-w-md">
          <form onSubmit={handleSubmit}>
            <label htmlFor="topbar-company-search" className="sr-only">
              Search company name or NSE symbol
            </label>
            <div className="relative flex items-center">
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute left-3 h-4 w-4 text-text-secondary"
              />
              <input
                id="topbar-company-search"
                type="search"
                value={query}
                onChange={(e) => handleInput(e.target.value)}
                onFocus={() => setFocused(true)}
                onBlur={() => {
                  setTimeout(() => setFocused(false), 150);
                }}
                placeholder="Search any company (e.g. RELIANCE, TCS)..."
                className="w-full rounded-xl border border-divider bg-surface-dark py-2 pl-9 pr-3 text-sm text-pure-white placeholder:text-text-secondary focus:border-pure-white focus:outline-none"
              />
            </div>
          </form>

          {focused && suggestions.length > 0 && (
            <ul
              role="listbox"
              aria-label="Matching companies"
              className="absolute left-0 right-0 top-full z-40 mt-1.5 overflow-hidden rounded-2xl border border-divider bg-surface-dark shadow-xl"
            >
              {suggestions.map((c) => (
                <li key={c.company_id}>
                  <button
                    type="button"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      setFocused(false);
                      router.push(`/company/${encodeURIComponent(c.company_id)}`);
                    }}
                    className="flex w-full items-center justify-between px-4 py-2.5 text-left text-sm text-pure-white hover:bg-surface-charcoal transition-colors"
                  >
                    <span className="font-medium">{getDisplayCompanyName(c.company_id)}</span>
                    <span className="font-mono text-xs text-text-secondary">{c.company_id}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <nav aria-label="Primary">
          <Link
            href="/practice"
            className={`inline-flex shrink-0 items-center rounded-xl px-3.5 py-2 text-sm font-medium transition-colors ${
              pathname === "/practice"
                ? "bg-surface-highlight text-on-surface-highlight"
                : "border border-divider bg-surface-dark text-pure-white hover:bg-surface-charcoal"
            }`}
          >
            My practice
          </Link>
        </nav>
      </div>
    </header>
  );
}

export function PageFooter() {
  return (
    <footer className="mt-16 border-t border-divider/60 py-6">
      <div className="mx-auto flex max-w-[1320px] flex-wrap items-center justify-between gap-2 px-4 text-xs text-text-secondary sm:px-6">
        <span>Educational &amp; fake-money practice only · Not investment advice</span>
        <span>Indian stock data via Yahoo Finance (yfinance)</span>
      </div>
    </footer>
  );
}
