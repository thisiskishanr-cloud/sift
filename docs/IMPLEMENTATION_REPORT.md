# SIFT India Implementation Report

**Status date:** 2026-12-10  
**Repository:** `C:\Users\USER\Sift` · branch `main`  
**Backup branch:** `backup/pre-india-implementation-20261210`

## Existing architecture retained

- Next.js 15 / React 19 frontend.
- FastAPI backend with the existing five-agent research workflow.
- SQLite persistence, extended with additive versioned migrations; no backend replacement or PostgreSQL migration.
- Existing liquid-glass UI, evidence verification, paper portfolio, threat monitoring, and shock lab remain in place.

## Implemented

- Server-side Google Gen AI SDK provider configuration, structured Pydantic output validation, retries/timeouts, caching, and token/latency metadata. Provider use remains unavailable until `GEMINI_API_KEY` is configured.
- Additive SQLite tables for mapped Indian instruments, OHLCV bars, news metadata, provider status/sync/quota, AI usage, exchange calendars, persisted research jobs, model runs, forecasts, and outcomes.
- Provider adapters for Alpha Vantage historical daily bars and GDELT headline metadata. NSE/BSE official provider classes report licensing requirements and do not scrape undocumented endpoints.
- GDELT news deduplication, relevance ranking, stale-news detection, commentary/opinion filtering, provenance, and prompt-injection isolation. Eligible headline metadata is available to Sentiment and Integrity agents; publisher article bodies are not fetched.
- Deterministic RSI, MACD, moving averages, volatility, volume-z score, trend classification, and sector daily-return summaries from stored non-fixture data.
- Logistic-regression forecasting for 1, 5, and 20 trading sessions. It uses non-fixture bars and operator-verified symbol mappings only; it performs chronological, purged splits and walk-forward scoring. The Judge agent no longer produces numerical forecasts.
- Operator-attested exchange calendar imports and session-awareness. The API labels missing calendars as unverified; SIFT does not independently validate the submitted source.
- Provider-health, agent-status, market overview, stock search, news, model forecast/outcome, and persisted background research-job APIs.
- Production admin-key protection for the newly added provider-write operations.
- Dashboard connections for market/session status, sector performance, provider health, agent status, and stored news; a Simple/Technical explanation toggle is available.

## Tested successfully

- Backend: **52 tests passed**; `ruff check app tests` and `pip check` pass.
- Frontend: **13 Vitest tests passed**, `npm run typecheck`, and `npm run lint` pass. The lint script emits Next.js's deprecation notice for `next lint`.
- Local API smoke test against an isolated SQLite database: liveness/readiness, health, market overview, indices, provider status, agent status, news, company search, and persisted research endpoints responded. Provider-dependent endpoints correctly returned empty/unavailable data without credentials or licensed feeds.
- Fixture-backed research persists all five deterministic agents and evidence; it correctly refuses a numerical forecast when real, verified market history is unavailable.
- Logistic baseline and all three supported horizons were tested against generated test series only; no generated test series is represented as production market data.

## Blocked, partial, or not tested

- No Gemini API key is configured; real Gemini requests were not executed.
- No Alpha Vantage key is configured; live market retrieval and Indian symbol coverage were not verified.
- NSE/BSE market/index feeds require official licensing/credentials. No undocumented endpoint or scraping is used.
- Latest direct GDELT adapter call returned HTTP 429; the live news sync was not verified in the final smoke test.
- RBI/SEBI/company-announcement adapters, RSS ingestion, verified holiday calendars, and production market indices remain unconnected until permitted sources and/or operator-supplied verified data are available.
- Forecast model evaluation uses test-generated histories, not real Indian company data. No production forecast is available without a verified mapping and adequate real OHLCV history.
- Background jobs are persisted but executed in-process by FastAPI; this is not a durable distributed queue and does not provide multi-worker recovery.
- No end-to-end live Indian-company workflow, real Gemini execution, real market sync, or real news ingestion could be completed.
- Account-level authentication is not implemented. Production mutating API routes require a server-side admin key, but the browser does not carry that key; production UI writes therefore require a future authenticated server-side access design. Do not publicly expose the service yet.

## Configuration

Set server-side `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_COMPLEX_MODEL`, and `ALPHA_VANTAGE_API_KEY` only when permitted credentials are available. Configure `SIFT_ADMIN_API_KEY` for production provider-write endpoints. Never put these values in `NEXT_PUBLIC_*`.
