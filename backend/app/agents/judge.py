"""Agent 5 — Judge Agent: qualitative Bull/Bear synthesis and claim rejection."""

from typing import Any

from app.agents.llm_client import LLMClient
from app.agents.prompts import JUDGE_SYSTEM_PROMPT
from app.schemas.agents import (
    FundamentalAgentOutput,
    IntegrityAgentOutput,
    JudgeAgentOutput,
    QuantAgentOutput,
    SentimentAgentOutput,
)


def _deterministic_judge_output(
    company_id: str,
    quant: QuantAgentOutput,
    fundamental: FundamentalAgentOutput,
    sentiment: SentimentAgentOutput,
    integrity: IntegrityAgentOutput,
    verified_claims: list[dict[str, Any]],
) -> JudgeAgentOutput:
    bull_points: list[str] = []
    bear_points: list[str] = []
    rebuttals: list[str] = []
    uncertainties: list[str] = []
    rejected: list[str] = []

    if quant.stance == "bullish":
        bull_points.extend(quant.trend_signals[:2])
    elif quant.stance == "bearish":
        bear_points.extend(quant.trend_signals[:2])
    else:
        uncertainties.append("Quantitative price trend is neutral/range-bound.")

    bull_points.extend(fundamental.strengths[:2])
    bear_points.extend(fundamental.weaknesses[:2])

    if sentiment.stance == "bullish":
        bull_points.extend(sentiment.positive_drivers[:2])
    elif sentiment.stance == "bearish":
        bear_points.extend(sentiment.negative_drivers[:2])

    for c in verified_claims:
        if c["verification_status"] in ("unverified", "contradicted"):
            rejected.append(f"[{c['verification_status'].upper()}] {c['claim_text'][:140]}")

    if integrity.threats:
        rebuttals.append(
            f"Integrity Agent flagged {len(integrity.threats)} threat(s); unverified rumours and injected instructions are discounted from the thesis."
        )
    if quant.stance != fundamental.stance and "neutral" not in (quant.stance, fundamental.stance):
        rebuttals.append(
            f"Disagreement preserved: Quant Agent is {quant.stance} while Fundamental Agent is {fundamental.stance}."
        )

    # Qualitative stance is not a statistical probability or forecast.
    score = 0.0
    stance_map = {"bullish": 1.0, "neutral": 0.0, "bearish": -1.0}
    score += 0.45 * stance_map.get(quant.stance, 0.0)
    score += 0.40 * stance_map.get(fundamental.stance, 0.0)
    # Zero out sentiment weight when integrity threats (unverified rumours or prompt injections) are active
    sent_weight = 0.0 if integrity.threats else 0.15
    score += sent_weight * stance_map.get(sentiment.stance, 0.0)

    if score > 0.15:
        final_stance = "outperform"
    elif score < -0.15:
        final_stance = "underperform"
    else:
        final_stance = "neutral"

    bull_case = " ".join(bull_points) if bull_points else "No strong bullish catalysts verified in current dataset."
    bear_case = " ".join(bear_points) if bear_points else "No severe bearish fundamentals verified in current dataset."

    return JudgeAgentOutput(
        final_stance=final_stance,
        bull_case=bull_case,
        bear_case=bear_case,
        rebuttals=rebuttals or ["Agents largely aligned on available evidence."],
        unresolved_uncertainties=uncertainties or ["Forward macro sensitivity remains uncertain."],
        rejected_claims=rejected,
        final_thesis=(
            f"For {company_id}, the Judge's qualitative synthesis is {final_stance}, "
            "based on available filings, market evidence, and integrity filtering. "
            "This is not a numerical forecast."
        ),
        rationale=(
            f"Quant={quant.stance} (conf={quant.confidence:.2f}), "
            f"Fundamental={fundamental.stance} (conf={fundamental.confidence:.2f}), "
            f"Sentiment={sentiment.stance}, Integrity={integrity.stance} ({len(integrity.threats)} alerts)."
        ),
    )


async def run_judge_agent(
    company_id: str,
    quant: QuantAgentOutput,
    fundamental: FundamentalAgentOutput,
    sentiment: SentimentAgentOutput,
    integrity: IntegrityAgentOutput,
    verified_claims: list[dict[str, Any]],
    llm_client: LLMClient,
) -> tuple[JudgeAgentOutput, bool, str | None]:
    """Execute the qualitative Judge Agent without asking it for numerical forecasts."""
    det_out = _deterministic_judge_output(company_id, quant, fundamental, sentiment, integrity, verified_claims)

    if not llm_client.is_configured:
        return det_out, False, None

    user_prompt = (
        f"Company Code: {company_id}\n\n"
        f"Quant Agent:\n{quant.model_dump_json(indent=2)}\n\n"
        f"Fundamental Agent:\n{fundamental.model_dump_json(indent=2)}\n\n"
        f"Sentiment Agent:\n{sentiment.model_dump_json(indent=2)}\n\n"
        f"Integrity Agent:\n{integrity.model_dump_json(indent=2)}\n\n"
        f"Verified Claims Summary:\n{[{k: v for k, v in c.items() if k != 'citation'} for c in verified_claims]}\n"
    )
    llm_out, res = await llm_client.generate_structured(
        JUDGE_SYSTEM_PROMPT,
        user_prompt,
        JudgeAgentOutput,
        purpose="judge",
        complex_task=True,
    )
    if llm_out is not None:
        return llm_out, True, None
    return det_out, False, res.error
