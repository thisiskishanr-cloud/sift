"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AgentRunFinding,
  api,
  CompanyDetail,
  CompanySummary,
  EvidenceClaim,
  ResearchSession,
} from "@/lib/api";
import { formatINR, formatIST } from "@/lib/format";
import { StitchShell } from "@/components/StitchShell";

function CompanyAnalysisContent() {
  const searchParams = useSearchParams();
  const initialCompany = searchParams.get("company_id") || "";

  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [selectedId, setSelectedId] = useState(initialCompany);
  const [detail, setDetail] = useState<CompanyDetail | null>(null);
  const [latestSession, setLatestSession] = useState<ResearchSession | null>(null);
  const [agents, setAgents] = useState<AgentRunFinding[]>([]);
  const [claims, setClaims] = useState<EvidenceClaim[]>([]);
  const [evidenceModalOpen, setEvidenceModalOpen] = useState(false);
  const [runningResearch, setRunningResearch] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const [briefLang, setBriefLang] = useState<"en" | "hi">("en");

  const getHindiStanceLabel = (stanceText: string | undefined) => {
    const low = (stanceText || "").toLowerCase();
    if (low.includes("outperform") || low.includes("bullish")) {
      return "बाज़ार से बेहतर प्रदर्शन की संभावना (Outperform)";
    }
    if (low.includes("underperform") || low.includes("bearish")) {
      return "बाज़ार से कमज़ोर प्रदर्शन की संभावना (Underperform)";
    }
    return "तटस्थ स्थिति (Neutral)";
  };

  const toggleVoiceBrief = () => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    const label = detail?.company.code || selectedId || "selected company";
    const bull = latestSession?.bull_thesis || fundAgent?.arguments[0] || "No verified positive catalysts yet.";
    const bear = latestSession?.bear_thesis || fundAgent?.risks[0] || "No severe negative drivers verified.";
    const verifiedTotal = claims.filter((c) => c.verification_status === "verified").length;
    const text =
      briefLang === "hi"
        ? `${label} का सरल सारांश। निष्कर्ष: ${getHindiStanceLabel(latestSession?.judge_decision)}। कुल ${verifiedTotal} प्रमाणित तथ्य दस्तावेज़ों से जाँचे गए हैं। यह केवल शैक्षिक शोध है, निवेश सलाह नहीं। केवल पेपर ट्रेडिंग।`
        : `Plain-language brief for ${label}. Positive factors: ${bull}. Negative factors: ${bear}. Educational research summary only, not investment advice.`;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = briefLang === "hi" ? "hi-IN" : "en-IN";
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    window.speechSynthesis.cancel();
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  };

  useEffect(() => {
    api
      .companies()
      .then((res) => {
        setCompanies(res.companies);
        if (!selectedId && res.companies.length > 0) {
          setSelectedId(res.companies[0].company_id);
        }
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load companies."));
  }, [selectedId]);

  const loadCompany = useCallback(async (cid: string) => {
    if (!cid) return;
    try {
      setError(null);
      const det = await api.companyDetail(cid);
      setDetail(det);
      if (det.research_sessions.length > 0) {
        const rid = det.research_sessions[0].research_id;
        const [sRes, aRes, cRes] = await Promise.all([
          api.researchDetail(rid),
          api.researchAgents(rid),
          api.researchClaims(rid),
        ]);
        setLatestSession(sRes.session);
        setAgents(aRes.agents);
        setClaims(cRes.claims);
      } else {
        setLatestSession(null);
        setAgents([]);
        setClaims([]);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load company analysis.");
    }
  }, []);

  useEffect(() => {
    if (selectedId) loadCompany(selectedId);
  }, [selectedId, loadCompany]);

  const handleRunResearch = async () => {
    if (!selectedId) return;
    try {
      setRunningResearch(true);
      setError(null);
      await api.runResearch(selectedId, 30, true);
      await loadCompany(selectedId);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to run AI research.");
    } finally {
      setRunningResearch(false);
    }
  };

  const bars = detail?.market_records || [];
  const latestBar = bars.length > 0 ? bars[bars.length - 1] : null;
  const firstBar = bars.length > 0 ? bars[0] : null;
  const periodReturn =
    latestBar && firstBar && firstBar.close_price > 0
      ? ((latestBar.close_price - firstBar.close_price) / firstBar.close_price) * 100
      : null;

  const quantAgent = agents.find((a) => a.agent_name === "quant");
  const fundAgent = agents.find((a) => a.agent_name === "fundamental");
  const sentAgent = agents.find((a) => a.agent_name === "sentiment");
  const intAgent = agents.find((a) => a.agent_name === "integrity");

  return (
    <StitchShell
      title="Company Analysis"
      subtitle="DISCOVER & FUNDAMENTALS • ASIA/KOLKATA (IST)"
      headerRight={
        <>
          {companies.length > 0 && (
            <select
              aria-label="Select company"
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="px-3.5 py-2 rounded-button bg-surface-charcoal border border-divider font-mono text-mono-sm text-pure-white"
            >
              {companies.map((c) => (
                <option key={c.company_id} value={c.company_id}>
                  {c.code} ({c.sector})
                </option>
              ))}
            </select>
          )}
          <Link
            href="/forecasts"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-button bg-primary text-on-primary font-label text-label-lg hover:bg-pure-white"
          >
            <span>View AI Forecast</span>
          </Link>
        </>
      }
    >
      {error && (
        <div role="alert" className="rounded-card bg-surface-charcoal border border-border p-4 text-body-sm text-pure-white">
          {error}
        </div>
      )}

      {detail ? (
        <>
          {/* Company Identity Header Card */}
          <section className="rounded-container bg-surface-raised text-on-surface-raised p-5 md:p-6 border border-pure-white/30 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-col gap-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="font-headline text-headline-lg text-on-surface-raised">
                  {detail.company.description || detail.company.code}
                </h2>
                <span className="px-2.5 py-1 rounded-label bg-surface text-pure-white font-mono text-mono-sm">
                  {detail.company.code} • {detail.company.sector}
                </span>
              </div>
              <p className="font-body text-body-md text-text-muted-light">
                {detail.company.is_fixture ? "Synthetic Test Fixture Data" : "Indexed Dataset Entity"}
              </p>
            </div>
            <div className="flex items-end gap-4">
              <div className="text-right">
                <p className="font-display text-display-lg-mobile md:text-display-lg text-on-surface-raised tabular-nums">
                  {latestBar ? formatINR(latestBar.close_price) : "Unavailable"}
                </p>
                <p className="font-mono text-mono-sm text-text-muted-light">
                  {latestBar ? `Latest: ${latestBar.trade_date}` : "No market bars"}
                </p>
              </div>
              <span className="px-3.5 py-2 rounded-widget bg-surface text-pure-white font-mono text-mono-md tabular-nums">
                {periodReturn !== null
                  ? `${periodReturn >= 0 ? "▲ +" : "▼ "}${periodReturn.toFixed(2)}%`
                  : "—"}
              </span>
            </div>
          </section>

          {/* Prominent "Understand this company" Plain-Language Section */}
          <section
            aria-label="Understand this company"
            className="rounded-container bg-surface-charcoal border border-divider p-5 md:p-6 flex flex-col gap-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-divider pb-3">
              <div>
                <h2 className="font-headline text-headline-md text-pure-white">
                  Understand this company
                </h2>
                <p className="font-body text-body-sm text-text-secondary">
                  Plain-language synthesis from independent SIFT research agents
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-label bg-surface-dark border border-divider p-0.5" role="group" aria-label="Brief language">
                  <button
                    type="button"
                    onClick={() => setBriefLang("en")}
                    className={
                      briefLang === "en"
                        ? "px-2.5 py-1 rounded-label bg-surface-raised text-on-surface-raised font-mono text-mono-sm"
                        : "px-2.5 py-1 rounded-label text-text-secondary font-mono text-mono-sm"
                    }
                  >
                    EN
                  </button>
                  <button
                    type="button"
                    onClick={() => setBriefLang("hi")}
                    className={
                      briefLang === "hi"
                        ? "px-2.5 py-1 rounded-label bg-surface-raised text-on-surface-raised font-mono text-mono-sm"
                        : "px-2.5 py-1 rounded-label text-text-secondary font-mono text-mono-sm"
                    }
                  >
                    हिंदी
                  </button>
                </div>
                <button
                  type="button"
                  onClick={toggleVoiceBrief}
                  className="font-mono text-mono-sm px-3 py-1 rounded-label bg-surface-raised text-on-surface-raised hover:bg-pure-white"
                >
                  {speaking ? (briefLang === "hi" ? "रुकें" : "STOP AUDIO") : (briefLang === "hi" ? "सुनें (हिंदी)" : "LISTEN BRIEF")}
                </button>
                <span className="font-mono text-mono-sm px-3 py-1 rounded-label bg-surface-dark border border-divider text-pure-white">
                  {latestSession?.completed_at
                    ? `UPDATED: ${formatIST(latestSession.completed_at)}`
                    : "NO RESEARCH RUN YET"}
                </span>
              </div>
            </div>

            {briefLang === "hi" && (
              <div className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-1.5">
                <span className="font-mono text-mono-sm text-pure-white">
                  सरल निवेशक सारांश (हिंदी) • {detail.company.code}
                </span>
                <p className="font-body text-body-sm text-pure-white">
                  एजेंट निष्कर्ष: {getHindiStanceLabel(latestSession?.judge_decision)} •{" "}
                  प्रमाणित दावे: {claims.filter((c) => c.verification_status === "verified").length} / {claims.length}
                </p>
                <p className="font-body text-body-sm text-text-secondary">
                  {intAgent?.summary
                    ? "असत्यापित अफवाहों और संदिग्ध निर्देशों को सुरक्षा जांच द्वारा अलग कर दिया गया है।"
                    : "सुरक्षा और तथ्य-जांच पूरी होने के बाद यहाँ मुख्य जोखिम दिखेंगे।"}
                </p>
                <p className="font-mono text-mono-sm text-text-secondary">
                  यह केवल शैक्षिक शोध है, निवेश सलाह नहीं। केवल पेपर ट्रेडिंग।
                </p>
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 items-stretch">
              <article className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-2">
                <span className="font-mono text-mono-sm text-pure-white">▲ POSITIVE FACTORS</span>
                <p className="font-body text-body-sm text-text-secondary">
                  {latestSession?.bull_thesis ||
                    fundAgent?.arguments[0] ||
                    "Run AI Research to extract verified positive drivers."}
                </p>
              </article>
              <article className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-2">
                <span className="font-mono text-mono-sm text-text-secondary">▼ NEGATIVE FACTORS</span>
                <p className="font-body text-body-sm text-text-secondary">
                  {latestSession?.bear_thesis ||
                    fundAgent?.risks[0] ||
                    "Run AI Research to surface negative fundamental factors."}
                </p>
              </article>
              <article className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-2">
                <span className="font-mono text-mono-sm text-pure-white">◆ SENTIMENT &amp; SIGNALS</span>
                <p className="font-body text-body-sm text-text-secondary">
                  {sentAgent?.summary || "No recent sentiment synthesis available."}
                </p>
              </article>
              <article className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-2">
                <span className="font-mono text-mono-sm text-text-secondary">! POTENTIAL RISKS</span>
                <p className="font-body text-body-sm text-text-secondary">
                  {intAgent?.summary || "No integrity scan run yet."}
                </p>
              </article>
            </div>
          </section>

          {/* Large Price Chart + AI Analysis & Evidence */}
          <section className="grid grid-cols-1 xl:grid-cols-12 gap-4 md:gap-5 items-stretch">
            <article className="xl:col-span-8 rounded-container bg-surface-raised text-on-surface-raised p-5 md:p-6 border border-pure-white/30 flex flex-col justify-between gap-4">
              <div className="flex items-center justify-between">
                <h3 className="font-headline text-title-md text-on-surface-raised">
                  Price Chart (INR)
                </h3>
                <span className="font-mono text-mono-sm text-text-muted-light tabular-nums">
                  {bars.length} Trading Sessions
                </span>
              </div>

              {bars.length > 0 ? (
                <div className="w-full h-52" aria-label={`Historical price chart for ${detail.company.code}`}>
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={bars}>
                      <CartesianGrid stroke="#454545" strokeOpacity={0.25} strokeDasharray="4 4" />
                      <XAxis dataKey="trade_date" stroke="#454545" fontSize={11} />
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
                      <Line
                        type="monotone"
                        dataKey="close_price"
                        stroke="#171717"
                        strokeWidth={2.5}
                        dot={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="h-52 flex items-center justify-center text-body-sm text-text-muted-light">
                  No historical price series available.
                </div>
              )}

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-surface/15">
                <div>
                  <span className="font-mono text-mono-sm text-text-muted-light">LATEST CLOSE</span>
                  <p className="font-title text-title-sm tabular-nums">
                    {latestBar ? formatINR(latestBar.close_price) : "—"}
                  </p>
                </div>
                <div>
                  <span className="font-mono text-mono-sm text-text-muted-light">PERIOD RETURN</span>
                  <p className="font-title text-title-sm tabular-nums">
                    {periodReturn !== null ? `${periodReturn >= 0 ? "+" : ""}${periodReturn.toFixed(2)}%` : "—"}
                  </p>
                </div>
                <div>
                  <span className="font-mono text-mono-sm text-text-muted-light">MAX DRAWDOWN</span>
                  <p className="font-title text-title-sm tabular-nums">
                    {typeof quantAgent?.metrics?.max_drawdown_pct === "number"
                      ? `${(quantAgent.metrics.max_drawdown_pct * 100).toFixed(2)}%`
                      : "—"}
                  </p>
                </div>
                <div>
                  <span className="font-mono text-mono-sm text-text-muted-light">FILINGS INDEXED</span>
                  <p className="font-title text-title-sm tabular-nums">
                    {detail.documents.length}
                  </p>
                </div>
              </div>
            </article>

            <article className="xl:col-span-4 rounded-container bg-surface-charcoal border border-divider p-5 md:p-6 flex flex-col justify-between gap-4">
              <div className="flex flex-col gap-3">
                <h3 className="font-headline text-title-md text-pure-white">
                  AI Analysis &amp; Evidence
                </h3>
                <p className="font-body text-body-sm text-text-secondary">
                  {latestSession?.summary ||
                    "No research thesis generated yet. Run the 5-agent desk to synthesize filings and price data."}
                </p>
                <div className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-2">
                  <span className="font-mono text-mono-sm text-text-secondary">
                    INDEXED DOCUMENTS ({detail.documents.length})
                  </span>
                  {detail.documents.length > 0 ? (
                    detail.documents.slice(0, 3).map((doc) => (
                      <div key={doc.document_id} className="flex justify-between font-body text-body-sm gap-2">
                        <span className="truncate text-pure-white">{doc.title}</span>
                        <span className="font-mono text-mono-sm text-text-secondary shrink-0">
                          {doc.doc_type}
                        </span>
                      </div>
                    ))
                  ) : (
                    <span className="font-body text-body-sm text-text-secondary">
                      No filings uploaded for this company.
                    </span>
                  )}
                </div>
              </div>
              <div className="flex flex-col gap-2">
                <button
                  type="button"
                  onClick={handleRunResearch}
                  disabled={runningResearch}
                  className="w-full px-4 py-2.5 rounded-button bg-primary text-on-primary font-label text-label-lg hover:bg-pure-white disabled:opacity-50"
                >
                  {runningResearch ? "Running AI Research..." : "Run AI Research"}
                </button>
                <button
                  type="button"
                  onClick={() => setEvidenceModalOpen(true)}
                  className="w-full px-4 py-2.5 rounded-button bg-surface-dark text-pure-white border border-divider font-label text-label-lg hover:bg-surface-mid"
                >
                  Inspect Supporting Evidence ({claims.length})
                </button>
              </div>
            </article>
          </section>
        </>
      ) : (
        <section className="rounded-container bg-surface-charcoal border border-divider p-8 text-center">
          <h2 className="font-headline text-title-md text-pure-white">No company selected</h2>
          <p className="font-body text-body-sm text-text-secondary mt-1">
            Load a dataset or synthetic fixtures from the Overview screen first.
          </p>
        </section>
      )}

      {/* Supporting Evidence Modal */}
      {evidenceModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="ev-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-surface/80 p-4"
        >
          <div className="rounded-container bg-surface-charcoal text-on-surface-charcoal border border-border p-6 max-w-lg w-full shadow-2xl max-h-[80vh] flex flex-col">
            <header className="flex items-start justify-between gap-4 pb-4 border-b border-divider">
              <h2 id="ev-modal-title" className="font-headline text-title-md text-pure-white">
                Supporting Evidence — {detail?.company.code}
              </h2>
              <button
                type="button"
                onClick={() => setEvidenceModalOpen(false)}
                aria-label="Close dialog"
                className="inline-flex items-center justify-center w-9 h-9 rounded-full bg-surface-dark text-pure-white"
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  close
                </span>
              </button>
            </header>
            <div className="py-4 flex flex-col gap-3 overflow-y-auto font-body text-body-sm text-text-secondary">
              {claims.length > 0 ? (
                claims.map((c) => (
                  <div key={c.claim_id} className="rounded-card bg-surface-dark border border-divider p-3">
                    <div className="flex justify-between font-mono text-mono-sm text-pure-white mb-1">
                      <span>{c.verification_status.toUpperCase()}</span>
                      <span>{c.document_name}</span>
                    </div>
                    <p className="text-pure-white">{c.claim_text}</p>
                    {c.exact_passage && (
                      <p className="mt-1 italic text-text-secondary">&ldquo;{c.exact_passage}&rdquo;</p>
                    )}
                  </div>
                ))
              ) : (
                <p>No verified or unverified claims recorded for this company yet.</p>
              )}
            </div>
            <footer className="pt-4 border-t border-divider flex justify-end">
              <button
                type="button"
                onClick={() => setEvidenceModalOpen(false)}
                className="px-4 py-2 rounded-button bg-primary text-on-primary font-label text-label-lg"
              >
                Close
              </button>
            </footer>
          </div>
        </div>
      )}
    </StitchShell>
  );
}

export default function CompanyAnalysisPage() {
  return (
    <Suspense fallback={<div className="p-6 text-pure-white">Loading company analysis...</div>}>
      <CompanyAnalysisContent />
    </Suspense>
  );
}
