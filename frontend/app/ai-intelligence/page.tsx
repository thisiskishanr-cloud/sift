"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AgentRunFinding,
  AgentsStatusResponse,
  api,
  CompanySummary,
  EvidenceClaim,
  ResearchSession,
  ThreatAlert,
} from "@/lib/api";
import { formatIST } from "@/lib/format";
import { StitchShell, useExplanationMode } from "@/components/StitchShell";

function SimpleAgentTakeaway({
  companyId,
  claimCount,
  verifiedCount,
  threatCount,
}: {
  companyId: string;
  claimCount: number;
  verifiedCount: number;
  threatCount: number;
}) {
  const mode = useExplanationMode();
  if (mode !== "simple") return null;
  return (
    <div className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-1.5">
      <span className="font-mono text-mono-sm text-pure-white">
        FIRST-TIME INVESTOR SUMMARY (SIMPLE MODE)
      </span>
      <p className="font-body text-body-sm text-pure-white">
        For {companyId}, our 5 independent agents cross-checked {verifiedCount} verified claim(s)
        {claimCount > 0 ? ` out of ${claimCount} total` : ""} and isolated {threatCount} suspicious
        or unverified item(s) before forming the view below.
      </p>
      <p className="font-body text-body-sm text-text-secondary">
        Toggle Technical mode in the sidebar at any time to inspect agent confidence scores,
        provider latency, and raw telemetry.
      </p>
    </div>
  );
}

const AGENT_ORDER = ["quant", "fundamental", "sentiment", "integrity", "judge"] as const;

