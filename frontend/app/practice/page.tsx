"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Loader2, ShieldCheck } from "lucide-react";
import { api, type CompanySummary, type PortfolioSummary } from "@/lib/api";
import { formatINR } from "@/lib/format";
import { formatPctMove, getDisplayCompanyName } from "@/lib/companyData";
import { PageFooter, TopBar } from "@/components/TopBar";

export default function PracticePage() {
  const [portfolio, setPortfolio] = useState<PortfolioSummary | null>(null);
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [selectedTicker, setSelectedTicker] = useState("");
  const [quantity, setQuantity] = useState("5");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [p, c] = await Promise.all([api.portfolio(), api.companies()]);
      setPortfolio(p);
      const list = c.companies || [];
      setCompanies(list);
      setSelectedTicker((prev) => prev || list[0]?.company_id || "RELIANCE");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load your practice money."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleTrade = async (action: "buy" | "sell") => {
    const qty = Number(quantity);
    if (!selectedTicker) {
      setError("Please pick a company first.");
      return;
    }
    if (!Number.isFinite(qty) || qty <= 0) {
      setError("Please enter at least 1 share.");
      return;
    }

    setSubmitting(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await api.tradePortfolio({
        company_id: selectedTicker,
        action,
        quantity: qty,
      });
      setPortfolio(updated);
      setMessage(
        `${action === "buy" ? "Bought" : "Sold"} ${qty} practice shares of ${getDisplayCompanyName(selectedTicker)}.`
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not complete that practice trade."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const maxDropPct = portfolio ? Math.abs(portfolio.current_drawdown_pct * 100) : 0;
  const maxLimitPct = portfolio ? Math.round(portfolio.limits.max_drawdown_pct * 100) : 15;
  const maxOneCompanyPct = portfolio
    ? Math.round(portfolio.limits.max_position_weight * 100)
    : 25;

  return (
    <div className="min-h-screen bg-surface text-pure-white">
      <TopBar />

      <main className="mx-auto max-w-[1100px] px-4 pt-10 pb-16 sm:px-6">
        <div className="mb-8">
          <h1 className="font-headline text-3xl font-bold tracking-tight text-pure-white sm:text-4xl">
            My practice money
          </h1>
          <p className="mt-2 text-base text-text-secondary">
            Practise investing with fake Indian rupees. Nothing here uses real bank money.
          </p>
        </div>

        {loading ? (
          <div className="space-y-4">
            <div className="h-32 animate-pulse rounded-3xl border border-divider bg-surface-dark" />
            <div className="h-44 animate-pulse rounded-3xl border border-divider bg-surface-dark" />
          </div>
        ) : portfolio ? (
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_300px] lg:items-start">
            <div className="min-w-0 space-y-8">
              {/* What you own: name + price + % only */}
              <section aria-labelledby="own-heading" className="space-y-3">
                <h2
                  id="own-heading"
                  className="text-sm font-semibold uppercase tracking-wider text-text-secondary"
                >
                  What you own
                </h2>

                {portfolio.positions.length === 0 ? (
                  <div className="rounded-3xl border border-divider bg-surface-dark p-6 text-sm text-text-secondary">
                    You have not bought any practice shares yet. Use the box below to try buying your first company.
                  </div>
                ) : (
                  <ul className="divide-y divide-divider overflow-hidden rounded-3xl border border-divider bg-surface-dark">
                    {portfolio.positions.map((pos) => {
                      const pct = pos.unrealized_pnl_pct * 100;
                      const isUp = pct >= 0;
                      return (
                        <li key={pos.position_id}>
                          <Link
                            href={`/company/${encodeURIComponent(pos.company_id)}`}
                            className="flex items-center justify-between gap-4 px-5 py-4 hover:bg-surface-charcoal/80 transition-colors"
                          >
                            <span className="font-medium text-pure-white">
                              {getDisplayCompanyName(pos.company_id)}
                            </span>
                            <span className="flex shrink-0 items-center gap-4 tabular-nums">
                              <span className="font-semibold text-pure-white">
                                {formatINR(pos.current_price)}
                              </span>
                              <span
                                className={`min-w-[68px] text-right text-sm font-medium ${
                                  isUp ? "text-[#4ADE80]" : "text-[#F87171]"
                                }`}
                              >
                                {formatPctMove(pct)}
                              </span>
                            </span>
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </section>

              {/* Practice trade box */}
              <section
                aria-labelledby="trade-box-heading"
                className="rounded-3xl border border-divider bg-surface-dark p-6 space-y-4"
              >
                <div>
                  <h2
                    id="trade-box-heading"
                    className="font-headline text-lg font-bold text-pure-white"
                  >
                    Practice trade
                  </h2>
                  <p className="mt-1 text-xs text-text-secondary">
                    You can put at most {maxOneCompanyPct}% of your practice money in one company.
                  </p>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="practice-company"
                      className="block text-xs font-medium text-pure-white"
                    >
                      Company
                    </label>
                    <select
                      id="practice-company"
                      value={selectedTicker}
                      onChange={(e) => setSelectedTicker(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-divider bg-surface-secondary px-3.5 py-2.5 text-sm text-pure-white focus:border-pure-white focus:outline-none"
                    >
                      {companies.map((c) => (
                        <option key={c.company_id} value={c.company_id}>
                          {getDisplayCompanyName(c.company_id)} ({c.company_id})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="practice-qty"
                      className="block text-xs font-medium text-pure-white"
                    >
                      Number of shares
                    </label>
                    <input
                      id="practice-qty"
                      type="number"
                      min={1}
                      step={1}
                      value={quantity}
                      onChange={(e) => setQuantity(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-divider bg-surface-secondary px-3.5 py-2.5 text-sm text-pure-white focus:border-pure-white focus:outline-none"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => handleTrade("buy")}
                    className="inline-flex items-center gap-2 rounded-xl bg-surface-highlight px-5 py-2.5 text-sm font-semibold text-on-surface-highlight hover:opacity-95 disabled:opacity-50"
                  >
                    {submitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                    Buy (practice)
                  </button>
                  <button
                    type="button"
                    disabled={submitting}
                    onClick={() => handleTrade("sell")}
                    className="rounded-xl border border-divider bg-surface-secondary px-5 py-2.5 text-sm font-semibold text-pure-white hover:bg-surface-charcoal disabled:opacity-50"
                  >
                    Sell (practice)
                  </button>
                </div>

                {message && (
                  <div
                    role="status"
                    className="flex items-center gap-2 rounded-2xl border border-[#4ADE80]/40 bg-[#4ADE80]/10 px-4 py-3 text-sm text-[#86EFAC]"
                  >
                    <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{message}</span>
                  </div>
                )}

                {error && (
                  <div
                    role="alert"
                    className="rounded-2xl border border-[#F87171]/40 bg-[#F87171]/10 px-4 py-3 text-sm text-[#FCA5A5]"
                  >
                    {error}
                  </div>
                )}
              </section>
            </div>

            {/* Quiet right summary rail */}
            <aside className="space-y-4 lg:sticky lg:top-20">
              <section
                aria-labelledby="worth-heading"
                className="rounded-2xl border border-divider/70 bg-surface-dark/50 p-5"
              >
                <h2
                  id="worth-heading"
                  className="text-xs font-medium uppercase tracking-wider text-text-secondary"
                >
                  What your practice money is worth
                </h2>
                <div className="mt-2 text-2xl font-semibold text-pure-white tabular-nums">
                  {formatINR(portfolio.total_value, { decimals: 0 })}
                </div>
                <div className="mt-0.5 text-xs text-text-secondary tabular-nums">
                  Total change: {formatPctMove(portfolio.total_return_pct * 100)}
                </div>
                <div className="mt-4 space-y-1.5 border-t border-divider/60 pt-3 text-xs text-text-secondary">
                  <div className="flex items-center justify-between">
                    <span>Free cash</span>
                    <span className="font-medium text-pure-white/90 tabular-nums">
                      {formatINR(portfolio.cash_balance, { decimals: 0 })}
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>In companies</span>
                    <span className="font-medium text-pure-white/90 tabular-nums">
                      {formatINR(portfolio.invested_value, { decimals: 0 })}
                    </span>
                  </div>
                </div>
              </section>

              <section
                aria-labelledby="lose-heading"
                className="rounded-2xl border border-divider/70 bg-surface-dark/50 p-5 space-y-2.5"
              >
                <h2
                  id="lose-heading"
                  className="text-xs font-medium uppercase tracking-wider text-text-secondary"
                >
                  Most you could lose
                </h2>
                <p className="text-xs leading-5 text-text-secondary">
                  So far, your practice money is{" "}
                  <strong className="text-pure-white/90">{maxDropPct.toFixed(1)}%</strong> below its highest point.
                  Warnings trigger at{" "}
                  <strong className="text-pure-white/90">{maxLimitPct}%</strong>, and single companies cap at{" "}
                  <strong className="text-pure-white/90">{maxOneCompanyPct}%</strong>.
                </p>

                {portfolio.warnings && portfolio.warnings.length > 0 ? (
                  <ul className="space-y-1.5 pt-1">
                    {portfolio.warnings.map((w, i) => (
                      <li
                        key={i}
                        className="flex items-start gap-2 rounded-xl border border-[#FBBF24]/30 bg-[#FBBF24]/10 px-3 py-2 text-xs text-[#FDE68A]"
                      >
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>{w}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <div className="inline-flex items-center gap-1.5 text-xs text-text-secondary">
                    <ShieldCheck className="h-3.5 w-3.5 text-[#4ADE80]/80" aria-hidden="true" />
                    <span>All safety limits look healthy.</span>
                  </div>
                )}
              </section>
            </aside>
          </div>
        ) : (
          <div
            role="alert"
            className="rounded-3xl border border-[#F87171]/40 bg-surface-dark p-6 text-sm text-[#FCA5A5]"
          >
            {error || "Could not load your practice account."}
          </div>
        )}
      </main>

      <PageFooter />
    </div>
  );
}
