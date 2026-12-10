"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowDownRight, ArrowUpRight, Bot, Check, Gavel } from "lucide-react";
import { api, AgentRunFinding, ResearchSession } from "@/lib/api";
import { Card, EmptyState, ErrorBanner, PageHeader, StatusBadge } from "@/components/ui";

const AGENT_ORDER = ["quant", "fundamental", "sentiment", "integrity", "judge"];

function DebateRoomContent() {
  const searchParams = useSearchParams();
  const initialId = searchParams.get("research_id") || "";
  const [sessions, setSessions] = useState<ResearchSession[]>([]);
  const [selectedId, setSelectedId] = useState(initialId);
  const [session, setSession] = useState<ResearchSession | null>(null);
  const [agents, setAgents] = useState<AgentRunFinding[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.researchSessions()
      .then((result) => {
        setSessions(result.sessions);
        if (!selectedId && result.sessions.length > 0) {
          const completed = result.sessions.find((s) => s.status === "completed") || result.sessions[0];
          setSelectedId(completed.research_id);
        }
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load research sessions."));
  }, [selectedId]);

  const loadDebate = useCallback(async (researchId: string) => {
    if (!researchId) return;
    try {
      setError(null);
      const [detail, findings] = await Promise.all([
        api.researchDetail(researchId),
        api.researchAgents(researchId),
      ]);
      setSession(detail.session);
      setAgents(findings.agents);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load agent debate.");
    }
  }, []);

  useEffect(() => {
    if (selectedId) loadDebate(selectedId);
  }, [selectedId, loadDebate]);

  const findingsByName = new Map(agents.map((agent) => [agent.agent_name.toLowerCase(), agent]));
  const completedCount = agents.filter((agent) =>
    agent.status.toLowerCase().startsWith("completed")
  ).length;

  return (
    <div>
      <PageHeader
        title="Meet your research team"
        subtitle="Different agents examine the same company from independent perspectives."
        actions={
          sessions.length > 0 && (
            <select
              aria-label="Select research session"
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="rounded-full border border-[#8EB69B]/25 bg-[#0B2B26] px-4 py-2.5 text-sm text-[#DAF1DE]"
            >
              {sessions.map((item) => (
                <option key={item.research_id} value={item.research_id}>
                  {item.company_id} · {item.research_id}
                </option>
              ))}
            </select>
          )
        }
      />
      {error && <ErrorBanner message={error} />}

      {!session ? (
        <EmptyState
          title="No research team available"
          description="Run a company analysis from the Research Desk to see the agent workflow and debate."
        />
      ) : (
        <div className="flex flex-col gap-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-sm text-[#8EB69B]">
              <span>Active company:</span>
              <span className="rounded-full border border-[#8EB69B]/25 bg-[#163832] px-3 py-1 font-mono text-[#DAF1DE]">
                {session.company_id}
              </span>
            </div>
            <StatusBadge
              status={session.ai_executed ? "positive" : "warning"}
              label={session.ai_executed ? "Live AI analysis" : "Deterministic analysis"}
            />
          </div>

          <section aria-label="Agent workflow progress" className="liquid-glass rounded-[28px] border border-[#8EB69B]/20 p-5 sm:p-6">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-semibold text-[#DAF1DE]">Research workflow</h2>
              <span className="text-sm text-[#8EB69B]">{completedCount} of 5 stages completed</span>
            </div>
            <ol className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
              {AGENT_ORDER.map((name, index) => {
                const finding = findingsByName.get(name);
                const complete = finding?.status.toLowerCase().startsWith("completed") ?? false;
                const isJudge = name === "judge";
                return (
                  <li
                    key={name}
                    className={`flex items-center gap-3 rounded-2xl border px-4 py-3 ${
                      complete
                        ? "border-[#4ADE80]/25 bg-[#4ADE80]/10 text-[#4ADE80]"
                        : "border-[#8EB69B]/20 bg-[#051F20]/60 text-[#8EB69B]"
                    }`}
                  >
                    {complete ? (
                      <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
                    ) : isJudge ? (
                      <Gavel className="h-4 w-4 shrink-0" aria-hidden="true" />
                    ) : (
                      <Bot className="h-4 w-4 shrink-0" aria-hidden="true" />
                    )}
                    <span className="text-sm font-medium">{index + 1}. {name[0].toUpperCase() + name.slice(1)}</span>
                  </li>
                );
              })}
            </ol>
          </section>

          <section aria-label="AI research agents" className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {AGENT_ORDER.map((name) => {
              const agent = findingsByName.get(name);
              if (!agent) return null;
              const positive = ["bullish", "outperform", "clear"].includes(agent.stance.toLowerCase());
              const negative = ["bearish", "underperform", "alert"].includes(agent.stance.toLowerCase());
              const tone = positive ? "positive" : negative ? "negative" : "warning";
              return (
                <Card key={agent.run_id} className="flex flex-col gap-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#235347] text-[#DAF1DE]">
                        {name === "judge" ? <Gavel className="h-5 w-5" aria-hidden="true" /> : <Bot className="h-5 w-5" aria-hidden="true" />}
                      </span>
                      <div>
                        <h3 className="font-semibold capitalize text-[#DAF1DE]">{agent.agent_name} Agent</h3>
                        <p className="mt-1 text-xs text-[#8EB69B]">{agent.agent_role}</p>
                      </div>
                    </div>
                    <StatusBadge status={agent.status.toLowerCase() === "completed" ? "positive" : "warning"} label={agent.status} />
                  </div>
                  <p className="text-sm leading-6 text-[#DAF1DE]">{agent.summary}</p>
                  <div className="flex items-center justify-between border-t border-[#8EB69B]/15 pt-3">
                    <StatusBadge status={tone} label={agent.stance} />
                    <span className="text-xs tabular-nums text-[#8EB69B]">Confidence {(agent.confidence * 100).toFixed(0)}%</span>
                  </div>
                  {agent.arguments.length > 0 && (
                    <ul className="space-y-2 border-t border-[#8EB69B]/15 pt-3">
                      {agent.arguments.slice(0, 3).map((argument, index) => (
                        <li key={`${agent.run_id}-argument-${index}`} className="flex items-start gap-2 text-xs leading-5 text-[#8EB69B]">
                          {positive ? (
                            <ArrowUpRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#4ADE80]" aria-hidden="true" />
                          ) : (
                            <ArrowDownRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#FBBF24]" aria-hidden="true" />
                          )}
                          {argument}
                        </li>
                      ))}
                    </ul>
                  )}
                  {agent.error_message && <p className="text-xs text-[#F87171]">{agent.error_message}</p>}
                </Card>
              );
            })}
          </section>

          <section aria-label="Bull versus Bear arguments" className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <article className="rounded-[28px] bg-[#DAF1DE] p-6 text-[#051F20] shadow-xl">
              <div className="mb-4 flex items-center justify-between gap-3">
                <h2 className="text-xl font-semibold">Bull case</h2>
                <StatusBadge status="positive" label="Constructive evidence" />
              </div>
              <p className="text-sm leading-6 text-[#163832]">{session.bull_thesis || "No bullish thesis was recorded for this research session."}</p>
              <ul className="mt-4 space-y-2">
                {agents
                  .filter((agent) => ["bullish", "outperform"].includes(agent.stance.toLowerCase()))
                  .flatMap((agent) => agent.arguments)
                  .slice(0, 3)
                  .map((argument, index) => (
                    <li key={`bull-${index}`} className="flex gap-2 text-sm text-[#163832]">
                      <ArrowUpRight className="mt-0.5 h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
                      {argument}
                    </li>
                  ))}
              </ul>
            </article>
            <article className="rounded-[28px] border border-[#F87171]/25 bg-[#163832] p-6 text-[#DAF1DE] shadow-xl">
              <div className="mb-4 flex items-center justify-between gap-3">
                <h2 className="text-xl font-semibold">Bear case</h2>
                <StatusBadge status="negative" label="Risks and downside" />
              </div>
              <p className="text-sm leading-6 text-[#DAF1DE]">{session.bear_thesis || "No bearish thesis was recorded for this research session."}</p>
              <ul className="mt-4 space-y-2">
                {agents
                  .flatMap((agent) => [...agent.risks, ...agent.rebuttals])
                  .slice(0, 3)
                  .map((risk, index) => (
                    <li key={`bear-${index}`} className="flex gap-2 text-sm text-[#8EB69B]">
                      <ArrowDownRight className="mt-0.5 h-4 w-4 shrink-0 text-[#F87171]" aria-hidden="true" />
                      {risk}
                    </li>
                  ))}
              </ul>
            </article>
          </section>

          <Card className="liquid-glass-elevated">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-[#DAF1DE]">Judge Agent conclusion</h2>
                <p className="mt-1 text-xs text-[#8EB69B]">{session.judge_decision}</p>
              </div>
              <StatusBadge
                status={session.ai_executed ? "positive" : "warning"}
                label={session.ai_executed ? "AI synthesized" : "Deterministic calibration"}
              />
            </div>
            <p className="mt-4 text-sm leading-6 text-[#DAF1DE]">{session.summary}</p>
          </Card>
        </div>
      )}
    </div>
  );
}

export default function AgentDebateRoomPage() {
  return (
    <Suspense fallback={<div className="text-sm text-[#8EB69B]">Loading research team...</div>}>
      <DebateRoomContent />
    </Suspense>
  );
}
