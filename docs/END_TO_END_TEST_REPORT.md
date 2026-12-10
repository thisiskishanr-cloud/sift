# End-to-End Test Report

**Status date:** 2026-12-10

## Environment

Local FastAPI and Next.js applications used a temporary SQLite database containing synthetic fixtures. No production database, real customer data, or live provider credentials were used.

## Verified flow

1. Local health/liveness/readiness and core market/provider/agent/news endpoints returned JSON responses.
2. `COMP_ALPHA` appeared in company search as a synthetic fixture.
3. Persisted research completed with the five deterministic agents and three verified evidence claims.
4. The forecast path returned `insufficient_data`; no numerical forecast was fabricated.
5. Gemini remained unconfigured, and provider endpoints returned empty/unavailable results where credentials or licensed feeds were missing.

## Required real-company flow

**Blocked, not passed.** `RELIANCE` search returned no mapped listing. No live Indian market bars, current news, permitted NSE/BSE feed, or Gemini key was available. Therefore real company search → market/news retrieval → live agents → evidence → validated forecast → Simple Mode was not verified.

## UI flows

- Research UI ran a forced `COMP_ALPHA` job; the persisted result contained all five deterministic agents and three verified claims, and no forecast was generated.
- Portfolio UI configured a synthetic account with ₹1,00,000, bought two virtual units and sold one; it displayed one remaining unit, ₹99,887 cash, and a ₹1,00,000 total value.
- Shock Lab processed the poisoned-document fixture, reported the prompt injection isolated before agent execution, and correctly produced no forecast with insufficient real history.
- After the production build and CORS/rate-limit middleware correction, all eight routes passed at 390px, 768px, and 1280px (24 checks) with no overflow or browser/network errors.
- Portfolio settings hydration was corrected after the first UI run showed the default ₹10,00,000 in the input despite a saved ₹1,00,000 account. The post-fix browser reload showed capital ₹1,00,000, caps 25% / 40% / 15%, one remaining unit, and no error alert.

All data-changing interactions used the isolated temporary synthetic database. They are not live financial activity.
