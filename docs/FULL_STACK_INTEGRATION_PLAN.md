# SIFT Full-Stack Integration Plan

**Status:** Implemented with external-provider and production-readiness limitations
**Repository:** `hadiaymen/Sift` · branch `main`
**Backup branch:** `backup/pre-india-implementation-20261210`

## Preserved architecture

- Next.js 15 / React 19 frontend and existing Liquid Glass interface.
- FastAPI backend and the existing five-agent research workflow.
- SQLite persistence with additive versioned migrations. PostgreSQL was not introduced because replacing the working persistence layer was not justified.

## Stages and disposition

| Stage | Work | Status |
|---|---|---|
| 1. Repository audit | Inspect routes, storage, agents, forecasting, auth, environment, and deployment. Preserve the existing implementation and create a backup branch. | Complete |
| 2. Gemini | Add server-side Google Gen AI provider configuration, structured output validation, retries/timeouts, caching, and usage metadata. | Implemented; live calls require `GEMINI_API_KEY` |
| 3. Market data | Add modular Alpha Vantage historical-data and official NSE/BSE licensing-gated adapters; require operator-confirmed symbol mapping. | Partial; keys, coverage, and licenses unavailable |
| 4. News | Normalize and deduplicate GDELT headline metadata, rank relevance, flag stale/opinion records, and isolate external text. | Implemented for metadata; live retrieval rate-limited; article-body extraction not performed |
| 5. Database | Add additive SQLite migrations for instruments, OHLCV, news/provider status, usage, calendars, jobs, forecasts, and outcomes. | Complete; PostgreSQL not applicable to retained architecture |
| 6. Agents | Connect Quant, Fundamental, Sentiment, Integrity, and Judge to Gemini with deterministic fallback and evidence checks. | Deterministic flow tested; real Gemini execution blocked |
| 7. Market analysis | Add deterministic indicators and sector/trend summaries from stored non-fixture data. | Implemented; no live Indian market observations available |
| 8. Forecasting | Add chronological logistic-regression baseline, walk-forward scoring, calibration/Brier reporting, and 1/5/20-session horizons. | Software-tested on generated data; production forecast unavailable without eligible real history |
| 9. Frontend | Connect dashboard, research, evidence, agents, forecasts, portfolio, threats, and shock lab to backend data. Add freshness, provider state, INR/IST, and Simple/Technical mode. | Integrated; fixture-backed UI flows only |
| 10. Verification | Run focused/full tests, startup/API checks, browser flows, and responsive checks; document incomplete integrations. | Automated checks pass; live provider and real-company E2E blocked |

## Release gate

Do not treat this plan as evidence that live feeds or Gemini are operational. Configure permitted credentials/licenses, verify Indian symbol coverage, provide account-level authentication for production UI writes, and repeat the real-company end-to-end test before public deployment. See [FULL_STACK_INTEGRATION_REPORT.md](./FULL_STACK_INTEGRATION_REPORT.md).
