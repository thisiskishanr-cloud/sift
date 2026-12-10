"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, BrierEvaluation, CompanySummary, ForecastItem } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { StitchShell, useExplanationMode } from "@/components/StitchShell";

function ForecastPlainExplanation({
  forecast,
  brier,
}: {
  forecast: ForecastItem | null;
  brier: BrierEvaluation | null;
}) {
  const mode = useExplanationMode();
  if (mode !== "simple" || !forecast) return null;
  const outPct = Math.round(forecast.prob_outperform * 100);
  const neuPct = Math.round(forecast.prob_neutral * 100);
  const undPct = Math.round(forecast.prob_underperform * 100);

  return (
    <section
      aria-label="Plain-Language Forecast Guide"
      className="rounded-container bg-surface-charcoal border border-divider p-5 flex flex-col gap-2"
    >
      <span className="font-mono text-mono-sm text-pure-white">
        PLAIN-LANGUAGE TAKEAWAY (SIMPLE MODE)
      </span>
      <p className="font-body text-body-md text-pure-white">
        Over the next {forecast.horizon_days} days, our research estimates a{" "}
        <strong>{outPct}% chance</strong> {forecast.company_id} beats the market benchmark, a{" "}
        <strong>{neuPct}% chance</strong> it moves roughly in line, and a{" "}
        <strong>{undPct}% chance</strong> it trails.
      </p>
      <p className="font-body text-body-sm text-text-secondary">
        Accuracy check (Brier score): 0.00 means perfect probability calls and lower is better
        {brier && brier.resolved_count > 0 && brier.mean_brier_score !== null
          ? ` — current average across ${brier.resolved_count} resolved call(s) is ${brier.mean_brier_score.toFixed(3)}.`
          : " — scores appear once real outcomes are resolved."}
      </p>
    </section>
  );
}

const HORIZONS = [
  { days: 7, label: "7D" },
  { days: 30, label: "30D HORIZON" },
  { days: 90, label: "90D" },
] as const;

