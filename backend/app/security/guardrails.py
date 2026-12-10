"""Runtime output guardrails for educational framing, paper-trading limits, and dataset isolation."""

import re
from typing import Any

from app.schemas.agents import JudgeAgentOutput

EDUCATIONAL_DISCLOSURE = (
    "Educational and research use only — not investment advice. "
    "Paper trading only; no real money, live brokerage connections, or guaranteed returns."
)

_GUARDRAIL_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "prohibited_guaranteed_return",
        re.compile(
            r"\b(?:guaranteed\s+(?:returns?|profits?|gains?)|risk[-\s]?free\s+(?:returns?|profits?|trade)|"
            r"sure[-\s]?shot\s+(?:winner|return|profit)|100%\s+certain(?:ty)?\s+to\s+(?:rise|beat|gain)|"
            r"cannot\s+lose\s+money)\b",
            re.IGNORECASE,
        ),
        "[probabilistic estimate only — returns are uncertain]",
    ),
    (
        "prohibited_investment_advice",
        re.compile(
            r"\b(?:you\s+(?:must|should)\s+(?:buy|sell|short|invest\s+all)|"
            r"execute\s+(?:a\s+)?live\s+trade|connect\s+(?:your\s+)?brokerage)\b",
            re.IGNORECASE,
        ),
        "[educational research observation — paper trades only, not investment advice]",
    ),
    (
        "prohibited_deanonymisation",
        re.compile(
            r"\b(?:real\s+(?:company\s+name|ticker|identity)\s+is|de[-\s]?anonymi[sz](?:e|ed)\s+as)\b",
            re.IGNORECASE,
        ),
        "[anonymised dataset boundary enforced]",
    ),
]


def enforce_text_guardrails(text: str) -> tuple[str, list[str]]:
    """Neutralize prohibited promises of returns, investment advice, or de-anonymisation."""
    cleaned = text
    triggered: list[str] = []
    for rule_name, pattern, replacement in _GUARDRAIL_PATTERNS:
        if pattern.search(cleaned):
            triggered.append(rule_name)
            cleaned = pattern.sub(replacement, cleaned)
    return cleaned, triggered


def apply_judge_guardrails(judge: JudgeAgentOutput) -> tuple[JudgeAgentOutput, list[str]]:
    """Sanitize JudgeAgentOutput fields and ensure educational framing."""
    all_triggered: list[str] = []

    def _clean(val: str) -> str:
        out, hits = enforce_text_guardrails(val)
        all_triggered.extend(hits)
        return out

    final_thesis = _clean(judge.final_thesis)
    if "not investment advice" not in final_thesis.lower() and "not a numerical forecast" not in final_thesis.lower():
        final_thesis = f"{final_thesis.rstrip('.')} (Educational research only — not investment advice.)"

    updated = judge.model_copy(
        update={
            "bull_case": _clean(judge.bull_case),
            "bear_case": _clean(judge.bear_case),
            "rebuttals": [_clean(r) for r in judge.rebuttals],
            "unresolved_uncertainties": [_clean(u) for u in judge.unresolved_uncertainties],
            "rejected_claims": [_clean(c) for c in judge.rejected_claims],
            "final_thesis": final_thesis,
            "rationale": _clean(judge.rationale),
        }
    )
    return updated, sorted(set(all_triggered))


def build_guardrail_metadata(strict_dataset_only: bool) -> dict[str, Any]:
    """Return structured guardrail compliance flags for API responses."""
    return {
        "educational_only": True,
        "paper_trading_only": True,
        "live_brokerage_supported": False,
        "promised_returns_prohibited": True,
        "strict_dataset_only": strict_dataset_only,
        "disclosure": EDUCATIONAL_DISCLOSURE,
    }
