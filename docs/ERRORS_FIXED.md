# Errors Fixed

**Status date:** 2026-12-10

## Backend and API

- Added liveness/readiness endpoints and explicit database, provider, Gemini, job, and version status.
- Extended production admin-key checks to legacy mutating routes; stale provider health no longer presents as available.
- Corrected news search to use mapped company names rather than arbitrary descriptions.
- Preserved portfolio positions and snapshots during reconfiguration; reject capital changes after trade history.
- Hydrate the portfolio configuration form from the persisted account so the displayed capital/limits do not revert to misleading defaults after reload.
- Enforced upload size limits and duplicate-name handling; surface upload persistence failures.
- Replaced deprecated Starlette 413/422 status constants and corrected Ruff import ordering.
- Kept CORS headers on rate-limit `429` responses by ensuring CORS wraps the rate limiter; added an integration test for browser-visible throttling errors.
- Added frontend API timeout, bounded transient GET retry, and explicit handling for non-JSON or invalid top-level responses.

## Frontend and data semantics

- Backend-health failures now display visibly instead of being swallowed.
- Hid nonessential header controls below the small-screen breakpoint after browser measurement found horizontal overflow at 390px.
- Research polling now has a three-minute bound and clears stale company details while switching.
- Replaced a misleading research-session count presented as agent stages with an accurate research-run label.
- Date-only market timestamps no longer display an invented IST time; added a focused formatting test.
- Portfolio configuration action text now reflects applying settings rather than deleting/replacing history.

## Remaining blockers (not fixed by code changes)

- Live Gemini and Alpha Vantage require credentials; NSE/BSE sources require licensed access; GDELT was rate-limited.
- No mapped RELIANCE listing or real market/news data was available for end-to-end verification.
- No account-level authentication exists; the shared production admin key is not available to the browser.
- Background jobs remain in-process, and the API client does not validate every response field against complete runtime schemas.
