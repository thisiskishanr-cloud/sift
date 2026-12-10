# SIFT Forecasting & Risk Methodology

## 1. Calibrated 3-Class Probabilities
Each forecast outputs three mutually exclusive, exhaustive probabilities relative to the permitted benchmark:
- `prob_outperform`
- `prob_neutral`
- `prob_underperform`

All probabilities are validated to be in `[0.0, 1.0]` and normalized so `prob_outperform + prob_neutral + prob_underperform = 1.0`. Model `confidence` is stored separately and never conflated with statistical probability.

## 2. Multiclass Brier Score
When an actual outcome `actual_class` is resolved, SIFT computes the 3-class Brier score:

$$\text{BS} = \sum_{c \in \{\text{outperform}, \text{neutral}, \text{underperform}\}} (p_c - y_c)^2$$

where $y_c = 1$ for the observed class and $0$ otherwise. Score ranges from `0.0` (perfect) to `2.0` (worst).

## 3. Deterministic Portfolio Risk Limits
All portfolio constraints are enforced in `backend/app/portfolio/engine.py`:
- **Cash constraint**: `trade_value <= cash_balance`
- **Position weight limit**: `(existing_value + trade_value) / total_value <= max_position_weight`
- **Sector exposure limit**: `sector_value / total_value <= max_sector_weight`
- **Drawdown circuit breaker**: New buy orders are blocked if `current_drawdown_pct >= max_drawdown_pct`.
- **Volatility & Sharpe**: Computed only when at least 6 portfolio snapshots (5 return observations) exist; otherwise explicitly reported as unavailable.
