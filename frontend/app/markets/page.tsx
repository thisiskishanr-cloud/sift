"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  api,
  CompanySummary,
  IndianInstrument,
  MarketOverviewData,
} from "@/lib/api";
import { StitchShell } from "@/components/StitchShell";

function MarketsContent() {
  const searchParams = useSearchParams();
  const initialQuery = searchParams.get("search") || "";

  const [search, setSearch] = useState(initialQuery);
  const [exchangeFilter, setExchangeFilter] = useState<"ALL" | "NSE" | "BSE">("ALL");
  const [moverTab, setMoverTab] = useState<"gainers" | "losers" | "active">("gainers");
  const [sortAsc, setSortAsc] = useState(true);

  const [overview, setOverview] = useState<MarketOverviewData | null>(null);
  const [instruments, setInstruments] = useState<IndianInstrument[]>([]);
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const [ov, inst, comp] = await Promise.all([
        api.marketOverview().catch(() => null),
        api.searchStocks(search || undefined, 100).catch(() => ({ instruments: [] })),
        api.companies(search || undefined),
      ]);
      setOverview(ov);
      setInstruments(inst.instruments);
      setCompanies(comp.companies);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load markets.");
    }
  }, [search]);

  useEffect(() => {
    load();
  }, [load]);

  const filteredInstruments = useMemo(() => {
    const base = instruments.filter((i) =>
      exchangeFilter === "ALL" ? true : i.exchange === exchangeFilter
    );
    return [...base].sort((a, b) =>
      sortAsc
        ? a.company_name.localeCompare(b.company_name)
        : b.company_name.localeCompare(a.company_name)
    );
  }, [instruments, exchangeFilter, sortAsc]);

  const displayedMovers = useMemo(() => {
    if (companies.length === 0) return [];
    const copy = [...companies];
    if (moverTab === "active") {
      return copy.sort((a, b) => b.price_count - a.price_count).slice(0, 3);
    }
    if (moverTab === "losers") {
      return copy.reverse().slice(0, 3);
    }
    return copy.slice(0, 3);
  }, [companies, moverTab]);

  const indexCards = [
    { label: "NIFTY 50", item: overview?.indices?.find((i) => i.index_code.includes("NIFTY 50") || i.index_code === "NIFTY50") },
    { label: "SENSEX", item: overview?.indices?.find((i) => i.index_code.includes("SENSEX")) },
    { label: "NIFTY MIDCAP 100", item: overview?.indices?.find((i) => i.index_code.includes("MIDCAP")) },
    { label: "BANK NIFTY", item: overview?.indices?.find((i) => i.index_code.includes("BANK")) },
  ];

  return (
    <StitchShell
      title="Markets"
      subtitle="NSE & BSE EQUITIES • INDIA"
      headerRight={
        <>
          <label className="relative flex-1 sm:w-72 md:w-80">
            <span className="sr-only">Search market symbols</span>
            <span
              className="material-symbols-outlined text-[18px] text-text-secondary absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            >
              search
            </span>
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter by company or symbol..."
              className="w-full pl-10 pr-4 py-2 rounded-full bg-surface-dark text-pure-white placeholder:text-text-secondary border border-divider font-body text-body-sm focus:border-pure-white focus:ring-0"
            />
          </label>
          <span className="hidden md:inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-surface-charcoal border border-divider font-mono text-mono-sm text-pure-white">
            INR (₹)
          </span>
          <Link
            href="/portfolio"
            aria-label="Portfolio Profile"
            className="w-10 h-10 rounded-full bg-surface-raised text-on-surface-raised flex items-center justify-center font-display text-title-sm font-bold"
          >
            AV
          </Link>
        </>
      }
    >
      {error && (
        <div role="alert" className="rounded-card bg-surface-charcoal border border-border p-4 text-body-sm text-pure-white">
          {error}
        </div>
      )}

      {/* Indian Indices Strip (4 Raised Light-Silver Cards) */}
      <section
        aria-label="Indian Market Indices"
        className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 items-stretch"
      >
        {indexCards.map((idx) => (
          <article
            key={idx.label}
            className="rounded-card bg-surface-raised text-on-surface-raised p-4 border border-pure-white/30 flex flex-col justify-between gap-2"
          >
            <div className="flex items-center justify-between">
              <span className="font-title text-title-sm">{idx.label}</span>
              <span className="font-mono text-mono-sm px-2 py-0.5 rounded-label bg-surface text-pure-white tabular-nums">
                {idx.item ? idx.item.feed_type.toUpperCase() : "—"}
              </span>
            </div>
            <p className="font-display text-headline-md tabular-nums">
              {idx.item ? idx.item.close_value.toLocaleString("en-IN") : "Unavailable"}
            </p>
          </article>
        ))}
      </section>

      {/* Sector Performance + Market Movers Asymmetric Row */}
      <section className="grid grid-cols-1 xl:grid-cols-12 gap-4 md:gap-5 items-stretch">
        <article className="xl:col-span-5 rounded-container bg-surface-charcoal border border-divider p-5 md:p-6 flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <h2 className="font-headline text-title-md text-pure-white">Sector Performance</h2>
            <span className="font-mono text-mono-sm text-text-secondary">1D CHANGE</span>
          </div>
          {overview?.sector_performance?.length ? (
            <div className="flex flex-col gap-3">
              {overview.sector_performance.map((sec) => {
                const pct = sec.average_daily_return * 100;
                const widthPct = Math.min(100, Math.max(10, Math.abs(pct) * 25));
                return (
                  <div key={sec.sector} className="flex flex-col gap-1.5">
                    <div className="flex justify-between font-body text-body-sm">
                      <span className="text-pure-white">{sec.sector}</span>
                      <span className="font-mono tabular-nums text-pure-white">
                        {pct >= 0 ? `▲ +${pct.toFixed(2)}%` : `▼ ${pct.toFixed(2)}%`}
                      </span>
                    </div>
                    <div className="w-full h-2.5 rounded-full bg-surface-dark overflow-hidden">
                      <div
                        className="h-full bg-surface-highlight rounded-full"
                        style={{ width: `${widthPct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="font-body text-body-sm text-text-secondary">
              No sector daily return bars recorded yet.
            </p>
          )}
        </article>

        <article className="xl:col-span-7 rounded-container bg-surface-raised text-on-surface-raised border border-pure-white/30 p-5 md:p-6 flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-headline text-title-md text-on-surface-raised">
              Market Movers &amp; Tracked Entities
            </h2>
            <div className="inline-flex gap-1 p-1 rounded-button bg-surface text-pure-white">
              {(
                [
                  ["gainers", "Top Gainers"],
                  ["losers", "Top Losers"],
                  ["active", "Most Active"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setMoverTab(key)}
                  className={
                    moverTab === key
                      ? "px-3 py-1 rounded-label bg-surface-highlight text-on-surface-highlight font-label text-label-sm"
                      : "px-3 py-1 rounded-label font-label text-label-sm text-text-secondary"
                  }
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {displayedMovers.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              {displayedMovers.map((c) => (
                <Link
                  key={c.company_id}
                  href={`/company-analysis?company_id=${encodeURIComponent(c.company_id)}`}
                  className="rounded-card bg-surface text-pure-white p-4 flex flex-col justify-between gap-2 hover:bg-surface-charcoal transition-colors"
                >
                  <span className="font-mono text-mono-sm text-text-secondary">{c.code}</span>
                  <span className="font-display text-title-md tabular-nums">{c.sector}</span>
                  <span className="font-mono text-mono-sm text-pure-white tabular-nums">
                    {c.price_count} bars • Inspect →
                  </span>
                </Link>
              ))}
            </div>
          ) : (
            <p className="font-body text-body-sm text-text-muted-light">
              No tracked companies available yet.
            </p>
          )}
        </article>
      </section>

      {/* Indian Equities Screener (NSE / BSE Switcher) */}
      <section
        aria-label="Equities Market Table"
        className="rounded-container bg-surface-charcoal border border-divider p-5 md:p-6 flex flex-col gap-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="font-headline text-title-md text-pure-white">
              Indian Equities Screener
            </h2>
            <p className="font-body text-body-sm text-text-secondary">
              Click any company for deep analysis • Sorted {sortAsc ? "A–Z" : "Z–A"}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSortAsc((prev) => !prev)}
              className="px-3 py-1.5 rounded-button bg-surface-dark border border-divider font-mono text-mono-sm text-pure-white hover:bg-surface-mid"
            >
              Sort {sortAsc ? "↑" : "↓"}
            </button>
            <div className="inline-flex gap-1 p-1 rounded-button bg-surface-dark border border-divider">
              {(["ALL", "NSE", "BSE"] as const).map((ex) => (
                <button
                  key={ex}
                  type="button"
                  onClick={() => setExchangeFilter(ex)}
                  className={
                    exchangeFilter === ex
                      ? "px-3.5 py-1.5 rounded-label bg-surface-highlight text-on-surface-highlight font-mono text-mono-sm font-medium"
                      : "px-3.5 py-1.5 rounded-label font-mono text-mono-sm text-text-secondary hover:text-pure-white"
                  }
                >
                  {ex}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="w-full overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-divider text-text-secondary">
                <th scope="col" className="py-3 pr-4 font-label text-label-sm uppercase">
                  Company / Code
                </th>
                <th scope="col" className="py-3 px-4 font-label text-label-sm uppercase">
                  Symbol / Exchange
                </th>
                <th scope="col" className="py-3 px-4 font-label text-label-sm uppercase">
                  Sector
                </th>
                <th scope="col" className="py-3 px-4 font-label text-label-sm uppercase text-right">
                  Latest Trade Date
                </th>
                <th scope="col" className="py-3 pl-4 font-label text-label-sm uppercase text-right">
                  Status
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-divider">
              {filteredInstruments.length > 0 ? (
                filteredInstruments.map((inst) => (
                  <tr key={inst.instrument_id} className="hover:bg-surface-dark/70 transition-colors">
                    <td className="py-3.5 pr-4 font-body text-body-md text-pure-white">
                      <Link
                        href={`/company-analysis?company_id=${encodeURIComponent(inst.company_id)}`}
                        className="hover:underline"
                      >
                        {inst.company_name}
                      </Link>
                    </td>
                    <td className="py-3.5 px-4 font-mono text-mono-sm text-text-secondary">
                      {inst.symbol} • {inst.exchange}
                    </td>
                    <td className="py-3.5 px-4 font-body text-body-sm text-text-secondary">
                      {inst.sector}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-mono-md text-pure-white text-right tabular-nums">
                      {inst.latest_trade_date || "—"}
                    </td>
                    <td className="py-3.5 pl-4 font-mono text-mono-sm text-text-secondary text-right">
                      {inst.mapping_verified ? "VERIFIED" : "OPERATOR MAPPED"}
                    </td>
                  </tr>
                ))
              ) : companies.length > 0 ? (
                companies.map((c) => (
                  <tr key={c.company_id} className="hover:bg-surface-dark/70 transition-colors">
                    <td className="py-3.5 pr-4 font-body text-body-md text-pure-white">
                      <Link
                        href={`/company-analysis?company_id=${encodeURIComponent(c.company_id)}`}
                        className="hover:underline"
                      >
                        {c.description || c.code}
                      </Link>
                    </td>
                    <td className="py-3.5 px-4 font-mono text-mono-sm text-text-secondary">
                      {c.code}
                    </td>
                    <td className="py-3.5 px-4 font-body text-body-sm text-text-secondary">
                      {c.sector}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-mono-md text-pure-white text-right tabular-nums">
                      {c.price_count} bars
                    </td>
                    <td className="py-3.5 pl-4 font-mono text-mono-sm text-text-secondary text-right">
                      {c.is_fixture ? "SYNTHETIC FIXTURE" : "DATASET"}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={5} className="py-6 text-center font-body text-body-sm text-text-secondary">
                    No equities match your current filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </StitchShell>
  );
}

export default function MarketsPage() {
  return (
    <Suspense fallback={<div className="p-6 text-pure-white">Loading markets...</div>}>
      <MarketsContent />
    </Suspense>
  );
}
