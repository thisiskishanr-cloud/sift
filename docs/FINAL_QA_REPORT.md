# FINAL QA REPORT

> **Historical snapshot:** This report describes the pre-India implementation as of 2026-12-09. Its forecast/shock conclusions do not describe the current model-gated forecast behavior. See [FINAL_TEST_REPORT.md](./FINAL_TEST_REPORT.md) and [IMPLEMENTATION_REPORT.md](./IMPLEMENTATION_REPORT.md) for the current results and blockers.

**PROJECT:** SIFT — Autonomous Multi-Agent Financial Intelligence Platform  
**AUDIT DATE:** 2026-12-09  
**ENVIRONMENT:** Windows, Python 3.14.4, Node.js v24.14.1, npm 11.11.0, FastAPI 0.166.0, Next.js 15.5.29, SQLite (WAL mode)

---

## 1. CODE QUALITY
- **Status:** PASS (with minor note)
- **Findings & Fixes:**
  - `frontend/components/ui.tsx`: `Card` required `children`, causing a `tsc --noEmit` error on loading skeletons in `frontend/app/page.tsx`. Fixed by making `children?: React.ReactNode` optional.
  - `frontend/.eslintrc.json`: Missing ESLint configuration caused `next lint` to prompt interactively. Added `.eslintrc.json` and installed `eslint` + `eslint-config-next`.
  - `backend/Dockerfile` & `frontend/Dockerfile`: Referenced by `docker-compose.yml` but missing; created both Dockerfiles.
- **Note:** Python `ruff` linter was not executed due to network timeout during wheel download.

## 2. SECURITY
- **Status:** PASS
- **Findings & Fixes:**
  - Verified prompt-injection isolation (`backend/app/security/sanitizer.py`) neutralizes `<system>` tags, detects instruction overrides, and wraps untrusted data in `[BEGIN UNTRUSTED DATA ...]` boundaries.
  - Verified upload validation (`backend/app/security/validation.py`) enforces allowed extensions, MIME types, file size limits, and `safe_resolve_within` path-traversal protection.
  - Verified all SQL queries use parameterized `?` bindings and no secrets are exposed via `/api/health` or `/api/dashboard`.
  - See [SECURITY_AUDIT.md](SECURITY_AUDIT.md).

## 3. EFFICIENCY
- **Status:** PASS
- **Findings:**
  - `compute_company_data_fingerprint` caches identical completed research sessions (`cached: true` verified in `test_research_and_shock_e2e.py`).
  - Four specialist agents (`quant`, `fundamental`, `sentiment`, `integrity`) execute concurrently via `asyncio.gather` before sequential SQLite persistence.
  - SQLite indexes created on all primary lookup keys (`company_id`, `research_id`, `verification_status`, `severity`).

## 4. TESTING
- **Status:** PASS
- **Results:**
  - **Backend (`pytest -v`):** 14 passed, 0 failed, 0 skipped (0.78s).
  - **Frontend (`vitest run`):** 4 passed, 0 failed, 0 skipped (2.76s).
  - **Frontend TypeScript (`tsc --noEmit`):** 0 errors.
  - **Frontend ESLint (`npm run lint`):** 0 warnings, 0 errors.
  - **Playwright Browser E2E:** NOT TESTED (Playwright not installed).
  - See [TEST_RESULTS.md](TEST_RESULTS.md).

## 5. ACCESSIBILITY
- **Status:** PASS (Code & Static Audit)
- **Findings & Fixes:**
  - Added "Skip to main content" keyboard link and `#main-content` target in `frontend/components/AppShell.tsx`.
  - Verified `:focus-visible` outlines and `prefers-reduced-motion` rules in `frontend/app/globals.css`.
  - Verified `StatusBadge` pairs icons with text labels (never color alone).
  - See [ACCESSIBILITY_AUDIT.md](ACCESSIBILITY_AUDIT.md).

## 6. PROBLEM STATEMENT ALIGNMENT
- **Status:** PASS (7/8 fully verified, 1 partially verified without external LLM key)
- See [PROMPTWAVES_ALIGNMENT.md](PROMPTWAVES_ALIGNMENT.md).

## 7. AI AGENT VERIFICATION
- **Quant, Fundamental, Sentiment, Integrity, Judge:** All 5 agents verified in deterministic mode via `test_full_end_to_end_research_and_shock_lab` (distinct roles, schemas, and DB persistence).
- **Live External LLM Execution:** NOT VERIFIED (no external API key or local Ollama endpoint configured; `LLMClient` structured JSON parsing verified with mocked `_dispatch_request` in `test_llm_client.py`).

## 8. EVIDENCE VERIFICATION
- **Status:** PASS
- Verified in `test_citation_resolution_and_unsupported_claim_rejection`: valid passage marked `verified`, nonexistent document marked `unverified` with `document_name == "UNAVAILABLE"`, polarity contradiction marked `contradicted`.

## 9. FORECASTING
- **Status:** PASS
- Verified in `test_forecasting_and_portfolio.py`: probability normalization sums to `1.0`, out-of-tolerance sums raise `ValueError`, 3-class Brier score (`0.0` perfect, `2.0` worst, exact formula verified), and calibration summary.

## 10. PAPER PORTFOLIO
- **Status:** PASS
- Verified in `test_portfolio_limits_enforced_in_backend`: valid buy succeeds, overweight buy rejected (`422`), oversell rejected (`422`), cash/sector/drawdown limits enforced server-side.

## 11. MARKET SHOCK
- **Status:** PASS
- **Fix Applied:** Updated `backend/app/agents/judge.py` (`sent_weight = 0.0 if integrity.threats else 0.15`) so unverified rumours (`Fake Shock`) do not shift forecast probabilities.
- Verified all 3 scenarios in `test_full_end_to_end_research_and_shock_lab`:
  - **Real Shock (RBI rate hike on `COMP_GAMMA`):** Updates forecast `prob_underperform`.
  - **Fake Shock (Fraud rumour on `COMP_BETA`):** Flagged as `unverified_rumour`; `prob_outperform` unchanged.
  - **Poisoned Document (`COMP_ALPHA`):** `prompt_injection` isolated (`trust_status == "flagged"`), malicious override ignored.

## 12. FRONTEND
- **Status:** PASS
- All 8 routes (`/`, `/research`, `/debate`, `/evidence`, `/threats`, `/forecasts`, `/portfolio`, `/shock-lab`) compiled and prerendered cleanly in `next build`.

## 13. DEPLOYMENT
- **Status:** PASS (Local & Build Verified)
- `next build` passed; `uvicorn app.main:app` started cleanly and `/api/health` returned `200 OK`; `docker-compose.yml` + `backend/Dockerfile` + `frontend/Dockerfile` present.

## 14. REMAINING ISSUES
- External LLM provider calls (`OpenAI` / `Gemini` / `Anthropic` / `Ollama`) require user-supplied credentials in `.env`.
- Organisers' official PromptWaves dataset was not in the workspace and must be uploaded via `/api/dataset/upload` or the Overview Dashboard.
- `ruff` Python linter and `Playwright` browser E2E were not executed in this environment.

## 15. FINAL VERDICT
**READY WITH MINOR LIMITATIONS** — All core engines, security controls, deterministic calculations, tests, and production builds pass; live LLM reasoning and official dataset ingestion await external credentials and the organisers' dataset files.
