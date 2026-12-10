# Data Provider Verification

**Status date:** 2026-12-10

| Provider/source | Status | Verified behavior and limitation |
|---|---|---|
| NSE official market data | `license_required` | Licensing-gated adapter/status interface; no scraping or undocumented endpoint. No license/credentials available. |
| BSE official market data | `license_required` | Licensing-gated adapter/status interface; no scraping or undocumented endpoint. No license/credentials available. |
| Alpha Vantage | `credentials_required` | Historical daily OHLCV adapter and request guard are implemented. No key is configured and Indian symbol coverage was not verified. |
| GDELT | `not_tested` in clean app state | Headline metadata adapter, dedupe, relevance, stale/opinion filters implemented. Latest direct request returned HTTP 429; no successful current ingestion is claimed. |
| Google News RSS | `not_implemented` | No adapter or retrieval was tested. |
| RBI, SEBI, company announcements | `not_implemented` | No official data endpoints are connected or claimed. |
| yfinance | `disabled` | Development/testing option only; disabled by default and not used as production data. |
| Google Gemini | `credentials_required` | Provider implemented with official SDK; no API key or real request. |

## API observations

- `/api/market/overview` returned India / INR / `Asia/Kolkata`, no stored indices or market bars, and an unverified exchange calendar.
- `/api/stocks/search?search=RELIANCE` returned an empty instrument list.
- `/api/news?include_stale=false` returned no fresh stored records.
- Provider health correctly indicated credential/license requirements. A GDELT 429 from a prior direct test is recorded above; the clean provider-health row does not imply a successful recent sync.

## Data semantics

Alpha Vantage data is historical, not live. Symbol mapping requires explicit operator verification. GDELT provider-seen timestamps are kept distinct from publisher publication times, which remain unknown unless supplied by a verified source. Exchange-calendar imports are operator-attested and are not independently validated by SIFT.
