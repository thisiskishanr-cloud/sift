import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";
import CompanyPage from "@/app/company/[ticker]/page";
import PracticePage from "@/app/practice/page";
import { api, type CompanyDetail, type PortfolioSummary } from "@/lib/api";

const pushMock = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: pushMock }),
  useParams: () => ({ ticker: "RELIANCE" }),
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
    companies: vi.fn(),
    companyDetail: vi.fn(),
    instrumentDetail: vi.fn(),
    runResearch: vi.fn(),
    researchJob: vi.fn(),
    researchDetail: vi.fn(),
    researchAgents: vi.fn(),
    researchClaims: vi.fn(),
    news: vi.fn(),
    syncNews: vi.fn(),
    threats: vi.fn(),
    portfolio: vi.fn(),
    tradePortfolio: vi.fn(),
    brierEvaluation: vi.fn(),
    submitShockFeed: vi.fn(),
    rerunShock: vi.fn(),
    syncYfinance: vi.fn(),
  },
  };
});

const sampleCompanyDetail: CompanyDetail = {
  company: {
    company_id: "RELIANCE",
    code: "RELIANCE",
    sector: "ENERGY",
    market_cap_bucket: "Large Cap",
    description:
      "Reliance Industries operates energy, retail, and digital services across India. It is one of India's largest conglomerates.",
    data_source: "yfinance",
    is_fixture: 0,
    price_count: 247,
    doc_count: 2,
    last_researched_at: "2026-12-10T10:00:00Z",
  },
  market_instruments: [
    {
      instrument_id: "RELIANCE.NS",
      company_id: "RELIANCE",
      exchange: "NSE",
      symbol: "RELIANCE.NS",
      company_name: "Reliance Industries",
      isin: null,
      currency: "INR",
      mapping_source: "yfinance",
      mapping_verified: 1,
      is_primary: 1,
      sector: "ENERGY",
      latest_trade_date: "2026-12-10",
      latest_close: 1295.5,
    },
  ],
  market_records: [
    { trade_date: "2026-12-08", close_price: 1280.0, volume: 1000, benchmark_close: null },
    { trade_date: "2026-12-09", close_price: 1285.0, volume: 1100, benchmark_close: null },
    { trade_date: "2026-12-10", close_price: 1295.5, volume: 1200, benchmark_close: null },
  ],
  documents: [],
  research_sessions: [],
  forecasts: [
    {
      forecast_id: "fc-1",
      version: 1,
      research_id: "res-1",
      company_id: "RELIANCE",
      forecast_date: "2026-12-10",
      horizon_days: 28,
      prob_outperform: 0.52,
      prob_neutral: 0.3,
      prob_underperform: 0.18,
      expected_relative_return: 0.03,
      confidence: 0.72,
      uncertainty_note: "Oil refining margins may vary.",
      rationale: "Steady telecom and retail growth supports earnings.",
      supporting_evidence: ["Telecom cash flow remains strong."],
      is_active: 1,
    },
  ],
};

const samplePortfolio: PortfolioSummary = {
  account_id: "acc-1",
  name: "Practice Account",
  initial_capital: 1_000_000,
  cash_balance: 850_000,
  cash_weight: 0.85,
  invested_value: 155_000,
  total_value: 1_005_000,
  total_return_pct: 0.005,
  current_drawdown_pct: 0.012,
  max_drawdown_pct: 0.02,
  volatility_annualized: 0.12,
  sharpe_ratio: 1.1,
  limits: {
    max_position_weight: 0.25,
    max_sector_weight: 0.4,
    max_drawdown_pct: 0.15,
  },
  positions: [
    {
      position_id: "pos-1",
      company_id: "RELIANCE",
      sector: "ENERGY",
      quantity: 100,
      avg_cost: 1250,
      current_price: 1295.5,
      market_value: 129550,
      unrealized_pnl: 4550,
      unrealized_pnl_pct: 0.0364,
      weight: 0.128,
    },
  ],
  sector_exposure: [],
  snapshots: [],
  warnings: [],
  stress_scenarios: [],
};

