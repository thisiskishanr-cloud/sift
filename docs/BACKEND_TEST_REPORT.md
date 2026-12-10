# Backend Test Report

**Status date:** 2026-12-10

## Automated checks

- `backend\.venv\Scripts\python.exe -m pytest -q`: **52 passed**.
- `ruff check app tests`: passed.
- `python -m pip check`: passed; no broken requirements reported.
- Tests cover migrations/schema, provider adapters and status, Gemini client behavior with a mocked SDK, agent workflow, news filtering, forecast validation, portfolio safeguards/history, upload limits, admin-write guards, health/readiness, research jobs, and CORS headers on rate-limited responses.

## Local API verification

The FastAPI application was started with an isolated temporary SQLite database. These endpoints responded successfully:

- `/api/health/live`, `/api/health/ready`, `/api/health`
- `/api/market/overview`, `/api/market/indices`
- `/api/stocks/search?search=RELIANCE`
- `/api/news?include_stale=false`
- `/api/providers/health`, `/api/agents/status`
- `/api/research`, research detail, agents, and claims

Readiness reported the database connected. Market indices and fresh news were empty; RELIANCE search returned no mapping. These are honest unavailable-data responses, not successful live feed retrieval.

## Fixture-backed workflow

A persisted `COMP_ALPHA` research job completed. API verification found all five agents (`quant`, `fundamental`, `sentiment`, `integrity`, `judge`), three verified evidence claims, and `forecast_status=insufficient_data`. This is a synthetic fixture workflow, not an Indian-company analysis.

## Not verified

Real Gemini execution, licensed NSE/BSE data, Alpha Vantage sync, a successful current GDELT sync, production deployment with secrets, and real-company forecasting were not tested. See [DATA_PROVIDER_VERIFICATION.md](./DATA_PROVIDER_VERIFICATION.md).
