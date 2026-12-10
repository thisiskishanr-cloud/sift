"""Structured Pydantic models for the five independent SIFT research agents."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class ClaimInput(BaseModel):
    """A factual claim emitted by an agent with a required source reference."""

    claim_text: str = Field(..., min_length=5, max_length=1000)
    document_id: str | None = Field(default=None)
    passage_id: str | None = Field(default=None)
    quote_hint: str | None = Field(default=None, max_length=400)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class QuantAgentOutput(BaseModel):
    """Structured output from Agent 1 — Quant Agent."""

    agent_name: Literal["quant"] = "quant"
    stance: Literal["bullish", "bearish", "neutral"]
    summary: str
    trend_signals: list[str] = Field(default_factory=list)
    anomalies_detected: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    risks: list[str] = Field(default_factory=list)
    claims: list[ClaimInput] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)


class FundamentalAgentOutput(BaseModel):
    """Structured output from Agent 2 — Fundamental Agent."""

    agent_name: Literal["fundamental"] = "fundamental"
    stance: Literal["bullish", "bearish", "neutral"]
    summary: str
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    earnings_highlights: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    claims: list[ClaimInput] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)


class SentimentAgentOutput(BaseModel):
    """Structured output from Agent 3 — Sentiment Agent."""

    agent_name: Literal["sentiment"] = "sentiment"
    stance: Literal["bullish", "bearish", "neutral"]
    summary: str
    positive_drivers: list[str] = Field(default_factory=list)
    negative_drivers: list[str] = Field(default_factory=list)
    contradictory_reports: list[str] = Field(default_factory=list)
    coordinated_narratives: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    claims: list[ClaimInput] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)


class ThreatFinding(BaseModel):
    """A threat or manipulation signal identified by the Integrity Agent."""

    threat_type: Literal[
        "prompt_injection",
        "unverified_rumour",
        "coordinated_manipulation",
        "contradictory_report",
        "suspicious_instruction",
    ]
    severity: Literal["low", "medium", "high", "critical"]
    title: str
    explanation: str
    source_ref: str | None = None


class IntegrityAgentOutput(BaseModel):
    """Structured output from Agent 4 — Integrity Agent."""

    agent_name: Literal["integrity"] = "integrity"
    stance: Literal["cautious", "alert", "clear"] = "cautious"
    summary: str
    threats: list[ThreatFinding] = Field(default_factory=list)
    credibility_notes: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    claims: list[ClaimInput] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)


class JudgeAgentOutput(BaseModel):
    """Qualitative synthesis from Agent 5; numerical forecasts use validated market models."""

    agent_name: Literal["judge"] = "judge"
    final_stance: Literal["outperform", "neutral", "underperform"]
    bull_case: str
    bear_case: str
    rebuttals: list[str] = Field(default_factory=list)
    unresolved_uncertainties: list[str] = Field(default_factory=list)
    rejected_claims: list[str] = Field(default_factory=list)
    final_thesis: str
    rationale: str
