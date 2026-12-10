"""Multiclass Brier score, probability validation, and calibration analysis."""



def validate_and_normalize_probabilities(
    prob_outperform: float,
    prob_neutral: float,
    prob_underperform: float,
    tolerance: float = 0.05,
) -> tuple[float, float, float]:
    """Validate non-negative probabilities and normalize if within tolerance."""
    probs = [prob_outperform, prob_neutral, prob_underperform]
    if any(p < 0.0 or p > 1.0 for p in probs):
        raise ValueError("All class probabilities must be between 0.0 and 1.0.")

    total = sum(probs)
    if total <= 0.0:
        raise ValueError("Probability sum must be greater than 0.")
    if abs(total - 1.0) > tolerance:
        raise ValueError(f"Probabilities sum to {total:.4f}, which deviates from 1.0 beyond tolerance {tolerance}.")

    norm = [round(p / total, 6) for p in probs]
    # Adjust largest bucket by rounding residual so exact sum == 1.0
    residual = round(1.0 - sum(norm), 6)
    max_idx = norm.index(max(norm))
    norm[max_idx] = round(norm[max_idx] + residual, 6)
    return norm[0], norm[1], norm[2]


def calculate_multiclass_brier_score(
    prob_outperform: float,
    prob_neutral: float,
    prob_underperform: float,
    actual_class: str,
) -> float:
    """
    Calculate the 3-class Brier score: sum_c (p_c - y_c)^2.
    Range: 0.0 (perfect) to 2.0 (worst possible).
    """
    if actual_class not in ("outperform", "neutral", "underperform"):
        raise ValueError(f"Invalid actual_class: {actual_class}")

    y_out = 1.0 if actual_class == "outperform" else 0.0
    y_neu = 1.0 if actual_class == "neutral" else 0.0
    y_und = 1.0 if actual_class == "underperform" else 0.0

    score = (
        (prob_outperform - y_out) ** 2
        + (prob_neutral - y_neu) ** 2
        + (prob_underperform - y_und) ** 2
    )
    return round(score, 6)


def compute_calibration_summary(outcomes: list[dict]) -> dict:
    """Aggregate resolved forecast outcomes into Brier and accuracy statistics."""
    if not outcomes:
        return {
            "resolved_count": 0,
            "mean_brier_score": None,
            "directional_accuracy": None,
            "calibration_bins": [],
        }

    brier_scores = [o["brier_score"] for o in outcomes]
    correct = 0
    bins: dict[str, dict[str, float]] = {
        "0.0-0.4": {"count": 0, "sum_pred": 0.0, "sum_actual": 0.0},
        "0.4-0.6": {"count": 0, "sum_pred": 0.0, "sum_actual": 0.0},
        "0.6-1.0": {"count": 0, "sum_pred": 0.0, "sum_actual": 0.0},
    }

    for o in outcomes:
        probs = {
            "outperform": o["prob_outperform"],
            "neutral": o["prob_neutral"],
            "underperform": o["prob_underperform"],
        }
        predicted_class = max(probs, key=probs.get)  # type: ignore[arg-type]
        top_prob = probs[predicted_class]
        hit = 1.0 if predicted_class == o["actual_class"] else 0.0
        correct += int(hit)

        if top_prob < 0.4:
            bucket = "0.0-0.4"
        elif top_prob < 0.6:
            bucket = "0.4-0.6"
        else:
            bucket = "0.6-1.0"
        bins[bucket]["count"] += 1
        bins[bucket]["sum_pred"] += top_prob
        bins[bucket]["sum_actual"] += hit

    formatted_bins = []
    for label, data in bins.items():
        cnt = int(data["count"])
        formatted_bins.append(
            {
                "range": label,
                "count": cnt,
                "avg_predicted_prob": round(data["sum_pred"] / cnt, 4) if cnt else None,
                "empirical_accuracy": round(data["sum_actual"] / cnt, 4) if cnt else None,
            }
        )

    return {
        "resolved_count": len(outcomes),
        "mean_brier_score": round(sum(brier_scores) / len(brier_scores), 6),
        "directional_accuracy": round(correct / len(outcomes), 4),
        "calibration_bins": formatted_bins,
    }
