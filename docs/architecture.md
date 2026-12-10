# SIFT Architecture

SIFT (`sift-research`) separates deterministic financial math, evidence verification, security isolation, and multi-agent AI orchestration into clean layers:

1. **Frontend (`frontend/`)**: Next.js 15 App Router, React 19, TypeScript, Tailwind CSS v4, Recharts, Lucide Icons. Eight dedicated terminal screens connected to FastAPI REST endpoints.
2. **Backend API (`backend/app/api/routes.py`)**: FastAPI with Pydantic v2 validation, CORS restrictions, sliding-window rate limiting, and sanitized error responses.
3. **Ingestion Layer (`backend/app/ingestion/`)**: Format-agnostic parsing for CSV, JSON, TXT, Markdown, and PDF files. Extracts indexed document passages with stable `passage_id`s and page numbers.
4. **Multi-Agent Desk (`backend/app/agents/`)**:
   - **Quant Agent**: Deterministic price, volume, SMA, drawdown, and benchmark-relative calculations + optional LLM synthesis.
   - **Fundamental Agent**: Indexed filing passage extraction + claim-to-passage linking.
   - **Sentiment Agent**: News & feed polarity, contradiction detection, and narrative repetition detection.
   - **Integrity Agent**: Prompt-injection scanning, unverified rumour detection, and threat severity assignment.
   - **Judge Agent**: Synthesizes Bull/Bear debate, preserves disagreements, rejects unverified claims, and produces calibrated 3-class probabilities.
5. **Evidence Verification Engine (`backend/app/services/verification.py`)**: Independently resolves `document_id` and `passage_id` against SQLite and assigns `verified`, `partially_supported`, `unverified`, or `contradicted`.
6. **Forecasting & Evaluation (`backend/app/forecasting/`, `backend/app/evaluation/`)**: Immutable versioned forecasts, probability normalization, outcome resolution, and multiclass Brier score.
7. **Paper Portfolio & Risk Engine (`backend/app/portfolio/`)**: Deterministic backend enforcement of cash balance, max position weight, max sector exposure, max drawdown, and stress testing.
8. **Database (`backend/app/database/`)**: SQLite with WAL mode, foreign key enforcement, and indexed tables.
