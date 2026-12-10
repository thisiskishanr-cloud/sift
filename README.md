# SIFT — Autonomous Multi-Agent Financial Intelligence & Research Platform

**Tagline:** *Find the signal. Question the noise.*

## 1. Project Description
SIFT (`sift-research`) is an autonomous AI research desk built for the PromptWaves challenge. It separates useful market information from noise, verifies every factual claim against indexed source passages, orchestrates a five-agent Bull/Bear debate, produces calibrated 3-class probability forecasts evaluated with multiclass Brier scores, detects manipulation/prompt-injection threats, and manages a risk-constrained paper portfolio.

## 2. Problem Statement
Conventional financial chatbots hallucinate citations, conflate model confidence with statistical probability, fail to isolate prompt-injection attacks inside untrusted documents, and lack deterministic risk controls.

## 3. Solution Overview
SIFT enforces a strict separation between:
- **Deterministic financial & risk math** (Python/NumPy/Pandas)
- **Independent multi-agent reasoning** (5 specialised agents with structured Pydantic schemas)
- **Independent citation verification** (resolving claims against indexed SQLite passages)
- **Security & integrity isolation** (neutralizing and quarantining untrusted feed/document instructions)

## 4. Main Features
- **Overview Dashboard**: Live telemetry, dataset upload (CSV, JSON, TXT, MD, PDF), synthetic fixture loader, and AI provider status.
- **Research Desk**: Search anonymised companies, inspect scoped price/benchmark charts, and run/rerun the 5-agent workflow with fingerprint caching.
- **Agent Debate Room**: Side-by-side Bull vs Bear cases, rebuttals, individual agent findings, and Judge Agent synthesis.
- **Evidence Vault**: Claim-level verification (`verified`, `partially_supported`, `unverified`, `contradicted`) with exact supporting passages and page numbers.
- **Threat Monitor**: Prompt-injection isolation, unverified rumour alerts, coordinated narrative detection, and safe plain-text inspection.
- **Forecast Centre**: Calibrated 3-class probabilities summing to 100%, immutable forecast versions, outcome resolution, and multiclass Brier score evaluation.
- **Paper Portfolio**: Virtual capital simulation with backend-enforced position, sector, cash, and drawdown limits plus stress testing.
- **Market Shock Lab**: Live feed ingestion with preset **Real Shock**, **Fake Shock**, and **Poisoned Document** scenarios and before/after diffing.

## 5. Architecture
See [docs/architecture.md](docs/architecture.md) for the full layered architecture.

## 6. Agent Descriptions
1. **Quant Agent (`quant`)**: Analyses historical prices, volume z-scores, SMAs, drawdowns, and benchmark-relative returns.
2. **Fundamental Agent (`fundamental`)**: Analyses indexed filings and links factual claims to exact `document_id` and `passage_id` references.
3. **Sentiment Agent (`sentiment`)**: Analyses news/feed polarity, contradictory reports, and repeated narratives.
4. **Integrity Agent (`integrity`)**: Detects prompt injection, unverified rumours, and manipulation patterns; assigns threat severity.
5. **Judge Agent (`judge`)**: Synthesizes Bull/Bear debate, preserves disagreements, discounts unverified claims, and emits calibrated probabilities.

## 7. Technology Stack
- **Frontend**: Next.js 15, React 19, TypeScript, Tailwind CSS v4, Recharts, Lucide Icons, Vitest, React Testing Library
- **Backend**: Python, FastAPI, Pydantic v2, Pandas, NumPy, scikit-learn, PyPDF, yfinance, SQLite, Pytest

## 8. Installation
```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate   # Windows (or source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt

# Frontend
cd ../frontend
npm install
```

