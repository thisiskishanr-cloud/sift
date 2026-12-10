# SIFT India Data Provider Status

**Status date:** 2026-12-10

| Provider/source | Status | What is implemented | Evidence / limitation |
|---|---|---|---|
| NSE official market data | `license_required` | Adapter/status interface only; no scraping | No licensed credentials or documented public data feed available in this implementation. |
| BSE official market data | `license_required` | Adapter/status interface only; no scraping | No licensed credentials or documented public data feed available in this implementation. |
| Alpha Vantage | `credentials_required` | Historical daily OHLCV adapter, explicit operator-entered symbol mapping, rolling local 25-request/24h guard, provenance and cache | No key configured; no live request made; India symbol coverage is not assumed. Feed is historical, not live. |
| GDELT Article List | `not_tested` in clean app state; latest direct adapter attempt returned HTTP 429 | Headline/URL/publisher/provider-seen metadata only, deduplication, relevance, stale and opinion filters | No article body is fetched. `seendate` is not treated as publisher publication time. Direct API use was rate-limited during verification. |
| Google News RSS | `not_implemented` | None | Not connected or tested. |
| RBI, SEBI, official company announcements | `not_implemented` / source access not verified | No live adapters | No endpoints or data are claimed. |
| yfinance | `disabled` | Development/testing setting exists and defaults off | Never presented as production data. |
| Google Gemini | `credentials_required` | Official `google-genai` SDK provider, structured response schemas, caching, retries, timeout and usage metadata | No `GEMINI_API_KEY`; mocked SDK tests only, no real call. |

## Data semantics

- Prices are stored with provider, source timestamp, retrieval time, and feed classification. Alpha Vantage bars are historical.
- NSE/BSE symbol mappings are unverified when registered. Forecasts require explicit operator attestation; SIFT does not independently resolve a symbol.
- News records contain headline metadata only, with the original URL and publisher. GDELT provider-seen time is stored separately from `published_at`, which remains null when not supplied as a verified publication timestamp.
- Exchange calendars can be imported from an HTTPS NSE/BSE source by an authenticated operator. The UI/API clearly reports an unverified calendar when none is imported; SIFT does not autonomously scrape holiday pages.
- The final live API smoke test returned zero indices and zero stored fresh news items, as expected without permitted feeds/credentials.

No provider should be described as live or operational beyond these explicit statuses.
