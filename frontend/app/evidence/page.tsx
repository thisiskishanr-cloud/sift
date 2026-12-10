"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { BookOpenCheck, FileText } from "lucide-react";
import { api, EvidenceClaim } from "@/lib/api";
import { EmptyState, ErrorBanner, PageHeader, StatusBadge } from "@/components/ui";

export default function EvidenceVaultPage() {
  const [claims, setClaims] = useState<EvidenceClaim[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const result = await api.evidence(undefined, statusFilter || undefined);
      setClaims(result.evidence);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load evidence vault.");
    }
  }, [statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const counts = useMemo(() => ({
    verified: claims.filter((claim) => claim.verification_status === "verified").length,
    unsupported: claims.filter((claim) => ["unverified", "partially_supported"].includes(claim.verification_status)).length,
    contradicted: claims.filter((claim) => claim.verification_status === "contradicted").length,
    documents: new Set(claims.map((claim) => claim.document_id).filter(Boolean)).size,
  }), [claims]);

  const sources = useMemo(() => {
    const unique = new Map<string, EvidenceClaim>();
    for (const claim of claims) {
      if (claim.document_id && claim.document_name !== "UNAVAILABLE") {
        unique.set(claim.document_id, claim);
      }
    }
    return [...unique.values()];
  }, [claims]);

  const statusToTone = (status: EvidenceClaim["verification_status"]) => {
    if (status === "verified") return "positive" as const;
    if (status === "partially_supported") return "warning" as const;
    if (status === "contradicted") return "negative" as const;
    return "neutral" as const;
  };

  return (
    <div>
      <PageHeader
        title="Evidence Vault"
        subtitle="See what supports every finding."
        actions={
          <select
            aria-label="Filter by verification status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-full border border-[#8EB69B]/25 bg-[#0B2B26] px-4 py-2.5 text-sm text-[#DAF1DE]"
          >
            <option value="">All statuses</option>
            <option value="verified">Verified</option>
            <option value="partially_supported">Partially supported</option>
            <option value="unverified">Unsupported</option>
            <option value="contradicted">Contradicted</option>
          </select>
        }
      />
      {error && <ErrorBanner message={error} />}

      <section aria-label="Evidence verification breakdown" className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Verified claims", value: counts.verified, hint: "Matched to indexed passages", tone: "text-[#4ADE80]" },
          { label: "Unsupported claims", value: counts.unsupported, hint: "Missing or partial source support", tone: "text-[#FBBF24]" },
          { label: "Contradictory claims", value: counts.contradicted, hint: "Conflicts with indexed evidence", tone: "text-[#F87171]" },
          { label: "Source documents", value: counts.documents, hint: "Unique indexed sources", tone: "text-[#DAF1DE]" },
        ].map((item) => (
          <article key={item.label} className="liquid-glass flex min-h-36 flex-col justify-between rounded-[28px] border border-[#8EB69B]/20 p-5 sm:p-6">
            <span className="text-sm text-[#8EB69B]">{item.label}</span>
            <div>
              <p className={`mt-3 text-3xl font-bold tabular-nums ${item.tone}`}>{item.value}</p>
              <p className="mt-1 text-xs text-[#8EB69B]">{item.hint}</p>
            </div>
          </article>
        ))}
      </section>

      {claims.length === 0 ? (
        <EmptyState
          title="No claims recorded"
          description="Run a research workflow in the Research Desk to generate and verify factual claims against indexed passages."
        />
      ) : (
        <section className="grid grid-cols-1 gap-5 rounded-[32px] bg-[#DAF1DE] p-5 text-[#051F20] shadow-2xl sm:p-7 lg:grid-cols-12">
          <div className="flex flex-col gap-4 lg:col-span-8">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 className="text-xl font-semibold text-[#051F20]">Traceable claims</h2>
                <p className="mt-1 text-sm text-[#235347]">Independent citation checks with exact passage context</p>
              </div>
              <BookOpenCheck className="h-6 w-6 text-[#235347]" aria-hidden="true" />
            </div>

            {claims.map((claim) => (
              <article key={claim.claim_id} className="flex flex-col gap-3 rounded-[24px] bg-[#051F20] p-5 text-[#DAF1DE] sm:p-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <StatusBadge
                    status={statusToTone(claim.verification_status)}
                    label={`${claim.verification_status[0].toUpperCase()}${claim.verification_status.slice(1).replace(/_/g, " ")}`}
                  />
                  <span className="font-mono text-xs text-[#8EB69B]">
                    Source: {claim.document_name}
                    {claim.page_number ? `, p. ${claim.page_number}` : ""}
                  </span>
                </div>
                <h3 className="text-base font-semibold leading-6 text-[#DAF1DE]">{claim.claim_text}</h3>
                {claim.resolved && claim.exact_passage ? (
                  <blockquote className="rounded-2xl border border-[#8EB69B]/20 bg-[#163832]/90 p-4 text-sm leading-6 text-[#8EB69B]">
                    &ldquo;{claim.exact_passage}&rdquo;
                  </blockquote>
                ) : (
                  <blockquote className="rounded-2xl border border-[#FBBF24]/25 bg-[#FBBF24]/10 p-4 text-sm text-[#FBBF24]">
                    Citation passage unavailable — this claim could not be matched to an indexed dataset document.
                  </blockquote>
                )}
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#8EB69B]">
                  <span>{claim.company_id} · {claim.agent_name} agent</span>
                  <span>{claim.verification_explanation}</span>
                </div>
              </article>
            ))}
          </div>

          <aside className="flex flex-col gap-4 rounded-[24px] border border-[#8EB69B]/20 bg-[#051F20] p-5 text-[#DAF1DE] lg:col-span-4">
            <div>
              <h2 className="text-xl font-semibold">Source documents</h2>
              <p className="mt-1 text-sm text-[#8EB69B]">Documents referenced by these claims</p>
            </div>
            {sources.length === 0 ? (
              <p className="rounded-2xl bg-[#163832] p-4 text-sm text-[#8EB69B]">
                No resolvable source documents are linked to the current claims.
              </p>
            ) : (
              <ul className="flex flex-col gap-2">
                {sources.map((claim) => (
                  <li key={claim.document_id} className="flex items-start gap-3 rounded-2xl bg-[#163832]/85 p-4">
                    <FileText className="mt-0.5 h-5 w-5 shrink-0 text-[#8EB69B]" aria-hidden="true" />
                    <div className="min-w-0">
                      <p className="font-medium text-[#DAF1DE]">{claim.document_name}</p>
                      <p className="mt-1 break-all font-mono text-xs text-[#8EB69B]">{claim.document_id}</p>
                      <p className="mt-1 text-xs text-[#8EB69B]">{claim.company_id} · {claim.agent_name} citation</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </aside>
        </section>
      )}
    </div>
  );
}