## 9. Environment Configuration
Copy `.env.example` to `.env` and configure as needed:
- `SIFT_LLM_PROVIDER`: `none` | `openai` | `gemini` | `anthropic` | `openai_compatible` | `ollama`
- `SIFT_LLM_MODEL`: Model identifier (e.g., `gpt-4o-mini`, `gemini-2.5-flash`, `llama3.1`)
- `SIFT_LLM_API_KEY`: Provider API key (never committed or exposed to frontend)
- `SIFT_LLM_BASE_URL`: Optional custom/Ollama endpoint URL
- `SIFT_DATABASE_URL`: SQLite path (default `sqlite:///./data/sift.db`)
- `NEXT_PUBLIC_API_BASE_URL`: Backend URL for frontend (default `http://localhost:8000`)

When `SIFT_LLM_PROVIDER=none`, SIFT explicitly reports `AI: Unconfigured (Deterministic)` and runs deterministic quantitative, filing-extraction, and security-verification pipelines without fabricating LLM execution.

## 10. Market Data Sources & Setup
- **Live & Historical NSE Data (`yfinance`)**: Market prices, volumes, index benchmarks (`^NSEI` NIFTY 50, `^BSESN` SENSEX, `^NSEBANK` BANK NIFTY), fundamental snapshots, and ticker news for NSE `.NS` equities (e.g., `RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, `ICICIBANK.NS`, `BHARTIARTL.NS`, `SBIN.NS`, `ITC.NS`, `LT.NS`, `SUNPHARMA.NS`) are sourced from **Yahoo Finance via `yfinance`**.
  - Enable with `SIFT_ENABLE_DEV_YFINANCE=true` and `SIFT_STRICT_DATASET_ONLY=false` in `.env`.
  - Sync from the Overview Dashboard (`Sync Live NSE (yfinance)`), via `POST /api/market/yfinance/sync`, or via `python backend/scripts/run_live_nse_pipeline.py` (which also exports `outputs/forecasts.json` and `outputs/paper_portfolio.json`).
- **Custom Dataset Upload**: Upload CSV, JSON, TXT, MD, or PDF files directly via the Overview Dashboard (`Upload Dataset` / `Add Dataset Files`) or `POST /api/dataset/upload`.
- **Synthetic Test Fixtures**: Isolated synthetic fixtures live in `data/fixtures/` and are strictly tagged `is_fixture=1` (`[SYNTHETIC FIXTURE]`).

## 11. Running Frontend and Backend
```bash
# Terminal 1 — Backend
cd backend
uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend
cd frontend
npm run dev
```
Open `http://localhost:3000`.

## 12. Testing Instructions
```bash
# Backend tests (Pytest)
cd backend
pytest

# Frontend tests (Vitest + React Testing Library)
cd frontend
npm test
npm run typecheck
npm run build
```

## 13. Forecasting Methodology
See [docs/methodology.md](docs/methodology.md).

## 14. Citation Verification Methodology
`backend/app/services/verification.py` independently resolves every agent claim's `document_id` and `passage_id` against SQLite. Unresolved citations are marked `UNAVAILABLE` and `unverified`. Lexical and numeric alignment plus polarity contradiction checks prevent unsupported claims from appearing as verified.

## 15. Risk Management Methodology
See [docs/methodology.md](docs/methodology.md).

## 16. Security Considerations
See [docs/security.md](docs/security.md).

## 17. Known Limitations & Outputs
- Without an external LLM API key or local Ollama model configured, agent reasoning runs in deterministic mode only.
- `yfinance` provides delayed/historical Yahoo Finance market data for NSE `.NS` tickers and should not be treated as a real-time exchange feed.
- Generated live NSE forecasts and paper portfolio outputs are saved in `outputs/forecasts.json` and `outputs/paper_portfolio.json`.

## 18. AI Coding Assistant Disclosure
This codebase was implemented with the assistance of an AI coding agent (Antigravity / Gemini) and verified through automated tests and production builds.

## 19. Model and Provider Disclosure
SIFT uses a provider-independent `LLMClient` (`backend/app/agents/llm_client.py`) supporting OpenAI, Gemini, Anthropic, Ollama, and OpenAI-compatible endpoints via environment variables.

## 20. Paper-Trading and Educational-Use Disclaimer
SIFT is a simulated financial research and paper-trading platform for educational and hackathon evaluation purposes only. It does **not** connect to any brokerage, execute real-money trades, or constitute investment advice.
