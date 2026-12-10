import type { CompanyDetail, EvidenceClaim, ForecastItem } from "@/lib/api";

export interface MetricParseResult {
  marketCap: string | null;
  trailingPE: string | null;
  forwardPE: string | null;
  profitMargin: string | null;
  revenueGrowth: string | null;
  debtToEquity: string | null;
  roe: string | null;
  dividendYield: string | null;
  week52High: string | null;
  week52Low: string | null;
}

const KNOWN_NAMES: Record<string, string> = {
  RELIANCE: "Reliance Industries",
  TCS: "Tata Consultancy Services",
  HDFCBANK: "HDFC Bank",
  INFY: "Infosys",
  ICICIBANK: "ICICI Bank",
  HINDUNILVR: "Hindustan Unilever",
  SBIN: "State Bank of India",
  BHARTIARTL: "Bharti Airtel",
  ITC: "ITC Limited",
  LT: "Larsen & Toubro",
  WIPRO: "Wipro",
  KOTAKBANK: "Kotak Mahindra Bank",
  AXISBANK: "Axis Bank",
  MARUTI: "Maruti Suzuki",
  TATAMOTORS: "Tata Motors",
};

export function getDisplayCompanyName(
  companyId: string,
  instrumentName?: string | null
): string {
  const cleanId = companyId.replace(/\.NS$/i, "").replace(/\.BO$/i, "").toUpperCase();
  if (instrumentName && instrumentName.trim() && instrumentName.trim().toUpperCase() !== cleanId) {
    return instrumentName.trim();
  }
  return KNOWN_NAMES[cleanId] || cleanId;
}

export function computePriceAndMove(detail: CompanyDetail | null | undefined): {
  price: number | null;
  pctMove: number | null;
  tradeDate: string | null;
} {
  if (!detail) return { price: null, pctMove: null, tradeDate: null };
  const bars = [...(detail.market_records || [])].sort((a, b) =>
    a.trade_date.localeCompare(b.trade_date)
  );
  if (bars.length === 0) {
    const instPrice = detail.market_instruments?.[0]?.latest_close ?? null;
    const instDate = detail.market_instruments?.[0]?.latest_trade_date ?? null;
    return { price: instPrice, pctMove: null, tradeDate: instDate };
  }
  const latest = bars[bars.length - 1];
  const prev = bars.length >= 2 ? bars[bars.length - 2] : null;
  const pctMove =
    prev && prev.close_price > 0
      ? ((latest.close_price - prev.close_price) / prev.close_price) * 100
      : 0;
  return {
    price: latest.close_price,
    pctMove,
    tradeDate: latest.trade_date,
  };
}

export function formatPctMove(pct: number | null | undefined): string {
  if (pct === null || pct === undefined || Number.isNaN(pct)) return "0.00%";
  const sign = pct > 0 ? "+" : pct < 0 ? "-" : "";
  return `${sign}${Math.abs(pct).toFixed(2)}%`;
}

export function getPlainVerdict(forecast: ForecastItem | null | undefined): {
  headline: "Looks steady" | "Wait and watch" | "Be careful";
  tone: "positive" | "neutral" | "negative";
  explanation: string;
} {
  if (!forecast) {
    return {
      headline: "Wait and watch",
      tone: "neutral",
      explanation: "We are still gathering enough evidence for a clear view.",
    };
  }
  const up = forecast.prob_outperform ?? 0;
  const down = forecast.prob_underperform ?? 0;
  if (up >= 0.45 && up > down + 0.08) {
    return {
      headline: "Looks steady",
      tone: "positive",
      explanation: "The numbers and recent news lean mildly positive over the next month.",
    };
  }
  if (down >= 0.42 && down > up + 0.06) {
    return {
      headline: "Be careful",
      tone: "negative",
      explanation: "Recent risks and weak momentum outweigh the positives right now.",
    };
  }
  return {
    headline: "Wait and watch",
    tone: "neutral",
    explanation: "Good points and risks are fairly balanced, so there is no rush to act.",
  };
}

export function parseMetricsFromClaimsAndDocs(
  claims: EvidenceClaim[],
  description = ""
): MetricParseResult {
  const corpus = [
    description,
    ...claims.map((c) => `${c.claim_text} ${c.exact_passage}`),
  ].join("\n");

  const extract = (pattern: RegExp): string | null => {
    const m = corpus.match(pattern);
    return m?.[1]?.trim() || null;
  };

  return {
    marketCap: extract(/Market Cap(?:\s*\(INR\))?\s*:\s*([^;\n]+)/i),
    trailingPE: extract(/Trailing P\/E\s*:\s*([^;\n]+)/i),
    forwardPE: extract(/Forward P\/E\s*:\s*([^;\n]+)/i),
    profitMargin: extract(/Profit Margin\s*:\s*([^;\n]+)/i),
    revenueGrowth: extract(/Revenue Growth\s*:\s*([^;\n]+)/i),
    debtToEquity: extract(/Debt to Equity\s*:\s*([^;\n]+)/i),
    roe: extract(/(?:Return on Equity|ROE)\s*:\s*([^;\n]+)/i),
    dividendYield: extract(/Dividend Yield\s*:\s*([^;\n]+)/i),
    week52High: extract(/52[\s-]Week High\s*:\s*([^;\n]+)/i),
    week52Low: extract(/52[\s-]Week Low\s*:\s*([^;\n]+)/i),
  };
}

export function parsePlainNumber(value: string | null | undefined): number | null {
  if (!value) return null;
  const cleaned = value.replace(/[,%₹\s]/g, "");
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : null;
}
