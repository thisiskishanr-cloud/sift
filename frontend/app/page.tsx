"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Newspaper, RefreshCw, Search, Wallet } from "lucide-react";
import { ApiError, api, formatApiError, type CompanyDetail, type CompanySummary } from "@/lib/api";
import { formatINR } from "@/lib/format";
import {
  computePriceAndMove,
  formatPctMove,
  getDisplayCompanyName,
} from "@/lib/companyData";
import { PageFooter, TopBar } from "@/components/TopBar";

interface CompanyRowItem {
  company_id: string;
  name: string;
  price: number | null;
  pctMove: number | null;
}

export default function HomePage() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [detailsMap, setDetailsMap] = useState<Record<string, CompanyDetail>>({});
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [wakingMessage, setWakingMessage] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const attemptsRef = useRef(0);

  const loadCompanies = useCallback(async (isRetry = false) => {
    if (!isRetry) {
      attemptsRef.current = 0;
      setLoading(true);
    }
    setError(null);
    try {
      const res = await api.companies();
      const list = res.companies || [];
      setCompanies(list);

      if (list.length === 0 && attemptsRef.current < 6) {
        attemptsRef.current += 1;
        setWakingMessage("Loading Indian companies from Yahoo Finance...");
        setLoading(false);
        retryTimerRef.current = setTimeout(() => {
          loadCompanies(true);
        }, 3000);
        return;
      }

      setWakingMessage(null);
      const details = await Promise.allSettled(
        list.slice(0, 12).map((c) => api.companyDetail(c.company_id))
      );
      const nextMap: Record<string, CompanyDetail> = {};
      details.forEach((result, idx) => {
        if (result.status === "fulfilled") {
          nextMap[list[idx].company_id] = result.value;
        }
      });
      setDetailsMap(nextMap);
      setLoading(false);
    } catch (e) {
      const transient =
        (e instanceof ApiError && (e.status === 0 || e.status >= 502)) ||
        !(e instanceof ApiError);
      if (transient && attemptsRef.current < 6) {
        attemptsRef.current += 1;
        setWakingMessage("Waking up the server (first load takes ~30 seconds)...");
        retryTimerRef.current = setTimeout(() => {
          loadCompanies(true);
        }, 3500);
        return;
      }
      setWakingMessage(null);
      setError(formatApiError(e, "Could not connect to the SIFT server."));
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCompanies(false);
    return () => {
      if (retryTimerRef.current) clearTimeout(retryTimerRef.current);
    };
  }, [loadCompanies]);

  const rows: CompanyRowItem[] = useMemo(() => {
    return companies.map((c) => {
      const detail = detailsMap[c.company_id];
      const instrumentName = detail?.market_instruments?.[0]?.company_name;
      const { price, pctMove } = computePriceAndMove(detail);
      return {
        company_id: c.company_id,
        name: getDisplayCompanyName(c.company_id, instrumentName),
        price,
        pctMove,
      };
    });
  }, [companies, detailsMap]);

  const filteredRows = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (r) => r.name.toLowerCase().includes(q) || r.company_id.toLowerCase().includes(q)
    );
  }, [rows, query]);

  const primaryCompanyId = companies[0]?.company_id || "RELIANCE";

  const handleHeroSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (filteredRows.length > 0) {
      router.push(`/company/${encodeURIComponent(filteredRows[0].company_id)}`);
      return;
    }
    const clean = query.trim().toUpperCase().replace(/\.(NS|BO)$/i, "");
    if (clean) {
      router.push(`/company/${encodeURIComponent(clean)}`);
    }
  };

  const handleSyncStocks = async () => {
    setSyncing(true);
    setStatusMessage(null);
    setError(null);
    try {
      const res = await api.syncYfinance();
      const count = res.companies_synced?.length ?? 0;
      setStatusMessage(`Updated live Indian prices for ${count} companies.`);
      await loadCompanies();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load Indian stock prices.");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="min-h-screen bg-surface text-pure-white">
      <TopBar searchValue={query} onSearchChange={setQuery} />

      <main className="mx-auto max-w-[1100px] px-4 pt-10 pb-12 sm:px-6 sm:pt-14">
        <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1fr)_300px] lg:items-start">
          <div className="min-w-0">
            <section aria-labelledby="home-heading" className="space-y-4">
          <h1
            id="home-heading"
            className="font-headline text-3xl font-bold tracking-tight text-pure-white sm:text-4xl"
          >
            Which company do you want to understand?
          </h1>
          <p className="text-base text-text-secondary">
            Pick an Indian stock to read a plain-English 7-step check — no jargon, no guesswork.
          </p>

          <form onSubmit={handleHeroSubmit} className="pt-2">
            <label htmlFor="home-company-search" className="sr-only">
              Which company do you want to understand?
            </label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Search
                  aria-hidden="true"
                  className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-text-secondary"
                />
                <input
                  id="home-company-search"
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Type a company name or symbol (e.g. Reliance, TCS, HDFC Bank)..."
                  className="w-full rounded-2xl border border-divider bg-surface-dark py-4 pl-12 pr-4 text-base text-pure-white placeholder:text-text-secondary focus:border-pure-white focus:outline-none"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-2 rounded-2xl bg-surface-highlight px-6 py-4 text-sm font-semibold text-on-surface-highlight hover:opacity-95 transition-opacity"
              >
                Read research
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          </form>
        </section>

        {wakingMessage && (
          <div
            role="status"
            className="mt-6 rounded-2xl border border-divider bg-surface-dark px-4 py-3 text-sm text-text-secondary"
          >
            {wakingMessage}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mt-6 rounded-2xl border border-[#F87171]/40 bg-[#F87171]/10 px-4 py-3 text-sm text-[#FCA5A5]"
          >
            {error}
          </div>
        )}

        {statusMessage && (
          <div
            role="status"
            className="mt-6 rounded-2xl border border-[#4ADE80]/40 bg-[#4ADE80]/10 px-4 py-3 text-sm text-[#86EFAC]"
          >
            {statusMessage}
          </div>
        )}

        <section aria-labelledby="popular-companies-heading" className="mt-10">
          <div className="mb-3 flex items-center justify-between">
            <h2
              id="popular-companies-heading"
              className="text-sm font-semibold uppercase tracking-wider text-text-secondary"
            >
              Popular companies
            </h2>
            <button
              type="button"
              onClick={handleSyncStocks}
              disabled={syncing}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-text-secondary hover:text-pure-white disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${syncing ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
              {syncing ? "Updating prices..." : "Refresh prices"}
            </button>
          </div>

          {loading ? (
            <div className="space-y-2">
              {[0, 1, 2, 3, 4].map((idx) => (
                <div
                  key={idx}
                  className="h-16 animate-pulse rounded-2xl border border-divider bg-surface-dark/70"
                />
              ))}
            </div>
          ) : filteredRows.length > 0 ? (
            <ul className="divide-y divide-divider overflow-hidden rounded-3xl border border-divider bg-surface-dark">
              {filteredRows.map((row) => {
                const isUp = (row.pctMove ?? 0) >= 0;
                return (
                  <li key={row.company_id}>
                    <Link
                      href={`/company/${encodeURIComponent(row.company_id)}`}
                      className="flex items-center justify-between gap-4 px-5 py-4 hover:bg-surface-charcoal/80 transition-colors"
                    >
                      <span className="font-medium text-pure-white">{row.name}</span>
                      <span className="flex shrink-0 items-center gap-4 tabular-nums">
                        <span className="font-semibold text-pure-white">
                          {row.price !== null ? formatINR(row.price) : "—"}
                        </span>
                        <span
                          className={`min-w-[68px] text-right text-sm font-medium ${
                            row.pctMove === null
                              ? "text-text-secondary"
                              : isUp
                                ? "text-[#4ADE80]"
                                : "text-[#F87171]"
                          }`}
                        >
                          {row.pctMove !== null ? formatPctMove(row.pctMove) : "—"}
                        </span>
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          ) : companies.length === 0 ? (
            <div className="rounded-3xl border border-divider bg-surface-dark p-6 text-center">
              <p className="text-sm text-text-secondary">No Indian companies are loaded yet.</p>
              <button
                type="button"
                onClick={handleSyncStocks}
                disabled={syncing}
                className="mt-4 inline-flex items-center gap-2 rounded-xl bg-surface-highlight px-4 py-2.5 text-sm font-semibold text-on-surface-highlight"
              >
                {syncing ? "Loading companies..." : "Load Indian stocks"}
              </button>
            </div>
          ) : (
            <div className="rounded-3xl border border-divider bg-surface-dark p-6 text-sm text-text-secondary">
              No matching companies in the loaded list. Press <strong className="text-pure-white">Read research</strong> to look up{" "}
              <span className="font-mono text-pure-white">{query.trim().toUpperCase()}</span>.
            </div>
          )}
        </section>

          </div>

          <aside
            aria-labelledby="quick-tools-heading"
            className="grid gap-4 sm:grid-cols-2 lg:sticky lg:top-20 lg:grid-cols-1"
          >
            <h2 id="quick-tools-heading" className="sr-only">
              Tools
            </h2>
            <Link
              href={`/company/${encodeURIComponent(primaryCompanyId)}#step-6`}
              className="group flex flex-col justify-between rounded-2xl border border-divider/70 bg-surface-dark/50 p-5 hover:border-divider hover:bg-surface-dark transition-colors"
            >
              <div>
                <Newspaper className="h-5 w-5 text-text-secondary group-hover:text-pure-white" aria-hidden="true" />
                <h3 className="mt-3 font-headline text-base font-semibold text-pure-white">
                  Check if a news story is real
                </h3>
                <p className="mt-1.5 text-xs leading-5 text-text-secondary">
                  Paste any headline or WhatsApp forward to test whether it looks trustworthy or misleading.
                </p>
              </div>
              <span className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-text-secondary group-hover:text-pure-white">
                Open Fake-News Test
                <ArrowRight
                  className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </span>
            </Link>

            <Link
              href="/practice"
              className="group flex flex-col justify-between rounded-2xl border border-divider/70 bg-surface-dark/50 p-5 hover:border-divider hover:bg-surface-dark transition-colors"
            >
              <div>
                <Wallet className="h-5 w-5 text-text-secondary group-hover:text-pure-white" aria-hidden="true" />
                <h3 className="mt-3 font-headline text-base font-semibold text-pure-white">
                  Practise with fake money
                </h3>
                <p className="mt-1.5 text-xs leading-5 text-text-secondary">
                  Try buying and selling stocks with virtual rupees and see the most you could lose safely.
                </p>
              </div>
              <span className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-text-secondary group-hover:text-pure-white">
                Open My practice
                <ArrowRight
                  className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </span>
            </Link>
          </aside>
        </div>
      </main>

      <PageFooter />
    </div>
  );
}
