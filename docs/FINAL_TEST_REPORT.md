# Final Test Report — SIFT India

**Status date:** 2026-12-10

## Automated checks

- Backend full suite: **52 passed**.
- `ruff check app tests`: **passed**.
- `pip check`: **passed**.
- Frontend Vitest: **13 passed**.
- Frontend TypeScript typecheck: **passed**.
- Frontend lint: **passed**, with the configured `next lint` deprecation notice.
- Next.js production build: **passed**.
- Browser route/responsive sweep: **24/24 route/viewport combinations passed** at 390px, 768px, and 1280px; no overflow or browser/network errors.

## Live local API smoke test

The backend was run against a temporary isolated SQLite database. Verified:

- `/api/health`: `ok`, database connected.
- `/api/health/live` and `/api/health/ready`: successful; readiness confirmed database connectivity.
- `/api/market/overview`: served India/INR/IST responses; no stored indices, no market bars, and NSE/BSE calendar status was `calendar_unverified`.
- `/api/providers/health`: Alpha Vantage `credentials_required`; NSE/BSE `license_required`; GDELT `not_tested`.
- `/api/agents/status`: returned all five agents in deterministic mode.
- `/api/news?include_stale=false`: returned zero stored fresh article records.
- `/api/stocks/search?search=RELIANCE`: returned no mapped listing.
- Fixture-backed persisted research job: completed with all five deterministic agents and three verified evidence claims; result correctly reported `forecast_status=insufficient_data`.
- Synthetic portfolio UI: saved ₹1,00,000 capital, 25% / 40% / 15% risk limits, one remaining COMP_ALPHA unit; reload displayed those saved settings.
- Synthetic poisoned-document UI flow: injection reported isolated; no numerical forecast generated without sufficient verified history.

The direct GDELT adapter request made during implementation returned HTTP 429. No successful live news ingestion is claimed.

## Not performed / blocked

- Live Gemini run: no key.
- Live Alpha Vantage market sync: no key and no verified India symbol coverage.
- Licensed official NSE/BSE market or index feed: no license/credentials.
- Real company search + live market + news + Gemini agents + evidence + real forecast E2E: blocked by those external dependencies.
- Public deployment test with production authentication/secrets: not performed.
- Real-company workflow: blocked by missing mapping, market/news data, credentials, and/or licenses.

## Conclusion

The application starts, automated tests pass, and the implemented data/forecast paths fail honestly when evidence or credentials are missing. This is **not yet a fully live Indian financial intelligence service**. A shared production admin key protects mutating API routes, but account-level authentication is absent and production UI writes need a future authenticated server-side design; see [SECURITY_AUDIT.md](./SECURITY_AUDIT.md). Do not expose publicly until that is addressed.
