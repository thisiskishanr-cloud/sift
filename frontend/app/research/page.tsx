"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Play, RefreshCw, Search } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, CompanyDetail, CompanySummary } from "@/lib/api";
import { formatIstTimestamp } from "@/lib/format";
import { Card, EmptyState, ErrorBanner, PageHeader, StatusBadge } from "@/components/ui";

const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});

export default function ResearchDeskPage() {
  const [search, setSearch] = useState("");
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [detail, setDetail] = useState<CompanyDetail | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastRunId, setLastRunId] = useState<string | null>(null);

  const fetchCompanies = useCallback(async (query?: string) => {
    try {
      setError(null);
      const result = await api.companies(query);
      setCompanies(result.companies);
      if (!selectedId && result.companies.length > 0) {
        setSelectedId(result.companies[0].company_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load companies.");
    }
  }, [selectedId]);

  useEffect(() => {
    fetchCompanies(search);
  }, [fetchCompanies, search]);

  const loadDetail = useCallback(async (companyId: string) => {
    if (!companyId) return;
    try {
      setError(null);
      setDetail(null);
      setLastRunId(null);
      const result = await api.companyDetail(companyId);
      setDetail(result);
      if (result.research_sessions.length > 0) {
        setLastRunId(result.research_sessions[0].research_id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load company details.");
    }
  }, []);

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const handleRunResearch = async (forceRerun: boolean) => {
    if (!selectedId) return;
    try {
      setRunning(true);
      setError(null);
      const queued = await api.enqueueResearch(selectedId, 30, forceRerun);
      let job = await api.researchJob(queued.job_id);
      const deadline = Date.now() + 180_000;
      while (job.status === "queued" || job.status === "running") {
        if (Date.now() >= deadline) {
          throw new Error("Research is still running after three minutes. Check the research desk again shortly.");
        }
        await new Promise((resolve) => setTimeout(resolve, 1000));
        job = await api.researchJob(queued.job_id);
      }
      if (job.status === "failed") {
        throw new Error(job.error_message || "Research background job failed.");
      }
      if (!job.result?.research_id) {
        throw new Error("Research job completed without a research result.");
      }
      setLastRunId(job.result.research_id);
      await loadDetail(selectedId);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Research workflow failed.");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Company Research"
        subtitle="Understand a company from different perspectives."
      />
      {error && <ErrorBanner message={error} />}

      {companies.length === 0 ? (
        <EmptyState
          title="No companies available"
          description="Load a dataset or synthetic fixtures from the Overview Dashboard to begin researching companies."
        />
      ) : (
        <div className="flex flex-col gap-6">
          <Card>
            <label htmlFor="company-search" className="mb-2 block text-sm font-medium text-[#8EB69B]">
              Search for a company by name, code, or sector
            </label>
            <div className="flex flex-col gap-4 md:flex-row md:items-center">
              <div className="relative min-w-0 flex-1">
                <Search className="pointer-events-none absolute left-4 top-3.5 h-5 w-5 text-[#8EB69B]" aria-hidden="true" />
                <input
                  id="company-search"
                  type="search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search companies..."
                  className="w-full rounded-full border border-[#8EB69B]/25 bg-[#051F20]/75 py-3 pl-12 pr-4 text-sm text-[#DAF1DE] placeholder:text-[#8EB69B]/70"
                />
              </div>
              <button
                type="button"
                onClick={() => handleRunResearch(false)}
                disabled={!selectedId || running}
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-full bg-[#DAF1DE] px-6 py-3 text-sm font-semibold text-[#051F20] transition-transform hover:-translate-y-0.5 disabled:opacity-50"
              >
                <Play className="h-4 w-4" aria-hidden="true" />
                {running ? "Research running..." : "Start research"}
              </button>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <span className="mr-1 text-xs text-[#8EB69B]">Companies in your dataset:</span>
              {companies.slice(0, 8).map((company) => (
                <button
                  key={company.company_id}
                  type="button"
                  aria-pressed={company.company_id === selectedId}
                  onClick={() => setSelectedId(company.company_id)}
                  className={`rounded-full border px-3 py-1.5 text-xs transition-colors ${
                    company.company_id === selectedId
                      ? "border-[#DAF1DE]/50 bg-[#DAF1DE] font-semibold text-[#051F20]"
                      : "border-[#8EB69B]/25 bg-[#0B2B26] text-[#8EB69B] hover:text-[#DAF1DE]"
                  }`}
                >
                  {company.code}
                </button>
              ))}
            </div>
          </Card>

          {detail && (
            <>
              <Card className="liquid-glass-elevated">
                <div className="flex flex-col justify-between gap-5 md:flex-row md:items-center">
                  <div className="flex items-start gap-4">
                    <span className="inline-flex min-w-16 items-center justify-center rounded-2xl border border-[#8EB69B]/25 bg-[#051F20]/70 px-4 py-3 font-mono text-lg font-bold text-[#DAF1DE]">
                      {detail.company.code}
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-xl font-semibold text-[#DAF1DE]">{detail.company.sector}</h2>
                        <StatusBadge status="info" label={detail.company.is_fixture ? "Synthetic fixture" : "Dataset record"} />
                      </div>
                      <p className="mt-1 max-w-3xl text-sm leading-6 text-[#8EB69B]">{detail.company.description}</p>
                      <p className="mt-2 text-xs text-[#8EB69B]">
                        {detail.company.price_count} market records · {detail.company.doc_count} source documents
                      </p>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {lastRunId && (
                      <Link
                        href={`/debate?research_id=${encodeURIComponent(lastRunId)}`}
                        className="inline-flex items-center gap-2 rounded-full border border-[#8EB69B]/30 px-4 py-2.5 text-sm text-[#DAF1DE] transition-colors hover:bg-[#235347]"
                      >
                        Inspect agents
                      </Link>
                    )}
                    <button
                      type="button"
                      onClick={() => handleRunResearch(true)}
                      disabled={running}
                      className="inline-flex items-center gap-2 rounded-full border border-[#8EB69B]/30 bg-[#0B2B26] px-4 py-2.5 text-sm text-[#DAF1DE] transition-colors hover:bg-[#235347] disabled:opacity-50"
                    >
                      <RefreshCw className="h-4 w-4" aria-hidden="true" />
                      Force rerun
                    </button>
                  </div>
                </div>
              </Card>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
                <Card className="lg:col-span-7">
                  <div className="mb-4 flex items-center justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-semibold text-[#DAF1DE]">Company performance</h2>
                      <p className="mt-1 text-sm text-[#8EB69B]">Indexed market prices for {detail.company.code}</p>
                    </div>
                    <span className="rounded-full border border-[#8EB69B]/25 px-3 py-1 text-xs text-[#8EB69B]">
                      {detail.market_records.length} records
                    </span>
                  </div>
                  {detail.market_records.length > 0 ? (
                    <div className="h-64 w-full" aria-label={`Price history chart for ${detail.company.code}`}>
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={detail.market_records}>
                          <CartesianGrid stroke="rgba(142,182,155,.15)" strokeDasharray="3 3" />
                          <XAxis dataKey="trade_date" stroke="#8EB69B" fontSize={11} />
                          <YAxis stroke="#8EB69B" fontSize={11} domain={["auto", "auto"]} />
                          <Tooltip contentStyle={{ backgroundColor: "#0B2B26", borderColor: "#8EB69B", fontSize: "12px" }} />
                          <Line type="monotone" dataKey="close_price" name="Close Price" stroke="#4ADE80" strokeWidth={2} dot={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <p className="rounded-2xl bg-[#051F20]/70 p-5 text-sm text-[#8EB69B]">
                      No price history is indexed for this company yet.
                    </p>
                  )}
                </Card>

                <Card className="lg:col-span-5">
                  <div className="mb-4 flex items-center justify-between gap-3">
                    <div>
                      <h2 className="text-lg font-semibold text-[#DAF1DE]">Latest research</h2>
                      <p className="mt-1 text-sm text-[#8EB69B]">Agent analysis and forecast summary</p>
                    </div>
                    <span className="rounded-full bg-[#4ADE80]/10 px-3 py-1 text-xs font-medium text-[#4ADE80]">
                      {detail.research_sessions.length} research {detail.research_sessions.length === 1 ? "run" : "runs"}
                    </span>
                  </div>
                  {detail.research_sessions.length === 0 ? (
                    <p className="rounded-2xl bg-[#051F20]/70 p-5 text-sm text-[#8EB69B]">
                      No research session has been run for this company.
                    </p>
                  ) : (
                    <div className="space-y-3">
                      {detail.research_sessions.slice(0, 3).map((session) => (
                        <article key={session.research_id} className="rounded-2xl border border-[#8EB69B]/20 bg-[#051F20]/70 p-4">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <StatusBadge
                              status={session.ai_executed ? "positive" : "warning"}
                              label={session.ai_executed ? "AI research" : "Deterministic research"}
                            />
                            <Link
                              href={`/debate?research_id=${encodeURIComponent(session.research_id)}`}
                              className="text-xs font-medium text-[#DAF1DE] hover:underline"
                            >
                              View findings
                            </Link>
                          </div>
                          <p className="mt-3 text-sm leading-6 text-[#DAF1DE]">{session.summary}</p>
                        </article>
                      ))}
                    </div>
                  )}
                </Card>
              </div>

              {detail.documents.length > 0 && (
                <Card>
                  <div className="mb-4">
                    <h2 className="text-lg font-semibold text-[#DAF1DE]">Source documents</h2>
                    <p className="mt-1 text-sm text-[#8EB69B]">Documents indexed for this company</p>
                  </div>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {detail.documents.slice(0, 6).map((document) => (
                      <article key={document.document_id} className="rounded-2xl border border-[#8EB69B]/20 bg-[#051F20]/70 p-4">
                        <p className="font-medium text-[#DAF1DE]">{document.title}</p>
                        <p className="mt-1 text-xs text-[#8EB69B]">{document.source_name} · {document.doc_type}</p>
                      </article>
                    ))}
                  </div>
                </Card>
              )}

              {detail.market_instruments.length > 0 && (
                <Card aria-label="Exchange listings and market data freshness">
                  <div className="mb-4">
                    <h2 className="text-lg font-semibold text-[#DAF1DE]">Exchange listings and data freshness</h2>
                    <p className="mt-1 text-sm text-[#8EB69B]">
                      Prices are historical or delayed unless the provider explicitly reports otherwise.
                    </p>
                  </div>
                  <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {detail.market_instruments.map((instrument) => (
                      <li
                        key={instrument.instrument_id}
                        className="rounded-2xl border border-[#8EB69B]/20 bg-[#051F20]/65 p-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-[#DAF1DE]">
                            {instrument.exchange}:{instrument.symbol}
                          </span>
                          <StatusBadge
                            status={instrument.mapping_verified ? "positive" : "warning"}
                            label={instrument.mapping_verified ? "Operator-verified mapping" : "Mapping unverified"}
                          />
                        </div>
                        <p className="mt-2 text-xs text-[#8EB69B]">{instrument.company_name}</p>
                        {instrument.latest_close !== null && (
                          <p className="mt-3 font-mono text-lg font-semibold tabular-nums text-[#DAF1DE]">
                            {inrFormatter.format(instrument.latest_close)}
                          </p>
                        )}
                        <p className="mt-2 text-xs leading-5 text-[#8EB69B]">
                          {instrument.feed_type ?? "unavailable"} · trade date{" "}
                          {instrument.latest_trade_date ?? "unavailable"} ·{" "}
                          {instrument.provider_name ?? "no provider record"}
                        </p>
                        <p className="mt-1 text-xs text-[#8EB69B]">
                          Source time: {formatIstTimestamp(instrument.source_timestamp)} · Retrieved:{" "}
                          {formatIstTimestamp(instrument.retrieved_at)}
                        </p>
                        <a
                          href={instrument.mapping_source}
                          target="_blank"
                          rel="noreferrer"
                          className="mt-2 inline-block text-xs text-[#DAF1DE] underline"
                        >
                          Exchange mapping source
                        </a>
                      </li>
                    ))}
                  </ul>
                </Card>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
