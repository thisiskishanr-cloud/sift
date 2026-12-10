# TEST RESULTS

> **Current status (2026-12-10):** The original results below are a historical 2026-12-09 snapshot. The current run is documented in [FINAL_TEST_REPORT.md](./FINAL_TEST_REPORT.md): backend 52 passed, full Ruff and `pip check` passed, frontend 13 passed, typecheck/lint and production build passed, and all 24 responsive browser route checks passed. External Gemini/market/news integrations remain credential-, licensing-, or rate-limit-blocked.

**Audit Date:** 2026-12-09

## 1. Backend Pytest (`backend\.venv\Scripts\pytest.exe -v`)
- **Result:** `14 passed, 0 failed, 0 skipped` (0.78s)
- **Test Files:**
  - `tests/test_forecasting_and_portfolio.py` (3 passed)
  - `tests/test_ingestion.py` (5 passed)
  - `tests/test_llm_client.py` (3 passed)
  - `tests/test_research_and_shock_e2e.py` (1 passed — covers full E2E + Real Shock, Fake Shock, Poisoned Document)
  - `tests/test_verification_and_security.py` (2 passed)

## 2. Frontend Checks (`frontend/`)
- **`npm run typecheck` (`tsc --noEmit`):** PASS (0 errors)
- **`npm run lint` (`next lint`):** PASS (`✔ No ESLint warnings or errors`)
- **`npm test` (`vitest run`):** `4 passed, 0 failed, 0 skipped` (`tests/pages.test.tsx`)
- **`npm run build` (`next build`):** PASS (all 11 static pages / 8 app routes compiled cleanly)

## 3. Live Startup Smoke Test
- **`uvicorn app.main:app --host 127.0.0.1 --port 8000` + `GET /api/health`:** PASS (`200 OK`, `database_connected: true`)

## 4. Not Executed
- `ruff` Python linter (network timeout during wheel download) — NOT TESTED
- `Playwright` browser E2E — NOT TESTED
- Live external LLM API execution (`SIFT_LLM_PROVIDER=none`) — NOT VERIFIED
