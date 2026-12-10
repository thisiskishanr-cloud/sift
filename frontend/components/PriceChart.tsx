"use client";

import React, { useMemo, useState } from "react";
import { formatINR } from "@/lib/format";

export interface PriceBar {
  trade_date: string;
  close_price: number;
}

export function SimplePriceChart({
  bars,
  companyName,
  compact = false,
}: {
  bars: PriceBar[];
  companyName: string;
  compact?: boolean;
}) {
  const [range, setRange] = useState<"1M" | "3M" | "1Y">("3M");

  const sorted = useMemo(
    () => [...bars].sort((a, b) => a.trade_date.localeCompare(b.trade_date)),
    [bars]
  );

  const visible = useMemo(() => {
    if (sorted.length === 0) return [];
    const count = range === "1M" ? 22 : range === "3M" ? 65 : 252;
    return sorted.slice(-count);
  }, [sorted, range]);

  if (visible.length < 2) {
    return (
      <div className="rounded-2xl border border-divider bg-surface-secondary/70 p-6 text-sm text-text-secondary">
        Price history chart will appear once at least two trading days are loaded.
      </div>
    );
  }

  const prices = visible.map((b) => b.close_price);
  const min = Math.min(...prices);
  const max = Math.max(...prices);
  const span = max - min || 1;
  const first = visible[0];
  const last = visible[visible.length - 1];
  const changePct =
    first.close_price > 0 ? ((last.close_price - first.close_price) / first.close_price) * 100 : 0;
  const isUp = changePct >= 0;

  const width = 640;
  const height = 190;
  const padX = 8;
  const padY = 16;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;

  const points = visible.map((b, i) => {
    const x = padX + (i / (visible.length - 1)) * innerW;
    const y = padY + innerH - ((b.close_price - min) / span) * innerH;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });

  const areaPoints = `${padX},${padY + innerH} ${points.join(" ")} ${padX + innerW},${padY + innerH}`;
  const strokeColor = isUp ? "#4ADE80" : "#F87171";

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-secondary">
        <span>
          Over {range}:{" "}
          <strong className={isUp ? "text-[#4ADE80]" : "text-[#F87171]"}>
            {changePct >= 0 ? "+" : ""}
            {changePct.toFixed(2)}%
          </strong>{" "}
          (Low {formatINR(min)} · High {formatINR(max)})
        </span>
        <div className="flex items-center gap-1 rounded-xl border border-divider bg-surface-secondary p-1">
          {(["1M", "3M", "1Y"] as const).map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setRange(r)}
              className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                range === r
                  ? "bg-surface-highlight text-on-surface-highlight"
                  : "text-text-secondary hover:text-pure-white"
              }`}
            >
              {r}
            </button>
          ))}
        </div>
      </div>

      <div
        className={`overflow-hidden rounded-2xl border border-divider/70 ${
          compact ? "bg-surface-secondary/40 px-2 pt-2 pb-1.5" : "bg-surface-secondary/70 px-2 pt-3 pb-2"
        }`}
      >
        <svg
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={`${companyName} price chart over ${range}`}
          className={compact ? "h-28 w-full" : "h-44 w-full"}
          preserveAspectRatio="none"
        >
          <defs>
            <linearGradient id="priceAreaGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={strokeColor} stopOpacity="0.22" />
              <stop offset="100%" stopColor={strokeColor} stopOpacity="0.0" />
            </linearGradient>
          </defs>
          <polygon points={areaPoints} fill="url(#priceAreaGrad)" />
          <polyline
            fill="none"
            stroke={strokeColor}
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            points={points.join(" ")}
          />
        </svg>
        <div className="mt-1 flex items-center justify-between px-2 font-mono text-[11px] text-text-secondary">
          <span>{first.trade_date}</span>
          <span>{last.trade_date}</span>
        </div>
      </div>
    </div>
  );
}
