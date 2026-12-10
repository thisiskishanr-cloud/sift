"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  api,
  CompanySummary,
  DashboardData,
  MarketOverviewData,
  NewsArticle,
} from "@/lib/api";
import { formatINR, formatINRCompact, formatISTTimeOnly } from "@/lib/format";
import { StitchShell } from "@/components/StitchShell";

const RANGES = ["1W", "1M", "3M", "1Y", "ALL"] as const;

export default function OverviewPage() {
  const router = useRouter();
  const [searchQuery, setSearchQuery] = useState("");
  const [range, setRange] = useState<(typeof RANGES)[number]>("1M");
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [market, setMarket] = useState<MarketOverviewData | null>(null);
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [selectedCompanyId, setSelectedCompanyId] = useState<string>("");
  const [news, setNews] = useState<NewsArticle[]>([]);
  const [chartBars, setChartBars] = useState<Array<{ date: string; close: number }>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyMsg, setBusyMsg] = useState<string | null>(null);

  const loadCompanyChart = useCallback(async (companyId: string) => {
    if (!companyId) {
      setChartBars([]);
      return;
    }
    const detail = await api.companyDetail(companyId).catch(() => null);
    if (detail && detail.market_records.length > 0) {
      setChartBars(
        detail.market_records.map((r) => ({
          date: r.trade_date,
          close: r.close_price,
        }))
      );
    } else {
      setChartBars([]);
    }
  }, []);

  const loadAll = useCallback(async () => {
    try {
      setError(null);
      const [dashRes, mktRes, compRes, newsRes] = await Promise.all([
        api.dashboard(),
        api.marketOverview().catch(() => null),
        api.companies(),
        api.news(undefined, true, 4).catch(() => ({ articles: [] })),
      ]);
      setDashboard(dashRes);
      setMarket(mktRes);
      setCompanies(compRes.companies);
      setNews(newsRes.articles);

      if (compRes.companies.length > 0) {
        const preferred =
          compRes.companies.find((c) => c.last_researched_at) ||
          compRes.companies.find((c) => c.code === "RELIANCE") ||
          compRes.companies[0];
        const targetId = selectedCompanyId || preferred.company_id;
        if (!selectedCompanyId) setSelectedCompanyId(targetId);
        await loadCompanyChart(targetId);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load overview telemetry.");
    } finally {
      setLoading(false);
    }
  }, [loadCompanyChart, selectedCompanyId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSelectCompany = async (companyId: string) => {
    setSelectedCompanyId(companyId);
    await loadCompanyChart(companyId);
  };

  const handleLoadFixtures = async () => {
    try {
      setBusyMsg("Loading sample practice companies...");
      setError(null);
      await api.loadFixtures();
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load sample companies.");
    } finally {
      setBusyMsg(null);
    }
  };

  const handleSyncYfinance = async () => {
    try {
      setBusyMsg("Refreshing Indian stock prices via Yahoo Finance (yfinance)...");
      setError(null);
      const res = await api.syncYfinance();
      await loadAll();
      setBusyMsg(
        `Synced ${res.companies_synced.length} NSE stock(s) and ${res.indices_synced.length} index(es) via yfinance.`
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to refresh NSE data.");
      setBusyMsg(null);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files ? Array.from(e.target.files) : [];
    if (files.length === 0) return;
    try {
      setError(null);
      for (const file of files) {
        setBusyMsg(`Uploading ${file.name}...`);
        await api.uploadDataset(file);
      }
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dataset upload failed.");
    } finally {
      setBusyMsg(null);
      e.target.value = "";
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    router.push(q ? `/markets?search=${encodeURIComponent(q)}` : "/markets");
  };

  const nseSession = market?.market_sessions?.find((s) => s.exchange === "NSE");
  const sessionLabel = nseSession
    ? nseSession.is_open
      ? "Market Open"
      : "Market Closed Now"
    : "India (NSE / BSE)";

  const indexCards = [
    {
      name: "NIFTY 50",
      sub: "India's 50 largest companies",
      data: market?.indices?.find((i) => i.index_code.includes("NIFTY 50") || i.index_code === "NIFTY50"),
      path: "M2 28 L16 24 L28 26 L42 16 L56 18 L68 9 L78 6",
    },
    {
      name: "SENSEX",
      sub: "BSE's top 30 companies",
      data: market?.indices?.find((i) => i.index_code.includes("SENSEX")),
      path: "M2 26 L18 27 L30 20 L45 21 L58 13 L70 11 L78 7",
    },
    {
      name: "BANK NIFTY",
      sub: "India's major banks",
      data: market?.indices?.find((i) => i.index_code.includes("BANK")),
      path: "M2 12 L18 10 L32 16 L46 15 L60 22 L70 21 L78 26",
    },
  ];

  const latestReport = dashboard?.latest_reports?.[0] ?? null;
  const activeCompany = companies.find((c) => c.company_id === selectedCompanyId) || companies[0] || null;

  const displayedChartBars = useMemo(() => {
    if (chartBars.length === 0) return [];
    const sliceCount =
      range === "1W" ? 5 : range === "1M" ? 22 : range === "3M" ? 66 : range === "1Y" ? 252 : chartBars.length;
    return chartBars.slice(-sliceCount);
  }, [chartBars, range]);

  const latestBar = displayedChartBars[displayedChartBars.length - 1] ?? null;
  const firstBar = displayedChartBars[0] ?? null;
  const periodChangePct =
    latestBar && firstBar && firstBar.close > 0
      ? ((latestBar.close - firstBar.close) / firstBar.close) * 100
      : null;

  const researchedCompanies = useMemo(() => {
    return [...companies].sort((a, b) => {
      if (a.last_researched_at && !b.last_researched_at) return -1;
      if (!a.last_researched_at && b.last_researched_at) return 1;
      return a.code.localeCompare(b.code);
    });
  }, [companies]);

  return (
    <StitchShell
      title="SIFT Beginner Research Desk"
      subtitle={`PLAIN-LANGUAGE INDIAN MARKET GUIDE • ${formatISTTimeOnly(new Date().toISOString())}`}
      headerRight={
        <>
          <form onSubmit={handleSearchSubmit} className="relative flex-1 sm:w-72 md:w-80">
            <span className="sr-only">Search Indian stocks or AI research</span>
            <span
              className="material-symbols-outlined text-[18px] text-text-secondary absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            >
              search
            </span>
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search a stock (e.g. RELIANCE, TCS)..."
              className="w-full pl-10 pr-4 py-2 rounded-full bg-surface-dark text-pure-white placeholder:text-text-secondary border border-divider font-body text-body-sm focus:border-pure-white focus:ring-0"
            />
          </form>

          <span className="hidden md:inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-surface-charcoal border border-divider font-mono text-mono-sm text-pure-white">
            <span className="w-2 h-2 rounded-full bg-pure-white" />
            {sessionLabel}
          </span>

          <Link
            href="/portfolio"
            aria-label="Paper Practice Portfolio"
            className="hidden sm:inline-flex items-center gap-2 px-3.5 py-2 rounded-full bg-surface-raised text-on-surface-raised font-label text-label-sm border border-pure-white/30 hover:bg-pure-white"
          >
            <span>Practice Wallet</span>
          </Link>
        </>
      }
    >
      {error && (
        <div
          role="alert"
          className="rounded-card bg-surface-charcoal border border-border px-5 py-3 flex items-center justify-between gap-4 text-body-sm text-pure-white"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={loadAll}
            className="px-3 py-1 rounded-button bg-primary text-on-primary font-label text-label-sm"
          >
            Retry
          </button>
        </div>
      )}

      {busyMsg && (
        <div className="rounded-card bg-surface-charcoal border border-divider px-5 py-3 font-mono text-mono-sm text-pure-white">
          {busyMsg}
        </div>
      )}

      {/* EMPTY STATE: First-time Setup */}
      {!loading && dashboard && dashboard.total_companies === 0 && (
        <section
          aria-label="Dataset Setup"
          className="rounded-container bg-surface-charcoal border border-divider p-5 flex flex-wrap items-center justify-between gap-4"
        >
          <div>
            <h2 className="font-headline text-title-md text-pure-white">
              No market dataset loaded
            </h2>
            <p className="font-body text-body-sm text-text-secondary mt-1">
              Pull real Indian stocks (RELIANCE, TCS, HDFCBANK...) with one click, upload your own files, or try sample data.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={handleSyncYfinance}
              disabled={Boolean(busyMsg)}
              className="px-4 py-2 rounded-button bg-primary text-on-primary font-label text-label-lg hover:bg-pure-white disabled:opacity-50"
            >
              Load Indian Stocks (yfinance)
            </button>
            <label className="cursor-pointer inline-flex items-center gap-2 px-4 py-2 rounded-button bg-surface-dark text-pure-white border border-divider font-label text-label-lg hover:bg-surface-mid">
              <span>Upload Dataset</span>
              <input
                type="file"
                multiple
                accept=".csv,.json,.txt,.md,.pdf"
                onChange={handleFileUpload}
                className="sr-only"
              />
            </label>
            <button
              type="button"
              onClick={handleLoadFixtures}
              disabled={Boolean(busyMsg)}
              className="px-4 py-2 rounded-button bg-surface-dark text-pure-white border border-divider font-label text-label-lg hover:bg-surface-mid disabled:opacity-50"
            >
              Load Sample Data
            </button>
          </div>
        </section>
      )}

      {/* GUIDED 3-STEP WELCOME CARD (Shown whenever companies are loaded) */}
      {!loading && companies.length > 0 && (
        <section
          aria-label="Start Here Guide"
          className="rounded-container bg-surface-charcoal border border-divider p-5 md:p-6 flex flex-col gap-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="max-w-2xl">
              <span className="font-mono text-mono-sm text-pure-white uppercase">
                NEW TO INVESTING? START HERE
              </span>
              <h2 className="font-headline text-headline-md text-pure-white mt-1">
                Understand any stock in 3 simple steps — no jargon, no real money at risk.
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-2.5">
              <select
                aria-label="Quick pick a company"
                value={selectedCompanyId}
                onChange={(e) => handleSelectCompany(e.target.value)}
                className="px-3.5 py-2.5 rounded-button bg-surface-dark border border-divider font-mono text-mono-sm text-pure-white"
              >
                {researchedCompanies.map((c) => (
                  <option key={c.company_id} value={c.company_id}>
                    {c.code} {c.last_researched_at ? "(AI Ready)" : ""}
                  </option>
                ))}
              </select>
              <Link
                href={`/company-analysis?company_id=${encodeURIComponent(activeCompany?.company_id || "")}`}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-button bg-primary text-on-primary font-label text-label-lg hover:bg-pure-white"
              >
                <span>Explain {activeCompany?.code || "Stock"} Simply</span>
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  arrow_forward
                </span>
              </Link>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
            <Link
              href={`/company-analysis?company_id=${encodeURIComponent(activeCompany?.company_id || "")}`}
              className="rounded-card bg-surface-dark border border-divider p-4 hover:border-pure-white/40 transition-colors flex flex-col gap-1.5"
            >
              <span className="font-mono text-mono-sm text-pure-white">STEP 1 • COMPANY GUIDE</span>
              <h3 className="font-title text-title-sm text-pure-white">What does the company do?</h3>
              <p className="font-body text-body-sm text-text-secondary">
                Read plain-English pros, risks, and source-checked facts — or listen in English / हिंदी.
              </p>
            </Link>

            <Link
              href="/shock-lab"
              className="rounded-card bg-surface-dark border border-divider p-4 hover:border-pure-white/40 transition-colors flex flex-col gap-1.5"
            >
              <span className="font-mono text-mono-sm text-pure-white">STEP 2 • FAKE-NEWS TEST</span>
              <h3 className="font-title text-title-sm text-pure-white">Does the AI ignore rumours?</h3>
              <p className="font-body text-body-sm text-text-secondary">
                Drop in a real RBI rate hike, a fake fraud rumour, or a hack prompt and see the odds react live.
              </p>
            </Link>

            <Link
              href="/portfolio"
              className="rounded-card bg-surface-dark border border-divider p-4 hover:border-pure-white/40 transition-colors flex flex-col gap-1.5"
            >
              <span className="font-mono text-mono-sm text-pure-white">STEP 3 • PAPER PRACTICE</span>
              <h3 className="font-title text-title-sm text-pure-white">Practice with ₹10 lakh fake cash</h3>
              <p className="font-body text-body-sm text-text-secondary">
                Try simulated buying &amp; selling with automatic safety caps so one bet cannot wipe you out.
              </p>
            </Link>
          </div>
        </section>
      )}

      {/* TOP ROW: 3 Raised Silver Index Cards */}
      <section
        aria-label="Key Indian Market Indices"
        className="grid grid-cols-1 md:grid-cols-3 gap-4 md:gap-5 items-stretch"
      >
        {indexCards.map((idx) => (
          <article
            key={idx.name}
            className="rounded-card bg-surface-raised text-on-surface-raised p-5 border border-pure-white/30 shadow-lg flex flex-col justify-between gap-4 relative"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-title text-title-md text-on-surface-raised">
                  {idx.name}
                </h2>
                <p className="font-body text-body-sm text-text-muted-light">
                  {idx.sub}
                </p>
              </div>
              <svg className="w-20 h-9" viewBox="0 0 80 36" fill="none" aria-hidden="true">
                <path
                  d={idx.path}
                  stroke="#171717"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </div>
            <div className="flex items-end justify-between gap-3 pt-2">
              <div>
                <p className="font-display text-headline-lg text-on-surface-raised tabular-nums">
                  {idx.data ? idx.data.close_value.toLocaleString("en-IN") : "Unavailable"}
                </p>
                <p className="font-mono text-mono-sm text-text-muted-light tabular-nums">
                  {idx.data ? `As of ${idx.data.trade_date} • ${idx.data.provider_name}` : "No market bars yet"}
                </p>
              </div>
              <div className="px-3 py-1.5 rounded-widget bg-surface text-pure-white font-mono text-mono-sm">
                {idx.data ? "Market Index" : "—"}
              </div>
            </div>
          </article>
        ))}
      </section>

      {/* MIDDLE ASYMMETRIC SPLIT: Interactive Stock Chart (8 cols) + Plain-English AI Verdict (4 cols) */}
      <section
        aria-label="Market Overview and AI Intelligence"
        className="grid grid-cols-1 xl:grid-cols-12 gap-4 md:gap-5 items-stretch"
      >
        <article className="xl:col-span-8 rounded-container bg-surface-raised text-on-surface-raised p-5 md:p-6 border border-pure-white/30 shadow-lg flex flex-col justify-between gap-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-3 flex-wrap">
                <h2 className="font-headline text-headline-md text-on-surface-raised">
                  {activeCompany ? `${activeCompany.code} Price History` : "Stock Price History"}
                </h2>
                {latestBar && (
                  <span className="px-2.5 py-1 rounded-label bg-surface text-pure-white font-mono text-mono-sm tabular-nums">
                    {formatINR(latestBar.close)}
                    {periodChangePct !== null
                      ? ` (${periodChangePct >= 0 ? "▲ +" : "▼ "}${periodChangePct.toFixed(1)}%)`
                      : ""}
                  </span>
                )}
              </div>
              <p className="font-body text-body-sm text-text-muted-light mt-1">
                {activeCompany
                  ? `${activeCompany.sector.replace(/_/g, " ")} • Switch companies or time window on the right`
                  : "Load Indian stocks or upload files to inspect price trends"}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {companies.length > 0 && (
                <select
                  aria-label="Select chart company"
                  value={selectedCompanyId}
                  onChange={(e) => handleSelectCompany(e.target.value)}
                  className="px-3 py-1.5 rounded-button bg-surface text-pure-white font-mono text-mono-sm"
                >
                  {researchedCompanies.map((c) => (
                    <option key={c.company_id} value={c.company_id}>
                      {c.code}
                    </option>
                  ))}
                </select>
              )}

              <div
                className="inline-flex items-center gap-1 p-1 rounded-button bg-surface text-pure-white"
                role="tablist"
                aria-label="Chart time range"
              >
                {RANGES.map((r) => (
                  <button
                    key={r}
                    type="button"
                    role="tab"
                    aria-selected={range === r}
                    onClick={() => setRange(r)}
                    className={
                      range === r
                        ? "px-2.5 py-1 rounded-label bg-surface-highlight text-on-surface-highlight font-mono text-mono-sm font-medium"
                        : "px-2.5 py-1 rounded-label font-mono text-mono-sm text-text-secondary hover:text-pure-white"
                    }
                  >
                    {r}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Monochrome Analytical Chart Area */}
          <div className="w-full rounded-card bg-surface-highlight/60 border border-surface/15 p-4">
            {displayedChartBars.length > 0 ? (
              <div className="w-full h-56 md:h-64" aria-label="Market price trajectory chart">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={displayedChartBars}>
                    <defs>
                      <linearGradient id="monoArea" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#171717" stopOpacity={0.22} />
                        <stop offset="100%" stopColor="#171717" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="#454545" strokeOpacity={0.25} strokeDasharray="4 4" />
                    <XAxis dataKey="date" stroke="#454545" fontSize={11} />
                    <YAxis stroke="#454545" fontSize={11} domain={["auto", "auto"]} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#171717",
                        borderColor: "#454545",
                        color: "#F5F5F5",
                        borderRadius: "10px",
                        fontSize: "12px",
                      }}
                    />
                    <Area
                      type="monotone"
                      dataKey="close"
                      stroke="#171717"
                      strokeWidth={2.5}
                      fill="url(#monoArea)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="h-56 md:h-64 flex flex-col items-center justify-center text-center">
                <p className="font-title text-title-sm text-on-surface-raised">
                  No price series available
                </p>
                <p className="font-body text-body-sm text-text-muted-light mt-1">
                  Load Indian stocks or upload a CSV to view price history.
                </p>
              </div>
            )}
          </div>

          {/* Bottom Practice Wallet Summary */}
          <div className="grid grid-cols-1 md:grid-cols-12 gap-4 items-stretch">
            <div className="md:col-span-8 rounded-card bg-surface text-on-surface p-4 md:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="flex flex-col gap-1">
                <span className="font-mono text-mono-sm text-text-secondary">
                  YOUR FAKE-MONEY PRACTICE WALLET (INR)
                </span>
                <p className="font-title text-title-sm text-pure-white tabular-nums">
                  {dashboard
                    ? `${formatINRCompact(dashboard.portfolio_value)} virtual balance • ${(dashboard.portfolio_drawdown_pct * 100).toFixed(1)}% drawdown`
                    : "Loading practice wallet..."}
                </p>
                <p className="font-body text-body-sm text-text-secondary">
                  Safety caps active: max 25% per stock, 40% per sector.
                </p>
              </div>
              <Link
                href="/portfolio"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-button bg-surface-charcoal text-pure-white border border-divider hover:bg-surface-mid font-label text-label-lg shrink-0 self-start sm:self-center"
              >
                <span>Practice Safely</span>
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  arrow_forward
                </span>
              </Link>
            </div>

            <Link
              href="/forecasts"
              className="md:col-span-4 rounded-card bg-surface-highlight text-on-surface-highlight p-4 border border-surface/15 flex flex-col justify-center gap-1 hover:bg-pure-white transition-colors"
            >
              <span className="font-mono text-mono-sm text-text-muted-light">
                28-DAY PRICE ODDS
              </span>
              <span className="font-display text-headline-md text-on-surface-highlight tabular-nums">
                {dashboard?.active_forecasts ?? 0} Active
              </span>
              <span className="font-body text-body-sm text-text-muted-light">
                See rise / flat / fall odds →
              </span>
            </Link>
          </div>
        </article>

        {/* RIGHT PANEL: Plain-English AI Verdict */}
        <article className="xl:col-span-4 rounded-container bg-surface-charcoal text-on-surface-charcoal p-5 md:p-6 border border-divider flex flex-col justify-between gap-5 overflow-hidden">
          <div className="flex flex-col gap-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="font-headline text-headline-md text-pure-white">
                  AI Team Verdict
                </h2>
                <p className="font-body text-body-sm text-text-secondary mt-1">
                  5 specialist agents debate facts &amp; filter rumours
                </p>
              </div>
              <div className="w-10 h-10 rounded-full bg-surface-raised text-on-surface-raised flex items-center justify-center shrink-0">
                <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
                  neurology
                </span>
              </div>
            </div>

            <div className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-2">
              <span className="font-label text-label-sm text-text-secondary uppercase">
                Latest Reviewed Stock
              </span>
              <p className="font-title text-title-md text-pure-white">
                {latestReport ? latestReport.company_id : "No review run yet"}
              </p>
              <p className="font-body text-body-sm text-text-secondary line-clamp-4">
                {latestReport
                  ? latestReport.summary
                  : "Pick any company and click 'Explain Simply' to watch our 5-agent team check filings, prices, and rumours."}
              </p>
            </div>

            <ul className="flex flex-col gap-2 font-body text-body-sm text-on-surface-charcoal">
              <li className="flex items-center justify-between py-1.5 border-b border-divider">
                <span className="text-text-secondary">Stocks Reviewed by AI</span>
                <span className="font-mono text-mono-sm text-pure-white tabular-nums">
                  {dashboard?.completed_analyses ?? 0}
                </span>
              </li>
              <li className="flex items-center justify-between py-1.5 border-b border-divider">
                <span className="text-text-secondary">Odds Forecasts Ready</span>
                <span className="font-mono text-mono-sm text-pure-white tabular-nums">
                  {dashboard?.active_forecasts ?? 0}
                </span>
              </li>
              <li className="flex items-center justify-between py-1.5">
                <span className="text-text-secondary">Suspicious Rumours Caught</span>
                <span className="font-mono text-mono-sm text-pure-white tabular-nums">
                  {dashboard?.recent_threats?.length ?? 0}
                </span>
              </li>
            </ul>
          </div>

          <div className="flex flex-col gap-3 pt-2">
            <Link
              href="/ai-intelligence"
              className="w-full inline-flex items-center justify-center gap-2 px-5 py-3 rounded-button bg-primary text-on-primary font-label text-label-lg hover:bg-pure-white transition-colors"
            >
              <span>See Bull vs Bear Debate</span>
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                arrow_forward
              </span>
            </Link>
            <Link
              href="/evidence"
              className="w-full inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-button bg-surface-dark text-pure-white border border-divider font-label text-label-sm hover:bg-surface-mid transition-colors"
            >
              <span>Check Cited Proof (Evidence Vault)</span>
            </Link>
          </div>
        </article>
      </section>

      {/* BOTTOM MODULES */}
      <section
        aria-label="Explore More"
        className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 md:gap-5 items-stretch"
      >
        <article className="rounded-card bg-surface-charcoal border border-divider p-5 flex flex-col justify-between gap-4">
          <div className="flex items-center justify-between">
            <h2 className="font-title text-title-sm text-pure-white">AI-Reviewed Stocks</h2>
            <Link href="/markets" className="font-mono text-mono-sm text-text-secondary hover:text-pure-white">
              ALL →
            </Link>
          </div>
          <div className="flex flex-col divide-y divide-divider">
            {researchedCompanies.length > 0 ? (
              researchedCompanies.slice(0, 3).map((c) => (
                <Link
                  key={c.company_id}
                  href={`/company-analysis?company_id=${encodeURIComponent(c.company_id)}`}
                  className="py-2.5 flex items-center justify-between hover:opacity-80"
                >
                  <div>
                    <p className="font-mono text-mono-md text-pure-white">{c.code}</p>
                    <p className="font-body text-body-sm text-text-secondary">
                      {c.sector.replace(/_/g, " ")}
                    </p>
                  </div>
                  <span className="font-mono text-mono-sm text-pure-white">
                    {c.last_researched_at ? "EXPLAIN →" : "OPEN →"}
                  </span>
                </Link>
              ))
            ) : (
              <p className="py-2 text-body-sm text-text-secondary">No stocks loaded yet.</p>
            )}
          </div>
        </article>

        <article className="rounded-card bg-surface-charcoal border border-divider p-5 flex flex-col justify-between gap-4">
          <div className="flex items-center justify-between">
            <h2 className="font-title text-title-sm text-pure-white">Recent Headlines</h2>
            <Link href="/news" className="font-mono text-mono-sm text-text-secondary hover:text-pure-white">
              ALL →
            </Link>
          </div>
          <div className="flex flex-col divide-y divide-divider">
            {news.length > 0 ? (
              news.slice(0, 2).map((n) => (
                <Link
                  key={n.article_id}
                  href="/news"
                  className="py-2.5 flex flex-col gap-1 hover:opacity-80"
                >
                  <span className="font-body text-body-sm text-pure-white line-clamp-2">
                    {n.headline}
                  </span>
                  <span className="font-mono text-mono-sm text-text-secondary">
                    {n.publisher || n.provider_name}
                  </span>
                </Link>
              ))
            ) : dashboard?.recent_signals?.length ? (
              dashboard.recent_signals.slice(0, 2).map((s) => (
                <Link
                  key={s.feed_id}
                  href="/news"
                  className="py-2.5 flex flex-col gap-1 hover:opacity-80"
                >
                  <span className="font-body text-body-sm text-pure-white line-clamp-2">
                    {s.headline}
                  </span>
                  <span className="font-mono text-mono-sm text-text-secondary">
                    {s.source_identifier}
                  </span>
                </Link>
              ))
            ) : (
              <p className="py-2 text-body-sm text-text-secondary">
                Ticker news appears after syncing stocks.
              </p>
            )}
          </div>
        </article>

        <article className="rounded-card bg-surface-charcoal border border-divider p-5 flex flex-col justify-between gap-4">
          <div className="flex items-center justify-between">
            <h2 className="font-title text-title-sm text-pure-white">Fake-News Shield</h2>
            <Link href="/shock-lab" className="font-mono text-mono-sm text-text-secondary hover:text-pure-white">
              TEST →
            </Link>
          </div>
          <p className="font-body text-body-sm text-text-secondary">
            {dashboard?.recent_threats?.length
              ? `${dashboard.recent_threats.length} suspicious rumour or injection alert(s) isolated.`
              : "No fake rumours or prompt hacks active. Try injecting a test rumour in Shock Lab."}
          </p>
          <Link
            href="/shock-lab"
            className="px-3.5 py-2 rounded-button bg-surface-dark border border-divider text-pure-white font-label text-label-sm text-center hover:bg-surface-mid"
          >
            Try Fake-News Test →
          </Link>
        </article>

        <article className="rounded-card bg-surface-raised text-on-surface-raised border border-pure-white/30 p-5 flex flex-col justify-between gap-4">
          <div>
            <h2 className="font-title text-title-sm text-on-surface-raised">
              Data &amp; Refresh
            </h2>
            <p className="font-body text-body-sm text-text-muted-light mt-1">
              {companies.length} Indian stocks synced via Yahoo Finance (yfinance).
            </p>
          </div>
          <div className="flex flex-col gap-2">
            <button
              type="button"
              onClick={handleSyncYfinance}
              disabled={Boolean(busyMsg)}
              className="px-3.5 py-2 rounded-button bg-surface text-pure-white font-label text-label-sm hover:bg-surface-charcoal disabled:opacity-50"
            >
              Refresh Live NSE Prices
            </button>
            <label className="cursor-pointer px-3.5 py-2 rounded-button bg-surface-highlight text-on-surface-highlight border border-surface/20 font-label text-label-sm text-center hover:bg-pure-white">
              <span>Upload Custom CSV / PDF</span>
              <input
                type="file"
                multiple
                accept=".csv,.json,.txt,.md,.pdf"
                onChange={handleFileUpload}
                className="sr-only"
              />
            </label>
          </div>
        </article>
      </section>
    </StitchShell>
  );
}
