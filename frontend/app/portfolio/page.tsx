"use client";

import React, { useCallback, useEffect, useState } from "react";
import { api, CompanySummary, PortfolioSummary } from "@/lib/api";
import { formatINR, formatINRCompact, formatIST } from "@/lib/format";
import { StitchShell, useExplanationMode } from "@/components/StitchShell";

function PortfolioPlainExplainer({
  maxPos,
  maxSector,
  maxDrawdown,
}: {
  maxPos: number;
  maxSector: number;
  maxDrawdown: number;
}) {
  const mode = useExplanationMode();
  if (mode !== "simple") return null;
  return (
    <section
      aria-label="Plain-Language Risk Guardrails"
      className="rounded-card bg-surface-charcoal border border-divider px-5 py-3.5 flex flex-col gap-1"
    >
      <span className="font-mono text-mono-sm text-pure-white">
        HOW RISK LIMITS PROTECT YOU (SIMPLE MODE)
      </span>
      <p className="font-body text-body-sm text-text-secondary">
        This simulated paper portfolio automatically blocks any order that puts more than{" "}
        <strong>{(maxPos * 100).toFixed(0)}%</strong> into one company or more than{" "}
        <strong>{(maxSector * 100).toFixed(0)}%</strong> into one sector, and tracks a{" "}
        <strong>{(maxDrawdown * 100).toFixed(0)}%</strong> drawdown limit so one surprise does not overwhelm the desk.
      </p>
    </section>
  );
}

