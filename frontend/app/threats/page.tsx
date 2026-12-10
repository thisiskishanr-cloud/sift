"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AlertTriangle, FileWarning, ShieldCheck, ShieldX } from "lucide-react";
import { api, ThreatAlert } from "@/lib/api";
import { EmptyState, ErrorBanner, PageHeader, StatusBadge } from "@/components/ui";

export default function ThreatMonitorPage() {
  const [threats, setThreats] = useState<ThreatAlert[]>([]);
  const [severity, setSeverity] = useState("");
  const [inspectedId, setInspectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const result = await api.threats(undefined, severity || undefined);
      setThreats(result.threats);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load threat alerts.");
    }
  }, [severity]);

  useEffect(() => {
    load();
  }, [load]);

  const counts = useMemo(() => ({
    suspicious: threats.length,
    rumours: threats.filter((threat) => threat.threat_type.includes("rumour")).length,
    manipulated: threats.filter((threat) => threat.threat_type.includes("manipul")).length,
    injections: threats.filter((threat) => threat.threat_type.includes("injection")).length,
  }), [threats]);

  return (
    <div>
      <PageHeader
        title="Information Trust Monitor"
        subtitle="Identify suspicious financial information and protect research from untrusted input."
        actions={
          <>
            <select
              aria-label="Filter by threat severity"
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="rounded-full border border-[#8EB69B]/25 bg-[#0B2B26] px-4 py-2.5 text-sm text-[#DAF1DE]"
            >
              <option value="">All severities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
            <Link
              href="/shock-lab"
              className="inline-flex items-center gap-2 rounded-full bg-[#DAF1DE] px-4 py-2.5 text-sm font-semibold text-[#051F20]"
            >
              Test in Shock Lab
            </Link>
          </>
        }
      />
      {error && <ErrorBanner message={error} />}

      <section aria-label="Trust check categories" className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { title: "Suspicious claims", count: counts.suspicious, detail: "Flagged for manual review", icon: AlertTriangle },
          { title: "Unverified rumours", count: counts.rumours, detail: "No primary source match", icon: FileWarning },
          { title: "Manipulated info", count: counts.manipulated, detail: "Potentially altered content", icon: ShieldX },
          { title: "Prompt injections", count: counts.injections, detail: "Isolated from agent context", icon: ShieldCheck },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <article key={item.title} className="liquid-glass flex min-h-36 flex-col justify-between rounded-[28px] border border-[#8EB69B]/20 p-5 sm:p-6">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-medium text-[#8EB69B]">{item.title}</h2>
                <Icon className="h-5 w-5 text-[#8EB69B]" aria-hidden="true" />
              </div>
              <div>
                <p className="mt-3 text-3xl font-bold tabular-nums text-[#DAF1DE]">{item.count}</p>
                <p className="mt-1 text-xs text-[#8EB69B]">{item.detail}</p>
              </div>
            </article>
          );
        })}
      </section>

      {threats.length === 0 ? (
        <EmptyState
          title="No threat alerts detected"
          description="Incoming documents and market feed items are continuously scanned for prompt injection and manipulation."
        />
      ) : (
        <section aria-label="Detected threats" className="flex flex-col gap-3 rounded-[32px] bg-[#DAF1DE] p-5 text-[#051F20] shadow-2xl sm:p-7">
          <div className="mb-1">
            <h2 className="text-xl font-semibold">Detected threats</h2>
            <p className="mt-1 text-sm text-[#235347]">Untrusted material remains quarantined from research reasoning.</p>
          </div>
          {threats.map((threat) => {
            const isOpen = inspectedId === threat.threat_id;
            const isHighRisk = threat.severity === "critical" || threat.severity === "high";
            return (
              <article
                key={threat.threat_id}
                className={`rounded-[24px] p-5 sm:p-6 ${
                  isHighRisk
                    ? "bg-[#051F20] text-[#DAF1DE]"
                    : "border border-[#235347]/15 bg-[#C5E6CB]/75 text-[#051F20]"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <StatusBadge
                    status={isHighRisk ? "negative" : "warning"}
                    label={`${threat.severity} · ${threat.threat_type.replace(/_/g, " ")}`}
                  />
                  <div className="flex flex-wrap items-center gap-3">
                    {threat.isolated === 1 && (
                      <span className="inline-flex items-center gap-1 text-xs font-medium text-[#4ADE80]">
                        <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                        Isolated
                      </span>
                    )}
                    {threat.raw_excerpt && (
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        onClick={() => setInspectedId(isOpen ? null : threat.threat_id)}
                        className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                          isHighRisk
                            ? "border-[#8EB69B]/25 text-[#DAF1DE] hover:bg-[#163832]"
                            : "border-[#235347]/25 text-[#163832] hover:bg-[#DAF1DE]"
                        }`}
                      >
                        {isOpen ? "Hide safe inspection" : "Inspect source safely"}
                      </button>
                    )}
                  </div>
                </div>
                <h3 className={`mt-4 text-lg font-semibold ${isHighRisk ? "text-[#DAF1DE]" : "text-[#051F20]"}`}>
                  {threat.title}
                </h3>
                <p className={`mt-2 text-sm leading-6 ${isHighRisk ? "text-[#8EB69B]" : "text-[#235347]"}`}>
                  Detection reason: {threat.explanation}
                </p>
                <div className={`mt-4 flex flex-wrap gap-x-5 gap-y-1 border-t pt-3 text-xs ${isHighRisk ? "border-[#8EB69B]/15 text-[#8EB69B]" : "border-[#235347]/15 text-[#235347]"}`}>
                  <span>Company: {threat.company_id || "Market-wide"}</span>
                  <span>Status: {threat.isolated ? "Quarantined" : "Flagged for review"}</span>
                </div>
                {isOpen && threat.raw_excerpt && (
                  <div className="mt-4 rounded-2xl border border-[#FBBF24]/30 bg-[#0B2B26] p-4">
                    <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#FBBF24]">
                      Sandboxed plain-text excerpt · Non-executable
                    </div>
                    <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-5 text-[#8EB69B]">
                      {threat.raw_excerpt}
                    </pre>
                  </div>
                )}
              </article>
            );
          })}
        </section>
      )}
    </div>
  );
}
