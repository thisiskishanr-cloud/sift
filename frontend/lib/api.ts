export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

export interface RuntimeLogEntry {
  timestamp: string;
  method: string;
  url: string;
  status: number | string;
  durationMs: number;
  detail: string;
}

const runtimeLogs: RuntimeLogEntry[] = [];

function pushRuntimeLog(entry: Omit<RuntimeLogEntry, "timestamp">) {
  runtimeLogs.unshift({
    ...entry,
    timestamp: new Date().toISOString().slice(11, 19),
  });
  if (runtimeLogs.length > 15) {
    runtimeLogs.length = 15;
  }
}

export function getRuntimeLogs(): RuntimeLogEntry[] {
  return [...runtimeLogs];
}

export class ApiError extends Error {
  status: number;
  url: string;
  rawError?: string;
  constructor(status: number, message: string, url = "", rawError?: string) {
    super(message);
    this.status = status;
    this.url = url;
    this.rawError = rawError;
  }
}

export function formatApiError(err: unknown, fallback = "Request failed."): string {
  if (err instanceof ApiError) {
    const diag = [err.rawError, err.url].filter(Boolean).join(" @ ");
    return diag ? `${err.message} (${diag})` : err.message;
  }
  if (err instanceof Error) {
    return `${err.name}: ${err.message}`;
  }
  return fallback;
}

const REQUEST_TIMEOUT_MS = 10_000;
const WRITE_REQUEST_TIMEOUT_MS = 90_000;
const SHOCK_RERUN_TIMEOUT_MS = 120_000;

async function request<T>(
  path: string,
  init?: RequestInit,
  customTimeoutMs?: number
): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  const maxAttempts = method === "GET" ? 2 : 1;
  const timeoutMs =
    customTimeoutMs ?? (method === "GET" ? REQUEST_TIMEOUT_MS : WRITE_REQUEST_TIMEOUT_MS);

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const fullUrl = `${API_BASE}${path}`;
    const startedAt = Date.now();

    try {
      const res = await fetch(fullUrl, {
        ...init,
        signal: controller.signal,
        headers: {
          ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
          ...(init?.headers || {}),
        },
        cache: "no-store",
      });

      if (!res.ok) {
        let detail = `Request failed (${res.status})`;
        try {
          const data = await res.json();
          if (data?.detail) detail = String(data.detail);
        } catch {
          try {
            const text = await res.text();
            if (text) detail = text.slice(0, 200);
          } catch {
            // ignore unreadable error body
          }
        }
        pushRuntimeLog({
          method,
          url: fullUrl,
          status: res.status,
          durationMs: Date.now() - startedAt,
          detail,
        });
        if (attempt < maxAttempts && [502, 503, 504].includes(res.status)) {
          continue;
        }
        console.error("[SIFT API HTTP Error]", method, fullUrl, res.status, detail);
        throw new ApiError(res.status, detail, fullUrl, `HTTP ${res.status}: ${detail}`);
      }

      let parsed: unknown;
      try {
        parsed = await res.json();
      } catch {
        pushRuntimeLog({
          method,
          url: fullUrl,
          status: 502,
          durationMs: Date.now() - startedAt,
          detail: "The backend returned invalid JSON.",
        });
        throw new ApiError(502, "The backend returned invalid JSON.", fullUrl);
      }

      if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
        pushRuntimeLog({
          method,
          url: fullUrl,
          status: 502,
          durationMs: Date.now() - startedAt,
          detail: "Unexpected non-object response shape.",
        });
        throw new ApiError(
          502,
          "The backend returned an unexpected response shape.",
          fullUrl
        );
      }
      pushRuntimeLog({
        method,
        url: fullUrl,
        status: res.status,
        durationMs: Date.now() - startedAt,
        detail: "OK",
      });
      return parsed as T;
    } catch (err) {
      if (err instanceof ApiError) {
        throw err;
      }
      if (err instanceof DOMException && err.name === "AbortError") {
        pushRuntimeLog({
          method,
          url: fullUrl,
          status: "TIMEOUT",
          durationMs: Date.now() - startedAt,
          detail: `AbortError after ${timeoutMs}ms`,
        });
        console.error("[SIFT API Timeout]", method, fullUrl, `${timeoutMs}ms`);
        throw new ApiError(
          0,
          "The request timed out while waiting for the backend.",
          fullUrl,
          `AbortError after ${timeoutMs}ms`
        );
      }
      const rawDetail =
        err instanceof Error ? `${err.name}: ${err.message}` : String(err);
      pushRuntimeLog({
        method,
        url: fullUrl,
        status: "NET_ERR",
        durationMs: Date.now() - startedAt,
        detail: rawDetail,
      });
      if (attempt < maxAttempts) {
        continue;
      }
      console.error("[SIFT API Network Error]", method, fullUrl, rawDetail);
      throw new ApiError(
        0,
        "The server is waking up or unreachable right now. Please try again in a few seconds.",
        fullUrl,
        rawDetail
      );
    } finally {
      clearTimeout(timer);
    }
  }

  throw new ApiError(0, "Request failed.");
}

