# AI Agent Test Report

**Status date:** 2026-12-10

## Agents retained and connected

| Agent | Function | Current behavior |
|---|---|---|
| Quant | Deterministic price/volume calculations with optional Gemini explanation | Uses Python-calculated metrics; fixture-backed tests are not production prices. |
| Fundamental | Financial-document analysis with evidence references | Existing citation verification remains in place. |
| Sentiment | News/feed polarity and narrative analysis | Eligible, fresh GDELT headline metadata is forwarded as unverified untrusted input. |
| Integrity | Credibility and prompt-injection checks | Deterministic sanitization remains authoritative; eligible external headlines are isolated. |
| Judge | Qualitative Bull/Bear synthesis and claim rejection | No probability or expected-return fields. Numeric forecasting is delegated to the validated statistical model. |

## Verification

- Full backend workflow tests verify all five agents execute and persist findings in deterministic mode.
- Gemini client tests use a mocked SDK response to cover structured schema output, cache behavior, token metadata, timeout/retry behavior, and error handling.
- `GET /api/agents/status` reports the five agents and whether they ran with Gemini or deterministic fallback without disclosing keys.
- Sentiment/Integrity news filtering excludes stale, low-relevance, opinion, and commentary GDELT records before model exposure. Prompt-injection checks run against stored headlines.

## Not verified

- No actual Gemini request was made: no `GEMINI_API_KEY` is configured.
- Therefore real model behavior, live token usage, model availability, Gemini response quality, and live five-agent research are **not tested**.
- The final API smoke test reported five agents in deterministic mode. It did not use an Indian public company or live market/news data.

## Honest status

**Implementation:** present. **Mocked SDK tests:** pass. **Real Gemini execution:** requires credentials and is not tested. No agent-generated numeric market forecast is persisted; the Judge is qualitative.
