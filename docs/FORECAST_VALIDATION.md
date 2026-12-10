# Forecast Validation Report

**Status date:** 2026-12-10

## Numerical forecast method

- Model: scikit-learn multinomial logistic regression with a training-only standard scaler.
- Horizons: 1, 5, and 20 trading sessions.
- Inputs: log returns over 1/5/20 sessions, 5-vs-20-session moving-average ratio, 20-session return volatility, and 20-session volume z-score.
- Labels: rise/stable/fall based on horizon-scaled absolute-return thresholds. This classifier does not estimate return magnitude.
- Eligibility: operator-verified NSE/BSE mapping plus non-fixture daily OHLCV history; at least 130 bars for the 20-session horizon, with additional chronological partition and class-availability checks.
- Validation: chronological 70/15/15 partitions, purged by the forecast horizon to prevent label leakage; expanding-window walk-forward predictions over up to the latest 30 eligible samples.
- Metrics: multiclass Brier score and top-class expected calibration error on holdout data; walk-forward Brier score; resolved outcomes have a separate Brier-scored history API.
- Calendar: imported operator-attested annual NSE/BSE calendars are applied to target-session dates. Without a verified calendar, target dates are labelled weekday estimates; missing holiday coverage is never presented as verified.

## Tests

- Tests exercise insufficient-data rejection, fixture exclusion, all three horizons, probabilities summing to one, chronological partitions, Brier/calibration output, verified holiday exclusion, and outcome resolution.
- The research API end-to-end test confirms probabilities persisted to the legacy-compatible forecast response exactly match the model forecast and that Judge findings contain no probability fields.
- Fixture-only research returns no forecast and an explicit `insufficient_data` status.

## Results and limitations

- The algorithm and validation logic pass on generated test histories. These tests are software checks, not evidence of predictive performance.
- There is no real Indian market series in the final smoke test; no real-company forecast, calibration claim, or model-performance claim is made.
- NSE/BSE official feeds require licensing; Alpha Vantage credentials and verified India symbol coverage are absent.
- No forecast is created until the above data and mapping conditions are met.