export const api = {
  health: () => request<HealthData>("/api/health"),
  dashboard: () => request<DashboardData>("/api/dashboard"),
  marketOverview: () => request<MarketOverviewData>("/api/market/overview"),
  marketIndices: () => request<{ indices: MarketIndexBar[]; currency: string; timezone: string }>("/api/market/indices"),
  searchStocks: (search?: string, limit = 50) => {
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    params.set("limit", String(limit));
    return request<{ instruments: IndianInstrument[] }>(`/api/stocks/search?${params.toString()}`);
  },
  instrumentDetail: (instrumentId: string) =>
    request<InstrumentDetailData>(`/api/market/instruments/${encodeURIComponent(instrumentId)}`),
  syncInstrument: (instrumentId: string) =>
    request<Record<string, unknown>>(`/api/market/instruments/${encodeURIComponent(instrumentId)}/sync`, {
      method: "POST",
    }),
  syncYfinance: (tickers?: string[], period = "1y") =>
    request<{
      provider: string;
      indices_synced: string[];
      companies_synced: Array<{ company_id: string; ticker: string; bars: number; latest_close: number }>;
      errors: Array<{ ticker: string; error: string }>;
    }>("/api/market/yfinance/sync", {
      method: "POST",
      body: JSON.stringify({ tickers: tickers ?? null, period, include_indices: true }),
    }),
  news: (companyId?: string, includeStale = true, limit = 50) => {
    const params = new URLSearchParams();
    if (companyId) params.set("company_id", companyId);
    params.set("include_stale", String(includeStale));
    params.set("limit", String(limit));
    return request<{ articles: NewsArticle[] }>(`/api/news?${params.toString()}`);
  },
  syncNews: (company_id: string) =>
    request<Record<string, unknown>>("/api/news/sync", {
      method: "POST",
      body: JSON.stringify({ company_id }),
    }),
  agentsStatus: () => request<AgentsStatusResponse>("/api/agents/status"),
  providersHealth: () => request<{ providers: ProviderHealth[] }>("/api/providers/health"),
  modelForecasts: (instrumentId?: string) =>
    request<{ forecasts: ModelForecastItem[] }>(
      `/api/model-forecasts${instrumentId ? `?instrument_id=${encodeURIComponent(instrumentId)}` : ""}`
    ),
  modelForecastEvaluation: () => request<Record<string, unknown>>("/api/model-forecasts/evaluation"),
  runInstrumentForecasts: (instrumentId: string) =>
    request<{ instrument_id: string; forecasts: ModelForecastItem[] }>(
      `/api/market/instruments/${encodeURIComponent(instrumentId)}/forecasts/run`,
      { method: "POST" }
    ),
  loadFixtures: () =>
    request<{ status: string; ingested: Record<string, number> }>("/api/dataset/load-fixtures", {
      method: "POST",
    }),
  uploadDataset: (file: File, companyCode?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    if (companyCode) fd.append("company_code", companyCode);
    return request<{ filename: string; ingested: Record<string, number> }>("/api/dataset/upload", {
      method: "POST",
      body: fd,
    });
  },
  companies: (search?: string) =>
    request<{ companies: CompanySummary[] }>(
      `/api/companies${search ? `?search=${encodeURIComponent(search)}` : ""}`
    ),
  companyDetail: (id: string) => request<CompanyDetail>(`/api/companies/${encodeURIComponent(id)}`),
  runResearch: (company_id: string, horizon_days = 30, force_rerun = false) =>
    request<{ research_id: string; cached: boolean; forecast_id?: string }>("/api/research/run", {
      method: "POST",
      body: JSON.stringify({ company_id, horizon_days, force_rerun }),
    }),
  enqueueResearch: (company_id: string, horizon_days = 30, force_rerun = false) =>
    request<{ job_id: string; status: string; research_id?: string }>("/api/research/jobs", {
      method: "POST",
      body: JSON.stringify({ company_id, horizon_days, force_rerun }),
    }),
  researchJob: (jobId: string) =>
    request<{
      job_id: string;
      status: string;
      research_id?: string;
      error?: string;
      error_message?: string;
      result?: { research_id?: string };
    }>(`/api/research/jobs/${encodeURIComponent(jobId)}`),
  researchSessions: (company_id?: string) =>
    request<{ sessions: ResearchSession[] }>(
      `/api/research${company_id ? `?company_id=${encodeURIComponent(company_id)}` : ""}`
    ),
  researchDetail: (id: string) =>
    request<{ session: ResearchSession; forecast: ForecastItem | null }>(
      `/api/research/${encodeURIComponent(id)}`
    ),
  researchAgents: (id: string) =>
    request<{ research_id: string; agents: AgentRunFinding[] }>(
      `/api/research/${encodeURIComponent(id)}/agents`
    ),
  researchClaims: (id: string) =>
    request<{ research_id: string; claims: EvidenceClaim[] }>(
      `/api/research/${encodeURIComponent(id)}/claims`
    ),
  evidence: (company_id?: string, verification_status?: string) => {
    const params = new URLSearchParams();
    if (company_id) params.set("company_id", company_id);
    if (verification_status) params.set("verification_status", verification_status);
    const qs = params.toString();
    return request<{ evidence: EvidenceClaim[] }>(`/api/evidence${qs ? `?${qs}` : ""}`);
  },
  threats: (company_id?: string, severity?: string) => {
    const params = new URLSearchParams();
    if (company_id) params.set("company_id", company_id);
    if (severity) params.set("severity", severity);
    const qs = params.toString();
    return request<{ threats: ThreatAlert[] }>(`/api/threats${qs ? `?${qs}` : ""}`);
  },
  forecasts: (company_id?: string) =>
    request<{ forecasts: ForecastItem[] }>(
      `/api/forecasts${company_id ? `?company_id=${encodeURIComponent(company_id)}` : ""}`
    ),
  resolveForecast: (payload: {
    forecast_id: string;
    actual_class: "outperform" | "neutral" | "underperform";
    actual_relative_return?: number;
  }) =>
    request<{ outcome_id: string; brier_score: number }>("/api/forecasts/resolve", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  brierEvaluation: () => request<BrierEvaluation>("/api/evaluation/brier"),
  portfolio: () => request<PortfolioSummary>("/api/portfolio"),
  configurePortfolio: (payload: {
    name: string;
    initial_capital: number;
    max_position_weight: number;
    max_sector_weight: number;
    max_drawdown_pct: number;
  }) =>
    request<PortfolioSummary>("/api/portfolio/configure", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  tradePortfolio: (payload: { company_id: string; action: "buy" | "sell"; quantity: number }) =>
    request<PortfolioSummary>("/api/portfolio/positions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  shockFeedList: (company_id?: string) =>
    request<{ feed_items: FeedItem[] }>(
      `/api/shocks/feed${company_id ? `?company_id=${encodeURIComponent(company_id)}` : ""}`
    ),
  submitShockFeed: (payload: {
    company_id: string;
    headline: string;
    content: string;
    source_identifier: string;
    document_reference?: string;
    category: string;
    scenario_tag: string;
    is_fixture: boolean;
  }) =>
    request<{
      feed_id: string;
      company_id: string;
      trust_status: string;
      injection_detected: boolean;
      matched_rules: string[];
    }>("/api/shocks/feed", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  rerunShock: (feed_id: string) =>
    request<{
      feed_id: string;
      company_id: string;
      status?: "completed" | "queued" | "partial";
      queued?: boolean;
      job_id?: string;
      research_id: string | null;
      parent_research_id: string | null;
      forecast_id: string | null;
      portfolio_warnings: string[];
      message?: string;
    }>(
      `/api/shocks/${encodeURIComponent(feed_id)}/rerun`,
      { method: "POST" },
      SHOCK_RERUN_TIMEOUT_MS
    ),
};

export interface ProviderStatus {
  provider: string;
  model: string | null;
  configured: boolean;
  base_url_configured: boolean;
}

export interface ProviderHealth {
  provider_name: string;
  provider_kind: string;
  status: string;
  message: string;
  feed_type?: string;
  latest_data_at?: string | null;
}

export interface HealthData {
  status: string;
  environment: string;
  database_connected: boolean;
  llm: ProviderStatus;
  gemini_status?: string;
  dataset_loaded: boolean;
  fixture_count: number;
}

export interface MarketIndexBar {
  index_code: string;
  exchange: string;
  trade_date: string;
  close_value: number;
  provider_name: string;
  source_timestamp: string | null;
  retrieved_at: string;
  feed_type: string;
}

export interface MarketSession {
  exchange: string;
  status: string;
  is_open: boolean | null;
  timezone: string;
  checked_at: string;
  calendar_verified: boolean;
  holiday_name: string | null;
}

export interface MarketOverviewData {
  market: string;
  currency: string;
  timezone: string;
  instruments_count: number;
  indices: MarketIndexBar[];
  latest_stock_bar: {
    company_name: string;
    exchange: string;
    symbol: string;
    trade_date: string;
    close_price: number;
    provider_name: string;
    feed_type: string;
  } | null;
  sector_performance: Array<{
    sector: string;
    average_daily_return: number;
    instrument_count: number;
    latest_trade_date: string;
  }>;
  market_sessions: MarketSession[];
  feed_type: string;
  message: string;
}

export interface IndianInstrument {
  instrument_id: string;
  company_id: string;
  exchange: string;
  symbol: string;
  company_name: string;
  isin: string | null;
  currency: string;
  mapping_source: string;
  mapping_verified: number;
  is_primary: number;
  sector: string;
  latest_trade_date: string | null;
  latest_close: number | null;
  feed_type?: string | null;
  provider_name?: string | null;
  source_timestamp?: string | null;
  retrieved_at?: string | null;
}

export interface InstrumentDetailData {
  instrument: IndianInstrument & { alpha_vantage_symbol?: string | null };
  bars: Array<{
    trade_date: string;
    open_price: number | null;
    high_price: number | null;
    low_price: number | null;
    close_price: number;
    volume: number | null;
    feed_type: string;
  }>;
  latest_bar: {
    trade_date: string;
    close_price: number;
    feed_type: string;
  } | null;
  feed_type: string;
  source_timestamp: string | null;
  retrieved_at: string | null;
  indicators: Record<string, unknown>;
}

export interface NewsArticle {
  article_id: string;
  provider_name: string;
  canonical_url: string;
  headline: string;
  publisher: string | null;
  published_at: string | null;
  provider_seen_at: string | null;
  retrieved_at: string;
  company_id: string | null;
  sector: string | null;
  content_excerpt: string | null;
  relevance_score: number;
  relevance_reasons: string[];
  article_type: string;
  sentiment_label: string;
  sentiment_score: number | null;
  verification_state: string;
  is_stale: number;
  is_fixture: number;
}

export interface AgentsStatusResponse {
  provider: ProviderStatus;
  agents: Array<{
    agent_name: string;
    role: string;
    mode: string;
    status: string;
    ai_executed: boolean;
    has_error: boolean;
    last_run_at: string | null;
  }>;
}

export interface ModelForecastItem {
  model_forecast_id: string;
  instrument_id: string;
  company_id: string;
  horizon_days: number;
  forecast_date: string;
  prob_up: number;
  prob_flat: number;
  prob_down: number;
  expected_return: number | null;
  model_name: string;
  status: string;
  actual_class?: string | null;
  brier_score?: number | null;
}

export interface DashboardData {
  total_companies: number;
  completed_analyses: number;
  active_forecasts: number;
  average_forecast_confidence: number | null;
  portfolio_value: number;
  portfolio_drawdown_pct: number;
  llm_status: ProviderStatus;
  recent_threats: ThreatAlert[];
  latest_reports: Array<{
    research_id: string;
    company_id: string;
    status: string;
    ai_executed: number;
    summary: string;
    completed_at: string;
    prob_outperform: number | null;
    prob_neutral: number | null;
    prob_underperform: number | null;
    confidence: number | null;
  }>;
  recent_signals: FeedItem[];
}

export interface CompanySummary {
  company_id: string;
  code: string;
  sector: string;
  market_cap_bucket: string;
  description: string;
  data_source: string;
  is_fixture: number;
  price_count: number;
  doc_count: number;
  last_researched_at: string | null;
}

export interface CompanyDetail {
  company: CompanySummary;
  market_instruments: IndianInstrument[];
  market_records: Array<{
    trade_date: string;
    close_price: number;
    volume: number | null;
    benchmark_close: number | null;
  }>;
  documents: Array<{
    document_id: string;
    title: string;
    doc_type: string;
    source_name: string;
    published_at: string | null;
    is_fixture: number;
  }>;
  research_sessions: ResearchSession[];
  forecasts: ForecastItem[];
}

export interface ResearchSession {
  research_id: string;
  company_id: string;
  status: string;
  llm_provider: string;
  llm_model: string | null;
  ai_executed: number;
  summary: string;
  bull_thesis: string;
  bear_thesis: string;
  judge_decision: string;
  parent_research_id: string | null;
  diff_summary?: Record<string, number | string>;
  created_at: string;
  completed_at: string | null;
}

export interface AgentRunFinding {
  run_id: string;
  agent_name: string;
  agent_role: string;
  status: string;
  confidence: number;
  duration_ms: number;
  ai_executed: number;
  error_message: string | null;
  stance: string;
  summary: string;
  arguments: string[];
  risks: string[];
  metrics: Record<string, unknown>;
  rebuttals: string[];
}

export interface EvidenceClaim {
  claim_id: string;
  research_id: string;
  company_id: string;
  agent_name: string;
  claim_text: string;
  verification_status: "verified" | "partially_supported" | "unverified" | "contradicted";
  verification_explanation: string;
  confidence: number;
  citation_id: string | null;
  document_id: string | null;
  passage_id: string | null;
  document_name: string;
  exact_passage: string;
  page_number: number | null;
  resolved: number | boolean;
}

export interface ThreatAlert {
  threat_id: string;
  research_id: string | null;
  company_id: string | null;
  feed_id: string | null;
  document_id: string | null;
  threat_type: string;
  severity: "low" | "medium" | "high" | "critical";
  title: string;
  explanation: string;
  raw_excerpt: string;
  isolated: number;
  created_at: string;
}

export interface ForecastItem {
  forecast_id: string;
  version: number;
  research_id: string;
  company_id: string;
  forecast_date: string;
  horizon_days: number;
  prob_outperform: number;
  prob_neutral: number;
  prob_underperform: number;
  expected_relative_return: number | null;
  confidence: number;
  uncertainty_note: string;
  rationale: string;
  supporting_evidence: string[];
  is_active: number;
  outcome_id?: string | null;
  actual_class?: string | null;
  brier_score?: number | null;
}

export interface BrierEvaluation {
  resolved_count: number;
  mean_brier_score: number | null;
  directional_accuracy: number | null;
  calibration_bins: Array<{
    range: string;
    count: number;
    avg_predicted_prob: number | null;
    empirical_accuracy: number | null;
  }>;
}

export interface PortfolioSummary {
  account_id: string;
  name: string;
  initial_capital: number;
  cash_balance: number;
  cash_weight: number;
  invested_value: number;
  total_value: number;
  total_return_pct: number;
  current_drawdown_pct: number;
  max_drawdown_pct: number;
  volatility_annualized: number | null;
  sharpe_ratio: number | null;
  limits: {
    max_position_weight: number;
    max_sector_weight: number;
    max_drawdown_pct: number;
  };
  positions: Array<{
    position_id: string;
    company_id: string;
    sector: string;
    quantity: number;
    avg_cost: number;
    current_price: number;
    market_value: number;
    unrealized_pnl: number;
    unrealized_pnl_pct: number;
    weight: number;
  }>;
  sector_exposure: Array<{ sector: string; market_value: number; weight: number }>;
  snapshots: Array<{ snapshot_date: string; total_value: number; drawdown_pct: number }>;
  warnings: string[];
  stress_scenarios: Array<{ scenario: string; estimated_impact: number; post_shock_value: number }>;
}

export interface FeedItem {
  feed_id: string;
  company_id: string | null;
  headline: string;
  content: string;
  source_identifier: string;
  timestamp: string;
  category: string;
  trust_status: string;
  scenario_tag: string | null;
  is_fixture: number;
  injection_detected: number;
}
