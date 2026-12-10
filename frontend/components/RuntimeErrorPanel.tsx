"use client";

import React from "react";
import { API_BASE, getRuntimeLogs } from "@/lib/api";

export function RuntimeErrorPanel({
  title,
  message,
  compact = false,
  action,
}: {
  title?: string;
  message: string;
  compact?: boolean;
  action?: React.ReactNode;
}) {
  const logs = getRuntimeLogs().slice(0, compact ? 5 : 10);

  return (
    <div
      role="alert"
      className={`rounded-2xl border border-[#F87171]/40 bg-[#F87171]/10 text-[#FCA5A5] ${
        compact ? "p-3.5 text-xs" : "p-6 text-sm"
      }`}
    >
      {title && (
        <h1 className="font-headline text-2xl font-bold text-pure-white">{title}</h1>
      )}
      <p className={title ? "mt-2" : ""}>{message}</p>

      <div className="mt-3 rounded-xl border border-divider/70 bg-surface-dark/90 p-3 font-mono text-[11px] text-text-secondary">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-divider/60 pb-1.5 text-pure-white/90">
          <span>Runtime error log</span>
          <span>API: {API_BASE}</span>
        </div>
        {logs.length === 0 ? (
          <div className="pt-2">No network requests recorded yet.</div>
        ) : (
          <ul className="mt-2 space-y-1">
            {logs.map((entry, idx) => (
              <li key={idx} className="break-all">
                <span className="text-text-secondary/70">[{entry.timestamp}]</span>{" "}
                <span className="text-pure-white">{entry.method}</span>{" "}
                <span>{entry.url}</span>{" "}
                <span
                  className={
                    typeof entry.status === "number" && entry.status >= 200 && entry.status < 300
                      ? "text-[#4ADE80]"
                      : "text-[#F87171]"
                  }
                >
                  -&gt; {entry.status}
                </span>{" "}
                <span className="text-text-secondary/70">({entry.durationMs}ms)</span>
                {entry.detail && entry.detail !== "OK" ? `: ${entry.detail}` : ""}
              </li>
            ))}
          </ul>
        )}
      </div>

      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