export default function PortfolioPage() {
  const [portfolio, setPortfolio] = useState<PortfolioSummary | null>(null);
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [tradeModalOpen, setTradeModalOpen] = useState(false);

  const [tradeCompany, setTradeCompany] = useState("");
  const [tradeAction, setTradeAction] = useState<"buy" | "sell">("buy");
  const [tradeQty, setTradeQty] = useState("25");
  const [error, setError] = useState<string | null>(null);
  const [modalError, setModalError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setError(null);
      const [pf, comp] = await Promise.all([api.portfolio(), api.companies()]);
      setPortfolio(pf);
      setCompanies(comp.companies);
      if (!tradeCompany && comp.companies.length > 0) {
        setTradeCompany(comp.companies[0].company_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load paper portfolio.");
    }
  }, [tradeCompany]);

  useEffect(() => {
    load();
  }, [load]);

  const handleTrade = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tradeCompany) return;
    try {
      setBusy(true);
      setModalError(null);
      const updated = await api.tradePortfolio({
        company_id: tradeCompany,
        action: tradeAction,
        quantity: Number(tradeQty),
      });
      setPortfolio(updated);
      setTradeModalOpen(false);
    } catch (err) {
      setModalError(err instanceof Error ? err.message : "Order rejected by backend risk engine.");
    } finally {
      setBusy(false);
    }
  };

  const totalPnl = portfolio
    ? portfolio.total_value - portfolio.initial_capital
    : 0;

  return (
    <StitchShell
      title="Portfolio"
      subtitle="SIMULATED PAPER DESK • INDIAN RUPEE (INR)"
      headerRight={
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono text-mono-sm px-3 py-1.5 rounded-full bg-surface-charcoal border border-divider text-pure-white">
            PAPER TRADING ONLY
          </span>
          <span className="font-mono text-mono-sm px-3 py-1.5 rounded-full bg-surface-charcoal border border-divider text-pure-white">
            CURRENCY: INR (₹)
          </span>
          <button
            type="button"
            onClick={() => setTradeModalOpen(true)}
            disabled={companies.length === 0}
            className="px-4 py-2 rounded-button bg-primary text-on-primary font-label text-label-lg hover:bg-pure-white disabled:opacity-50"
          >
            Simulate Order
          </button>
        </div>
      }
    >
      {error && (
        <div role="alert" className="rounded-card bg-surface-charcoal border border-border p-4 text-body-sm text-pure-white">
          {error}
        </div>
      )}

      {portfolio?.warnings?.length ? (
        <div className="rounded-card bg-surface-charcoal border border-border p-4 font-body text-body-sm text-pure-white">
          <strong>Risk Warnings:</strong> {portfolio.warnings.join(" • ")}
        </div>
      ) : null}

      {portfolio && (
        <>
          <PortfolioPlainExplainer
            maxPos={portfolio.limits.max_position_weight}
            maxSector={portfolio.limits.max_sector_weight}
            maxDrawdown={portfolio.limits.max_drawdown_pct}
          />
          {/* Top 4 Modular Summary Cards */}
          <section
            aria-label="Portfolio Summary"
            className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 items-stretch"
          >
            <article className="rounded-card bg-surface-highlight text-on-surface-highlight p-5 border border-pure-white/40 flex flex-col justify-between gap-2">
              <span className="font-mono text-mono-sm text-text-muted-light">
                TOTAL PORTFOLIO VALUE
              </span>
              <p className="font-display text-headline-lg tabular-nums">
                {formatINRCompact(portfolio.total_value)}
              </p>
              <span className="font-mono text-mono-sm text-text-muted-light tabular-nums">
                {formatINR(portfolio.total_value)}
              </span>
            </article>

            <article className="rounded-card bg-surface-raised text-on-surface-raised p-5 border border-pure-white/30 flex flex-col justify-between gap-2">
              <span className="font-mono text-mono-sm text-text-muted-light">
                INVESTED AMOUNT
              </span>
              <p className="font-display text-headline-lg tabular-nums">
                {formatINR(portfolio.invested_value, { decimals: 0 })}
              </p>
              <span className="font-mono text-mono-sm text-text-muted-light">
                Across {portfolio.positions.length} equity position(s)
              </span>
            </article>

            <article className="rounded-card bg-surface-raised text-on-surface-raised p-5 border border-pure-white/30 flex flex-col justify-between gap-2">
              <span className="font-mono text-mono-sm text-text-muted-light">
                AVAILABLE CASH
              </span>
              <p className="font-display text-headline-lg tabular-nums">
                {formatINR(portfolio.cash_balance, { decimals: 0 })}
              </p>
              <span className="font-mono text-mono-sm text-text-muted-light">
                Cash Weight: {(portfolio.cash_weight * 100).toFixed(1)}%
              </span>
            </article>

            <article className="rounded-card bg-surface-charcoal text-pure-white p-5 border border-divider flex flex-col justify-between gap-2">
              <span className="font-mono text-mono-sm text-text-secondary">
                TOTAL PROFIT &amp; LOSS
              </span>
              <p className="font-display text-headline-lg tabular-nums">
                {totalPnl >= 0 ? `▲ ${formatINR(totalPnl, { decimals: 0, signed: true })}` : `▼ ${formatINR(totalPnl, { decimals: 0 })}`}
              </p>
              <span className="font-mono text-mono-sm text-pure-white tabular-nums">
                {(portfolio.total_return_pct * 100).toFixed(2)}% Overall • DD {(portfolio.current_drawdown_pct * 100).toFixed(2)}%
              </span>
            </article>
          </section>

          {/* Holdings Table + Asset Distribution & Stress Scenarios */}
          <section className="grid grid-cols-1 xl:grid-cols-12 gap-4 md:gap-5 items-stretch">
            <article className="xl:col-span-8 rounded-container bg-surface-charcoal border border-divider p-5 md:p-6 flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <h2 className="font-headline text-title-md text-pure-white">Holdings</h2>
                <span className="font-mono text-mono-sm text-text-secondary">
                  MAX POS {(portfolio.limits.max_position_weight * 100).toFixed(0)}% • MAX SECTOR {(portfolio.limits.max_sector_weight * 100).toFixed(0)}%
                </span>
              </div>

              <div className="w-full overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-divider text-text-secondary">
                      <th scope="col" className="py-3 pr-4 font-label text-label-sm uppercase">
                        Stock
                      </th>
                      <th scope="col" className="py-3 px-4 font-label text-label-sm uppercase text-right">
                        Qty
                      </th>
                      <th scope="col" className="py-3 px-4 font-label text-label-sm uppercase text-right">
                        Avg Price
                      </th>
                      <th scope="col" className="py-3 px-4 font-label text-label-sm uppercase text-right">
                        Current Value
                      </th>
                      <th scope="col" className="py-3 pl-4 font-label text-label-sm uppercase text-right">
                        P&amp;L
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-divider">
                    {portfolio.positions.length > 0 ? (
                      portfolio.positions.map((pos) => (
                        <tr key={pos.position_id}>
                          <td className="py-3.5 pr-4 font-mono text-mono-md text-pure-white">
                            {pos.company_id}
                          </td>
                          <td className="py-3.5 px-4 font-mono text-mono-md text-text-secondary text-right tabular-nums">
                            {pos.quantity}
                          </td>
                          <td className="py-3.5 px-4 font-mono text-mono-md text-text-secondary text-right tabular-nums">
                            {formatINR(pos.avg_cost)}
                          </td>
                          <td className="py-3.5 px-4 font-mono text-mono-md text-pure-white text-right tabular-nums">
                            {formatINR(pos.market_value, { decimals: 0 })}
                          </td>
                          <td className="py-3.5 pl-4 font-mono text-mono-md text-pure-white text-right tabular-nums">
                            {pos.unrealized_pnl >= 0
                              ? `▲ ${formatINR(pos.unrealized_pnl, { decimals: 0, signed: true })}`
                              : `▼ ${formatINR(pos.unrealized_pnl, { decimals: 0 })}`}
                          </td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td colSpan={5} className="py-6 text-center font-body text-body-sm text-text-secondary">
                          No open equity holdings. Portfolio is 100% cash.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </article>

            {/* Asset Distribution + Stress Scenarios */}
            <div className="xl:col-span-4 flex flex-col gap-4 md:gap-5">
              <article className="rounded-container bg-surface-raised text-on-surface-raised border border-pure-white/30 p-5 flex flex-col gap-4">
                <h2 className="font-headline text-title-md text-on-surface-raised">
                  Asset Distribution
                </h2>
                <div className="flex flex-col gap-3">
                  {portfolio.sector_exposure.map((sec) => (
                    <div key={sec.sector}>
                      <div className="flex justify-between font-mono text-mono-sm mb-1">
                        <span>{sec.sector}</span>
                        <span className="tabular-nums">{(sec.weight * 100).toFixed(1)}%</span>
                      </div>
                      <div className="w-full h-2.5 rounded-full bg-surface/20 overflow-hidden">
                        <div
                          className="h-full bg-surface rounded-full"
                          style={{ width: `${Math.min(100, sec.weight * 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                  <div>
                    <div className="flex justify-between font-mono text-mono-sm mb-1">
                      <span>Cash &amp; Liquid</span>
                      <span className="tabular-nums">{(portfolio.cash_weight * 100).toFixed(1)}%</span>
                    </div>
                    <div className="w-full h-2.5 rounded-full bg-surface/20 overflow-hidden">
                      <div
                        className="h-full bg-text-muted-light rounded-full"
                        style={{ width: `${Math.min(100, portfolio.cash_weight * 100)}%` }}
                      />
                    </div>
                  </div>
                </div>
              </article>

              <article className="rounded-container bg-surface-charcoal border border-divider p-5 flex flex-col gap-3">
                <h2 className="font-headline text-title-md text-pure-white">
                  Stress Scenarios &amp; Snapshots
                </h2>
                <div className="flex flex-col divide-y divide-divider font-body text-body-sm">
                  {portfolio.stress_scenarios.map((s) => (
                    <div key={s.scenario} className="py-2.5 flex items-center justify-between gap-2">
                      <div>
                        <p className="font-mono text-mono-sm text-pure-white">{s.scenario}</p>
                        <p className="text-text-secondary">
                          Post-shock: {formatINR(s.post_shock_value, { decimals: 0 })}
                        </p>
                      </div>
                      <span className="font-mono text-mono-sm text-pure-white tabular-nums">
                        {formatINR(s.estimated_impact, { decimals: 0 })}
                      </span>
                    </div>
                  ))}
                  {portfolio.snapshots.slice(-1).map((snap, idx) => (
                    <div key={idx} className="pt-2.5 font-mono text-mono-sm text-text-secondary">
                      Last Snapshot: {formatIST(snap.snapshot_date)}
                    </div>
                  ))}
                </div>
              </article>
            </div>
          </section>
        </>
      )}

      {/* Simulate Paper Order Modal */}
      {tradeModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="trade-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-surface/80 p-4"
        >
          <div className="rounded-container bg-surface-charcoal text-on-surface-charcoal border border-border p-6 max-w-md w-full shadow-2xl">
            <header className="flex items-start justify-between gap-4 pb-4 border-b border-divider">
              <div>
                <h2 id="trade-modal-title" className="font-headline text-title-md text-pure-white">
                  Simulate Paper Order
                </h2>
                <p className="font-body text-body-sm text-text-secondary mt-1">
                  Validated against server-side position, sector, cash &amp; drawdown limits.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setTradeModalOpen(false)}
                aria-label="Close dialog"
                className="inline-flex items-center justify-center w-9 h-9 rounded-full bg-surface-dark text-pure-white"
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  close
                </span>
              </button>
            </header>
            <form onSubmit={handleTrade} className="py-4 flex flex-col gap-4">
              {modalError && (
                <div role="alert" className="rounded-button bg-surface-dark border border-border px-3 py-2 text-body-sm text-pure-white">
                  {modalError}
                </div>
              )}
              <div>
                <label htmlFor="pf-company" className="block font-label text-label-sm text-text-secondary mb-1">
                  Company
                </label>
                <select
                  id="pf-company"
                  value={tradeCompany}
                  onChange={(e) => setTradeCompany(e.target.value)}
                  className="w-full px-3 py-2 rounded-button bg-surface-dark border border-divider text-pure-white font-mono text-mono-sm"
                >
                  {companies.map((c) => (
                    <option key={c.company_id} value={c.company_id}>
                      {c.code} ({c.sector})
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="pf-action" className="block font-label text-label-sm text-text-secondary mb-1">
                    Side
                  </label>
                  <select
                    id="pf-action"
                    value={tradeAction}
                    onChange={(e) => setTradeAction(e.target.value as "buy" | "sell")}
                    className="w-full px-3 py-2 rounded-button bg-surface-dark border border-divider text-pure-white font-mono text-mono-sm"
                  >
                    <option value="buy">Buy</option>
                    <option value="sell">Sell</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="pf-qty" className="block font-label text-label-sm text-text-secondary mb-1">
                    Quantity
                  </label>
                  <input
                    id="pf-qty"
                    type="number"
                    min="1"
                    required
                    value={tradeQty}
                    onChange={(e) => setTradeQty(e.target.value)}
                    className="w-full px-3 py-2 rounded-button bg-surface-dark border border-divider text-pure-white font-mono text-mono-sm"
                  />
                </div>
              </div>
              <p className="font-body text-body-xs text-text-secondary">
                Simulated paper trade only — no real money, live brokerage execution, or investment advice.
              </p>
              <button
                type="submit"
                disabled={busy}
                className="w-full py-2.5 rounded-button bg-primary text-on-primary font-label text-label-lg hover:bg-pure-white disabled:opacity-50"
              >
                {busy ? "Validating..." : "Execute Paper Order"}
              </button>
            </form>
          </div>
        </div>
      )}
    </StitchShell>
  );
}
