"""Agent 3 — Sentiment Agent: analyses market feed items, sentiment polarity, and narrative coordination."""

import sqlite3
from collections import Counter

from app.agents.llm_client import LLMClient
from app.agents.prompts import SENTIMENT_SYSTEM_PROMPT
from app.schemas.agents import SentimentAgentOutput
from app.security.sanitizer import wrap_untrusted_content

POS_SENT = {"upgrade", "outperform", "surge", "rally", "expansion", "strong", "positive", "beat", "approval", "growth"}
NEG_SENT = {"downgrade", "fraud", "probe", "penalty", "hike", "slump", "weak", "negative", "miss", "investigation", "default"}


def _deterministic_sentiment_output(feeds: list[sqlite3.Row]) -> SentimentAgentOutput:
    if not feeds:
        return SentimentAgentOutput(
            stance="neutral",
            summary="No news or feed items available for this company.",
            positive_drivers=[],
            negative_drivers=[],
            contradictory_reports=[],
            coordinated_narratives=[],
            risks=["No external feed coverage in dataset."],
            claims=[],
            confidence=0.25,
        )

    pos_drivers: list[str] = []
    neg_drivers: list[str] = []
    headline_counts = Counter(f["headline"].strip().lower() for f in feeds)
    coordinated = [f"Repeated headline detected ({cnt}x): {hl}" for hl, cnt in headline_counts.items() if cnt > 1]

    for f in feeds:
        if f["injection_detected"]:
            continue
        text = f"{f['headline']} {f['content']}".lower()
        p_hits = sum(1 for w in POS_SENT if w in text)
        n_hits = sum(1 for w in NEG_SENT if w in text)
        if p_hits > n_hits:
            pos_drivers.append(f"[{f['source_identifier']}] {f['headline']}")
        elif n_hits > p_hits:
            neg_drivers.append(f"[{f['source_identifier']}] {f['headline']}")

    contradictions: list[str] = []
    if pos_drivers and neg_drivers:
        contradictions.append(
            f"Conflicting sentiment detected: {len(pos_drivers)} positive vs {len(neg_drivers)} negative feed items."
        )

    if len(pos_drivers) > len(neg_drivers):
        stance = "bullish"
    elif len(neg_drivers) > len(pos_drivers):
        stance = "bearish"
    else:
        stance = "neutral"

    return SentimentAgentOutput(
        stance=stance,
        summary=f"Analysed {len(feeds)} feed items: {len(pos_drivers)} positive, {len(neg_drivers)} negative.",
        positive_drivers=pos_drivers[:5],
        negative_drivers=neg_drivers[:5],
        contradictory_reports=contradictions,
        coordinated_narratives=coordinated,
        risks=contradictions + coordinated or ["Sentiment signals remain unverified without primary filings."],
        claims=[],
        confidence=round(min(0.75, 0.30 + 0.05 * min(len(feeds), 8)), 3),
    )


async def run_sentiment_agent(
    conn: sqlite3.Connection,
    company_id: str,
    llm_client: LLMClient,
) -> tuple[SentimentAgentOutput, bool, str | None]:
    """Execute Sentiment Agent on company and macro feed items."""
    feeds = conn.execute(
        """
        SELECT feed_id, headline, content, sanitized_content, source_identifier, timestamp, category, trust_status, injection_detected
        FROM feed_items
        WHERE (company_id = ? OR company_id IS NULL)
          AND NOT EXISTS (
              SELECT 1 FROM news_articles n
              WHERE n.canonical_url = feed_items.document_reference
                AND (
                    n.is_stale = 1 OR n.relevance_score < 2.0
                    OR n.article_type IN ('opinion', 'commentary')
                )
          )
        ORDER BY timestamp DESC
        LIMIT 20
        """,
        (company_id,),
    ).fetchall()

    det_out = _deterministic_sentiment_output(feeds)
    if not llm_client.is_configured or not feeds:
        return det_out, False, None

    blocks = []
    for f in feeds:
        safe_body = f["sanitized_content"] or f["content"]
        blocks.append(
            f"feed_id={f['feed_id']} | source={f['source_identifier']} | trust={f['trust_status']} | time={f['timestamp']}\n"
            + wrap_untrusted_content(f["feed_id"], f"{f['headline']}\n{safe_body}")
        )

    user_prompt = f"Company Code: {company_id}\nMarket Feed Items:\n\n" + "\n\n".join(blocks)
    llm_out, res = await llm_client.generate_structured(
        SENTIMENT_SYSTEM_PROMPT,
        user_prompt,
        SentimentAgentOutput,
        purpose="sentiment",
    )
    if llm_out is not None:
        return llm_out, True, None
    return det_out, False, res.error