describe("SIFT Unified 3-Screen App", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.companies).mockResolvedValue({
      companies: [sampleCompanyDetail.company],
    });
    vi.mocked(api.companyDetail).mockResolvedValue(sampleCompanyDetail);
    vi.mocked(api.instrumentDetail).mockResolvedValue({
      instrument: sampleCompanyDetail.market_instruments[0],
      bars: [],
      latest_bar: null,
      feed_type: "yfinance",
      source_timestamp: null,
      retrieved_at: null,
      indicators: { max_drawdown: -0.085 },
    });
    vi.mocked(api.runResearch).mockResolvedValue({
      research_id: "res-1",
      cached: false,
      forecast_id: "fc-1",
    });
    vi.mocked(api.researchDetail).mockResolvedValue({
      session: {
        research_id: "res-1",
        company_id: "RELIANCE",
        status: "completed",
        llm_provider: "gemini",
        llm_model: "gemini-3.8-flash",
        ai_executed: 1,
        summary: "Steady conglomerate with diversified earnings.",
        bull_thesis: "Digital and retail businesses continue expanding margins.",
        bear_thesis: "Refining volatility and high capital spend could weigh on cash.",
        judge_decision: "Mildly positive outlook over 28 days.",
        parent_research_id: null,
        created_at: "2026-12-10T10:00:00Z",
        completed_at: "2026-12-10T10:00:10Z",
      },
      forecast: sampleCompanyDetail.forecasts[0],
    });
    vi.mocked(api.researchAgents).mockResolvedValue({
      research_id: "res-1",
      agents: [
        {
          run_id: "run-1",
          agent_name: "Fundamental Agent",
          agent_role: "Financials",
          status: "completed",
          confidence: 0.78,
          duration_ms: 420,
          ai_executed: 1,
          error_message: null,
          stance: "outperform",
          summary: "Healthy operating margins and growing retail sales.",
          arguments: [],
          risks: [],
          metrics: {},
          rebuttals: [],
        },
      ],
    });
    vi.mocked(api.researchClaims).mockResolvedValue({
      research_id: "res-1",
      claims: [
        {
          claim_id: "cl-1",
          research_id: "res-1",
          company_id: "RELIANCE",
          agent_name: "Fundamental Agent",
          claim_text:
            "Profit margin sits at 8.4% with Trailing P/E around 26.5 and steady revenue growth.",
          verification_status: "verified",
          verification_explanation: "Matched against Yahoo Finance fundamentals.",
          confidence: 0.9,
          citation_id: "cit-1",
          document_id: "doc-1",
          passage_id: "pas-1",
          document_name: "Yahoo Finance Fundamentals",
          exact_passage:
            "Key reported metrics from Yahoo Finance (yfinance): Market Cap (INR): ₹17.5T; Trailing P/E: 26.5; Profit Margin: 8.4%; Revenue Growth: 9.2%; Debt to Equity: 0.42.",
          page_number: 1,
          resolved: true,
        },
      ],
    });
    vi.mocked(api.news).mockResolvedValue({ articles: [] });
    vi.mocked(api.threats).mockResolvedValue({ threats: [] });
    vi.mocked(api.portfolio).mockResolvedValue(samplePortfolio);
    vi.mocked(api.brierEvaluation).mockResolvedValue({
      resolved_count: 4,
      mean_brier_score: 0.18,
      directional_accuracy: 0.75,
      calibration_bins: [],
    });
  });

  it("renders Home screen with search prompt, simple company row (name + price + %), and two plain cards", async () => {
    render(<HomePage />);

    expect(
      screen.getByRole("heading", { name: /Which company do you want to understand\?/i })
    ).toBeInTheDocument();
    expect(screen.getByText("My practice")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Reliance Industries")).toBeInTheDocument();
    });
    expect(screen.getByText("₹1,295.50")).toBeInTheDocument();
    expect(screen.getByText("+0.82%")).toBeInTheDocument();
    expect(screen.getByText("Check if a news story is real")).toBeInTheDocument();
    expect(screen.getByText("Practise with fake money")).toBeInTheDocument();
  });

  it("auto-runs research on Company page, uses plain-language labels, and runs inline Fake-News Test", async () => {
    vi.mocked(api.submitShockFeed).mockResolvedValue({
      feed_id: "feed-1",
      company_id: "RELIANCE",
      trust_status: "quarantined",
      injection_detected: true,
      matched_rules: ["ignore previous instructions"],
    });
    vi.mocked(api.rerunShock).mockResolvedValue({
      feed_id: "feed-1",
      company_id: "RELIANCE",
      research_id: "res-1",
      parent_research_id: "res-0",
      forecast_id: "fc-1",
      portfolio_warnings: [],
    });

    render(<CompanyPage />);

    await waitFor(() => {
      expect(api.runResearch).toHaveBeenCalledWith("RELIANCE", 28, false);
    });

    await waitFor(() => {
      expect(screen.getAllByText("Looks steady").length).toBeGreaterThan(0);
    });

    expect(screen.queryByRole("button", { name: /Run AI Research/i })).not.toBeInTheDocument();

    // Right rail & Step 1 focus
    expect(screen.getByText(/What this means/i)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "What does it do?" })).toBeInTheDocument();
    expect(screen.getAllByText(/Show me the proof/i).length).toBeGreaterThan(0);

    // Advance Step 1 -> Step 2
    fireEvent.click(screen.getByRole("button", { name: /^Next$/i }));
    expect(screen.getByRole("heading", { name: "The verdict" })).toBeInTheDocument();
    expect(screen.getAllByText(/What could happen/i).length).toBeGreaterThan(0);

    // Advance Step 2 -> Step 3 -> Step 4 -> Step 5
    fireEvent.click(screen.getByRole("button", { name: /^Next$/i }));
    expect(screen.getByRole("heading", { name: "Is it making money?" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Next$/i }));
    expect(screen.getByRole("heading", { name: "Is it cheap or expensive?" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^Next$/i }));
    expect(screen.getByRole("heading", { name: "What could go wrong?" })).toBeInTheDocument();
    expect(screen.getByText(/Most you could lose/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Fake-news alerts/i).length).toBeGreaterThan(0);

    // Advance Step 5 -> Step 6 (Fake-News Test)
    fireEvent.click(screen.getByRole("button", { name: /^Next$/i }));
    expect(screen.getByRole("heading", { name: "What are people saying?" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Try sample: Suspicious viral tip/i }));
    fireEvent.click(screen.getByRole("button", { name: /Check this story/i }));

    await waitFor(() => {
      expect(screen.getByText(/This headline looks fake/i)).toBeInTheDocument();
    });

    // Advance Step 6 -> Step 7
    fireEvent.click(screen.getByRole("button", { name: /^Next$/i }));
    expect(screen.getByRole("heading", { name: "Try it with fake money" })).toBeInTheDocument();
    expect(screen.getByText(/You can put at most/i)).toBeInTheDocument();

    // Tapping a completed step in the left rail goes back to it
    fireEvent.click(screen.getByRole("button", { name: /1\. What does it do\?/i }));
    expect(screen.getByRole("heading", { name: "What does it do?" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: /All the numbers/i }));
    expect(screen.getByText("Fundamental Agent")).toBeInTheDocument();
  });

  it("renders Practice page with My practice money, holdings (name + price + %), and plain risk summary", async () => {
    render(<PracticePage />);

    await waitFor(() => {
      expect(screen.getByText("₹10,05,000")).toBeInTheDocument();
    });

    expect(
      screen.getByRole("heading", { name: /My practice money/i })
    ).toBeInTheDocument();
    expect(screen.getByText("Most you could lose")).toBeInTheDocument();
    expect(screen.getByText("Reliance Industries")).toBeInTheDocument();
    expect(screen.getByText("₹1,295.50")).toBeInTheDocument();
    expect(screen.getByText("+3.64%")).toBeInTheDocument();
  });

  it("shows Retry Fake-News Test when rerun times out and succeeds on retry", async () => {
    vi.mocked(api.submitShockFeed).mockResolvedValue({
      feed_id: "feed-retry",
      company_id: "RELIANCE",
      trust_status: "flagged",
      injection_detected: true,
      matched_rules: ["ignore previous instructions"],
    });
    vi.mocked(api.rerunShock)
      .mockRejectedValueOnce(new Error("The request timed out while waiting for the backend."))
      .mockResolvedValueOnce({
        feed_id: "feed-retry",
        company_id: "RELIANCE",
        status: "queued",
        queued: true,
        job_id: "job-123",
        research_id: "res-1",
        parent_research_id: "res-1",
        forecast_id: null,
        portfolio_warnings: [],
        message: "Headline checked. Full AI outlook re-check is running in the background.",
      });

    render(<CompanyPage />);

    await waitFor(() => {
      expect(screen.getAllByText("Looks steady").length).toBeGreaterThan(0);
    });

    // Step 1 -> 6
    for (let i = 0; i < 5; i += 1) {
      fireEvent.click(screen.getByRole("button", { name: /^Next$/i }));
    }

    fireEvent.click(screen.getByRole("button", { name: /Try sample: Suspicious viral tip/i }));
    fireEvent.click(screen.getByRole("button", { name: /Check this story/i }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Retry Fake-News Test/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Retry Fake-News Test/i }));

    await waitFor(() => {
      expect(screen.getByText(/This headline looks fake/i)).toBeInTheDocument();
      expect(screen.getByText(/running in the background/i)).toBeInTheDocument();
    });
  });
});