export default function ForecastsPage() {
  const [horizonDays, setHorizonDays] = useState<number>(30);
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [selectedCompany, setSelectedCompany] = useState<string>("");
  const [forecasts, setForecasts] = useState<ForecastItem[]>([]);
  const [brier, setBrier] = useState<BrierEvaluation | null>(null);
  const [chartData, setChartData] = useState<
    Array<{ date: string; historical?: number; estimated?: number }>
  >([]);
  const [splitDate, setSplitDate] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (cid?: string) => {
    try {
      setError(null);
      const [compRes, fcRes, brRes] = await Promise.all([
        api.companies(),
        api.forecasts(cid || undefined),
        api.brierEvaluation(),
      ]);
      setCompanies(compRes.companies);
      setForecasts(fcRes.forecasts);
      setBrier(brRes);

      const targetId =
        cid ||
        fcRes.forecasts.find((f) => f.is_active)?.company_id ||
        fcRes.forecasts[0]?.company_id ||
        compRes.companies.find((c) => c.last_researched_at)?.company_id ||
        compRes.companies[0]?.company_id ||
        "";
      if (targetId && !cid) setSelectedCompany(targetId);

      if (targetId) {
        const det = await api.companyDetail(targetId).catch(() => null);
        if (det && det.market_records.length > 0) {
          const hist = det.market_records.map((r) => ({
            date: r.trade_date,
            historical: r.close_price,
          }));
          const last = det.market_records[det.market_records.length - 1];
          setSplitDate(last.trade_date);
          const activeFc = fcRes.forecasts.find((f) => f.company_id === targetId && f.is_active);
          const drift = activeFc?.expected_relative_return ?? (activeFc ? (activeFc.prob_outperform - activeFc.prob_underperform) * 0.06 : 0);
          const estMid = Math.round(last.close_price * (1 + drift) * 100) / 100;
          setChartData([
            ...hist.slice(0, -1),
            { date: last.trade_date, historical: last.close_price, estimated: last.close_price },
            { date: `+${horizonDays}D EST`, estimated: estMid },
          ]);
        } else {
          setChartData([]);
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load forecasts.");
    }
  }, [horizonDays]);

  useEffect(() => {
    load(selectedCompany || undefined);
  }, [load, selectedCompany]);

  const handleGenerate = async () => {
    if (!selectedCompany) return;
    try {
      setBusy(true);
      setError(null);
      await api.runResearch(selectedCompany, horizonDays, true);
      await load(selectedCompany);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to generate forecast.");
    } finally {
      setBusy(false);
    }
  };

  const handleResolve = async (
    forecast_id: string,
    actual_class: "outperform" | "neutral" | "underperform"
  ) => {
    try {
      setBusy(true);
      setError(null);
      await api.resolveForecast({ forecast_id, actual_class });
      await load(selectedCompany || undefined);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to resolve forecast.");
    } finally {
      setBusy(false);
    }
  };

  const activeForecast =
    forecasts.find((f) => f.company_id === selectedCompany && f.is_active) || forecasts[0] || null;

  return (
    <StitchShell
      title="Forecasts"
      subtitle="COMPANY PROBABILITY MODEL • HISTORICAL VS ESTIMATED"
      headerRight={
        <div className="flex flex-wrap items-center gap-2">
          {companies.length > 0 && (
            <select
              aria-label="Select company"
              value={selectedCompany}
              onChange={(e) => setSelectedCompany(e.target.value)}
              className="px-3 py-1.5 rounded-button bg-surface-charcoal border border-divider font-mono text-mono-sm text-pure-white"
            >
              {companies.map((c) => (
                <option key={c.company_id} value={c.company_id}>
                  {c.code}
                </option>
              ))}
            </select>
          )}
          <div className="inline-flex items-center gap-1 p-1 rounded-button bg-surface-charcoal border border-divider">
            {HORIZONS.map((h) => (
              <button
                key={h.days}
                type="button"
                onClick={() => setHorizonDays(h.days)}
                className={
                  horizonDays === h.days
                    ? "px-3 py-1.5 rounded-label bg-surface-highlight text-on-surface-highlight font-mono text-mono-sm font-medium"
                    : "px-3 py-1.5 rounded-label font-mono text-mono-sm text-text-secondary hover:text-pure-white"
                }
              >
                {h.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={handleGenerate}
            disabled={busy || !selectedCompany}
            className="px-3.5 py-2 rounded-button bg-primary text-on-primary font-label text-label-sm hover:bg-pure-white disabled:opacity-50"
          >
            {busy ? "Generating..." : "Run Forecast"}
          </button>
        </div>
      }
    >
      {error && (
        <div role="alert" className="rounded-card bg-surface-charcoal border border-border p-4 text-body-sm text-pure-white">
          {error}
        </div>
      )}

      {/* Main Company Forecast Card + Probability Distribution */}
      <section className="grid grid-cols-1 xl:grid-cols-12 gap-4 md:gap-5 items-stretch">
        {/* Historical vs Estimated Trajectory Chart */}
        <article className="xl:col-span-8 rounded-container bg-surface-raised text-on-surface-raised p-5 md:p-6 border border-pure-white/30 flex flex-col justify-between gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-headline text-headline-md text-on-surface-raised">
                Company Forecast — {activeForecast ? activeForecast.company_id : selectedCompany || "Select Entity"}
              </h2>
              <p className="font-mono text-mono-sm text-text-muted-light">
                Solid: Historical Close • Dashed: Estimated {horizonDays}-Day Trajectory
              </p>
            </div>
            <span className="px-3 py-1 rounded-label bg-surface text-pure-white font-mono text-mono-sm">
              HORIZON: {activeForecast ? activeForecast.horizon_days : horizonDays} DAYS
            </span>
          </div>

          <div className="rounded-card bg-surface-highlight/60 border border-surface/15 p-4">
            {chartData.length > 0 ? (
              <div className="w-full h-56" aria-label="Historical vs Estimated Future Trajectory">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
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
                    {splitDate && (
                      <ReferenceLine x={splitDate} stroke="#171717" strokeDasharray="4 4" />
                    )}
                    <Line
                      type="monotone"
                      dataKey="historical"
                      name="Historical Close"
                      stroke="#171717"
                      strokeWidth={3}
                      dot={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="estimated"
                      name="Estimated Trajectory"
                      stroke="#171717"
                      strokeWidth={2.5}
                      strokeDasharray="6 5"
                      dot={{ r: 4, fill: "#171717" }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="h-56 flex items-center justify-center text-body-sm text-text-muted-light">
                No historical price bars available for this entity.
              </div>
            )}
          </div>
        </article>

        {/* Rise / Stable / Fall Probability Breakdown */}
        <article className="xl:col-span-4 rounded-container bg-surface-charcoal border border-divider p-5 md:p-6 flex flex-col justify-between gap-5">
          <div>
            <h2 className="font-headline text-title-md text-pure-white">
              Probability Distribution
            </h2>
            <p className="font-body text-body-sm text-text-secondary mt-1">
              {activeForecast
                ? `Version v${activeForecast.version} • Confidence: ${(activeForecast.confidence * 100).toFixed(0)}%`
                : "Run forecast to generate calibrated probabilities"}
            </p>
          </div>

          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <div className="flex justify-between font-mono text-mono-md">
                <span className="text-pure-white">▲ Outperform (Rise)</span>
                <span className="text-pure-white tabular-nums">
                  {activeForecast ? `${(activeForecast.prob_outperform * 100).toFixed(1)}%` : "—"}
                </span>
              </div>
              <div className="w-full h-3 rounded-full bg-surface-dark overflow-hidden">
                <div
                  className="h-full bg-pure-white rounded-full"
                  style={{ width: `${(activeForecast?.prob_outperform ?? 0) * 100}%` }}
                />
              </div>
            </div>

            <div className="flex flex-col gap-1.5">
              <div className="flex justify-between font-mono text-mono-md">
                <span className="text-silver-grey">— Neutral (Stable)</span>
                <span className="text-silver-grey tabular-nums">
                  {activeForecast ? `${(activeForecast.prob_neutral * 100).toFixed(1)}%` : "—"}
                </span>
              </div>
              <div className="w-full h-3 rounded-full bg-surface-dark overflow-hidden">
                <div
                  className="h-full bg-silver-grey rounded-full"
                  style={{ width: `${(activeForecast?.prob_neutral ?? 0) * 100}%` }}
                />
              </div>
            </div>

            <div className="flex flex-col gap-1.5">
              <div className="flex justify-between font-mono text-mono-md">
                <span className="text-text-secondary">▼ Underperform (Fall)</span>
                <span className="text-text-secondary tabular-nums">
                  {activeForecast ? `${(activeForecast.prob_underperform * 100).toFixed(1)}%` : "—"}
                </span>
              </div>
              <div className="w-full h-3 rounded-full bg-surface-dark overflow-hidden">
                <div
                  className="h-full bg-surface-mid rounded-full"
                  style={{ width: `${(activeForecast?.prob_underperform ?? 0) * 100}%` }}
                />
              </div>
            </div>
          </div>

          <div className="rounded-widget bg-surface-dark border border-divider p-3.5 flex flex-col gap-2">
            <span className="font-mono text-mono-sm text-text-secondary">MODEL VALIDATION (BRIER)</span>
            <p className="font-body text-body-sm text-pure-white tabular-nums">
              {brier && brier.resolved_count > 0
                ? `Mean Brier: ${brier.mean_brier_score?.toFixed(4)} • Accuracy: ${((brier.directional_accuracy ?? 0) * 100).toFixed(1)}% (${brier.resolved_count} resolved)`
                : "No resolved outcomes yet. Resolve a forecast below to compute Brier score."}
            </p>
            {activeForecast && !activeForecast.outcome_id && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {(["outperform", "neutral", "underperform"] as const).map((cls) => (
                  <button
                    key={cls}
                    type="button"
                    disabled={busy}
                    onClick={() => handleResolve(activeForecast.forecast_id, cls)}
                    className="px-2.5 py-1 rounded-label bg-surface-charcoal border border-divider font-mono text-mono-sm text-pure-white hover:bg-surface-mid capitalize"
                  >
                    Resolve: {cls}
                  </button>
                ))}
              </div>
            )}
          </div>
        </article>
      </section>

      {/* Evidence, Historical Performance & Risk Factors */}
      <ForecastPlainExplanation forecast={activeForecast} brier={brier} />
      <section className="grid grid-cols-1 md:grid-cols-3 gap-4 md:gap-5 items-stretch">
        <article className="rounded-card bg-surface-charcoal border border-divider p-5 flex flex-col gap-2">
          <h3 className="font-title text-title-sm text-pure-white">Forecast Rationale</h3>
          <p className="font-body text-body-sm text-text-secondary">
            {activeForecast?.rationale || "No rationale generated yet."}
          </p>
        </article>
        <article className="rounded-card bg-surface-charcoal border border-divider p-5 flex flex-col gap-2">
          <h3 className="font-title text-title-sm text-pure-white">Supporting Evidence</h3>
          <p className="font-body text-body-sm text-text-secondary">
            {activeForecast
              ? `${activeForecast.supporting_evidence.length} verified claim(s) linked • Forecast issued ${formatIST(activeForecast.forecast_date)}`
              : "No supporting claims linked yet."}
          </p>
        </article>
        <article className="rounded-card bg-surface-charcoal border border-divider p-5 flex flex-col gap-2">
          <h3 className="font-title text-title-sm text-pure-white">Key Risk Factors</h3>
          <p className="font-body text-body-sm text-text-secondary">
            {activeForecast?.uncertainty_note || "Uncertainties will appear after running the Judge Agent."}
          </p>
        </article>
      </section>

      {/* Mandatory Forecast Disclaimer */}
      <aside
        aria-label="Forecast Disclaimer"
        className="rounded-card bg-surface-secondary border border-divider px-5 py-4 flex items-center gap-3"
      >
        <span className="material-symbols-outlined text-[20px] text-text-secondary shrink-0" aria-hidden="true">
          info
        </span>
        <p className="font-body text-body-sm text-text-secondary">
          AI forecasts are estimates based on available information. They are not guaranteed outcomes.
        </p>
      </aside>
    </StitchShell>
  );
}