export default function AIIntelligencePage() {
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [selectedCompany, setSelectedCompany] = useState<string>("");
  const [agentStatus, setAgentStatus] = useState<AgentsStatusResponse | null>(null);
  const [session, setSession] = useState<ResearchSession | null>(null);
  const [agents, setAgents] = useState<AgentRunFinding[]>([]);
  const [claims, setClaims] = useState<EvidenceClaim[]>([]);
  const [threats, setThreats] = useState<ThreatAlert[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async (cid?: string) => {
    try {
      setError(null);
      const [compRes, statusRes, threatRes] = await Promise.all([
        api.companies(),
        api.agentsStatus().catch(() => null),
        api.threats(cid || undefined),
      ]);
      setCompanies(compRes.companies);
      setAgentStatus(statusRes);
      setThreats(threatRes.threats);

      const targetId =
        cid ||
        compRes.companies.find((c) => c.last_researched_at)?.company_id ||
        compRes.companies[0]?.company_id ||
        "";
      if (targetId && !cid) setSelectedCompany(targetId);

      if (targetId) {
        const sessRes = await api.researchSessions(targetId);
        if (sessRes.sessions.length > 0) {
          const latest = sessRes.sessions[0];
          const [detRes, agRes, clmRes] = await Promise.all([
            api.researchDetail(latest.research_id),
            api.researchAgents(latest.research_id),
            api.researchClaims(latest.research_id),
          ]);
          setSession(detRes.session);
          setAgents(agRes.agents);
          setClaims(clmRes.claims);
        } else {
          setSession(null);
          setAgents([]);
          setClaims([]);
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load AI Intelligence workspace.");
    }
  }, []);

  useEffect(() => {
    loadWorkspace(selectedCompany || undefined);
  }, [loadWorkspace, selectedCompany]);

  const handleRunAgents = async () => {
    if (!selectedCompany) return;
    try {
      setRunning(true);
      setError(null);
      await api.runResearch(selectedCompany, 30, true);
      await loadWorkspace(selectedCompany);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Agent execution failed.");
    } finally {
      setRunning(false);
    }
  };

  const agentByName = new Map(agents.map((a) => [a.agent_name, a]));
  const statusByName = new Map(agentStatus?.agents?.map((a) => [a.agent_name, a]) || []);

  return (
    <StitchShell
      title="AI Intelligence"
      subtitle="Understand the market behind the numbers."
      headerRight={
        <>
          {companies.length > 0 && (
            <select
              aria-label="Target company"
              value={selectedCompany}
              onChange={(e) => setSelectedCompany(e.target.value)}
              className="font-mono text-mono-sm px-3 py-2 rounded-full bg-surface-charcoal border border-divider text-pure-white"
            >
              {companies.map((c) => (
                <option key={c.company_id} value={c.company_id}>
                  TARGET: {c.code}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={handleRunAgents}
            disabled={running || !selectedCompany}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-button bg-primary text-on-primary font-label text-label-lg hover:bg-pure-white disabled:opacity-50"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              refresh
            </span>
            <span>{running ? "Running Agents..." : "Re-run Agents"}</span>
          </button>
        </>
      }
    >
      {error && (
        <div role="alert" className="rounded-card bg-surface-charcoal border border-border p-4 text-body-sm text-pure-white">
          {error}
        </div>
      )}

      {agentStatus && !agentStatus.provider.configured && (
        <div className="rounded-card bg-surface-charcoal border border-divider px-5 py-3 font-mono text-mono-sm text-text-secondary">
          PROVIDER STATUS: Unconfigured ({agentStatus.provider.provider}) — running deterministic quantitative, filing-extraction, and security-isolation pipeline.
        </div>
      )}

      {/* Five Modular AI Agent Cards */}
      <section
        aria-label="Five AI Research Agents"
        className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4 items-stretch"
      >
        {AGENT_ORDER.map((name) => {
          const run = agentByName.get(name);
          const st = statusByName.get(name);
          const isJudge = name === "judge";
          const cardClass = isJudge
            ? "rounded-card bg-surface-highlight text-on-surface-highlight p-4 border border-pure-white/40 shadow-lg flex flex-col justify-between gap-3"
            : "rounded-card bg-surface-raised text-on-surface-raised p-4 border border-pure-white/30 flex flex-col justify-between gap-3";

          const badgeText = run
            ? run.error_message
              ? "FALLBACK"
              : run.ai_executed
                ? "LLM DONE"
                : isJudge
                  ? "FINAL"
                  : "DONE"
            : "AWAITING RUN";

          return (
            <article key={name} id={name === "integrity" ? "integrity" : undefined} className={cardClass}>
              <div className="flex items-start justify-between gap-2">
                <h2 className="font-title text-title-sm capitalize">{name} Agent</h2>
                <span className="font-mono text-mono-sm px-2 py-0.5 rounded-label bg-surface text-pure-white">
                  {badgeText}
                </span>
              </div>
              <p className="font-body text-body-sm text-text-muted-light">
                {run?.summary || st?.role || "Awaiting research execution."}
              </p>
              <div className="pt-2 border-t border-surface/15 flex flex-col gap-1">
                <span className="font-mono text-mono-sm font-medium uppercase">
                  {run ? `Stance: ${run.stance} (${(run.confidence * 100).toFixed(0)}%)` : "No run yet"}
                </span>
                <span className="font-mono text-mono-sm text-text-muted-light">
                  {run
                    ? `${run.arguments.length} signals • ${run.duration_ms}ms`
                    : st?.mode === "gemini"
                      ? "Mode: Gemini"
                      : "Mode: Deterministic"}
                </span>
              </div>
            </article>
          );
        })}
      </section>

      {/* Large Structured Research Output Panel */}
      <section
        aria-label="Structured Research Output"
        className="rounded-container bg-surface-charcoal border border-divider p-5 md:p-7 flex flex-col gap-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-divider pb-4">
          <div>
            <span className="font-mono text-mono-sm text-text-secondary">
              JUDGE AGENT SYNTHESIS • {session?.ai_executed ? "LLM EXECUTED" : "DETERMINISTIC"}
            </span>
            <h2 className="font-headline text-headline-md text-pure-white mt-1">
              {session
                ? `${session.company_id} — Consolidated Intelligence Brief`
                : "No Research Session Selected"}
            </h2>
          </div>
          <span className="font-mono text-mono-sm text-text-secondary">
            {session?.completed_at ? formatIST(session.completed_at) : "—"}
          </span>
        </div>

        {session ? (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <div className="lg:col-span-2 flex flex-col gap-4">
              <SimpleAgentTakeaway
                companyId={session.company_id}
                claimCount={claims.length}
                verifiedCount={claims.filter((c) => c.verification_status === "verified").length}
                threatCount={threats.length}
              />
              <p className="font-body text-body-md text-on-surface-charcoal leading-relaxed">
                {session.summary}
              </p>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-1.5">
                  <span className="font-mono text-mono-sm text-pure-white">▲ BULL CASE</span>
                  <p className="font-body text-body-sm text-text-secondary">{session.bull_thesis}</p>
                </div>
                <div className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-1.5">
                  <span className="font-mono text-mono-sm text-text-secondary">▼ BEAR CASE</span>
                  <p className="font-body text-body-sm text-text-secondary">{session.bear_thesis}</p>
                </div>
              </div>

              <div className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-2">
                <div className="flex items-center justify-between">
                  <h3 className="font-title text-title-sm text-pure-white">
                    Verified Evidence Highlights
                  </h3>
                  <Link href="/evidence" className="font-mono text-mono-sm text-text-secondary hover:text-pure-white">
                    EVIDENCE VAULT →
                  </Link>
                </div>
                {claims.length > 0 ? (
                  <ul className="flex flex-col gap-1.5 font-body text-body-sm text-text-secondary">
                    {claims.slice(0, 4).map((c) => (
                      <li key={c.claim_id}>
                        • [{c.verification_status.toUpperCase()}] {c.claim_text} ({c.document_name})
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="font-body text-body-sm text-text-secondary">
                    No filing claims emitted for this session.
                  </p>
                )}
              </div>
            </div>

            <div className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col justify-between gap-4">
              <div>
                <h3 className="font-title text-title-sm text-pure-white mb-2">
                  Advanced Information
                </h3>
                <p className="font-body text-body-sm text-text-secondary">
                  {session.judge_decision}
                </p>
              </div>
              <details className="rounded-widget bg-surface-charcoal border border-divider p-3">
                <summary className="font-label text-label-lg text-pure-white cursor-pointer">
                  Open Advanced Telemetry
                </summary>
                <div className="pt-3 flex flex-col gap-1.5 font-mono text-mono-sm text-text-secondary">
                  <span>Session ID: {session.research_id}</span>
                  <span>Provider: {session.llm_provider}</span>
                  {agents.map((a) => (
                    <span key={a.run_id}>
                      {a.agent_name}: conf {a.confidence.toFixed(2)} • {a.duration_ms}ms
                    </span>
                  ))}
                </div>
              </details>
              <Link
                href="/shock-lab"
                className="w-full text-center px-4 py-2.5 rounded-button bg-primary text-on-primary font-label text-label-lg hover:bg-pure-white"
              >
                Open Market Shock Lab
              </Link>
            </div>
          </div>
        ) : (
          <p className="font-body text-body-sm text-text-secondary">
            Select a company and click &ldquo;Re-run Agents&rdquo; to execute the 5-agent debate and verification pipeline.
          </p>
        )}
      </section>

      {/* Threat Monitor Section */}
      <section
        aria-label="Threat Monitor"
        className="rounded-container bg-surface-charcoal border border-divider p-5 md:p-6 flex flex-col gap-4"
      >
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-headline text-title-md text-pure-white">
              Integrity &amp; Threat Monitor
            </h2>
            <p className="font-body text-body-sm text-text-secondary">
              Prompt-injection attempts, unverified rumours, and contradictory narratives isolated from agent instructions.
            </p>
          </div>
          <Link href="/threats" className="font-mono text-mono-sm text-text-secondary hover:text-pure-white">
            FULL MONITOR →
          </Link>
        </div>

        {threats.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {threats.slice(0, 4).map((t) => (
              <article key={t.threat_id} className="rounded-card bg-surface-dark border border-divider p-4 flex flex-col gap-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-mono-sm text-pure-white uppercase">
                    {t.severity} • {t.threat_type.replace("_", " ")}
                  </span>
                  <span className="font-mono text-mono-sm text-text-secondary">
                    {t.isolated ? "ISOLATED" : "ACTIVE"}
                  </span>
                </div>
                <h3 className="font-title text-title-sm text-pure-white">{t.title}</h3>
                <p className="font-body text-body-sm text-text-secondary">{t.explanation}</p>
              </article>
            ))}
          </div>
        ) : (
          <p className="font-body text-body-sm text-text-secondary">
            No threat alerts detected for the selected scope.
          </p>
        )}
      </section>
    </StitchShell>
  );
}
