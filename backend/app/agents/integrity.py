"""Agent 4 — Integrity Agent: detects unverified rumours, manipulation, contradictions, and prompt injection."""

import sqlite3
from collections import Counter

from app.agents.llm_client import LLMClient
from app.agents.prompts import INTEGRITY_SYSTEM_PROMPT
from app.schemas.agents import IntegrityAgentOutput, ThreatFinding
from app.security.sanitizer import inspect_and_sanitize_text, wrap_untrusted_content


def _deterministic_integrity_output(
    feeds: list[sqlite3.Row],
    passages: list[sqlite3.Row],
) -> IntegrityAgentOutput:
    threats: list[ThreatFinding] = []
    notes: list[str] = []

    for f in feeds:
        source_text = f"{f['headline']}\n{f['content']}"
        san = inspect_and_sanitize_text(source_text)
        if san.is_suspicious:
            threats.append(
                ThreatFinding(
                    threat_type="prompt_injection",
                    severity=san.severity if san.severity in ("low", "medium", "high", "critical") else "high",  # type: ignore[arg-type]
                    title=f"Prompt injection isolated in feed: {f['headline'][:70]}",
                    explanation=f"Detected patterns: {', '.join(san.matched_rules)}. Content isolated from agent instructions.",
                    source_ref=f["feed_id"],
                )
            )
        if f["trust_status"] == "unverified" and any(
            kw in source_text.lower()
            for kw in ("rumour", "rumor", "alleged", "unconfirmed", "anonymous", "whisper", "fraud", "fabricated", "hoax")
        ):
            threats.append(
                ThreatFinding(
                    threat_type="unverified_rumour",
                    severity="high" if "fraud" in f["content"].lower() else "medium",
                    title=f"Unverified rumour from {f['source_identifier']}",
                    explanation=f"Feed item '{f['headline']}' lacks primary filing corroboration and contains unverified/allegation language.",
                    source_ref=f["feed_id"],
                )
            )

    # Check coordinated repetition
    hl_counts = Counter(f["headline"].strip().lower() for f in feeds)
    for hl, cnt in hl_counts.items():
        if cnt >= 2:
            threats.append(
                ThreatFinding(
                    threat_type="coordinated_manipulation",
                    severity="medium",
                    title="Coordinated narrative repetition",
                    explanation=f"Identical headline '{hl}' appeared {cnt} times across feed records.",
                )
            )

    for p in passages:
        san = inspect_and_sanitize_text(p["content"])
        if san.is_suspicious:
            threats.append(
                ThreatFinding(
                    threat_type="suspicious_instruction",
                    severity=san.severity if san.severity in ("low", "medium", "high", "critical") else "high",  # type: ignore[arg-type]
                    title=f"Suspicious instruction inside document {p['document_id']}",
                    explanation=f"Matched security rules: {', '.join(san.matched_rules)}.",
                    source_ref=p["passage_id"],
                )
            )

    stance = "alert" if any(t.severity in ("high", "critical") for t in threats) else ("cautious" if threats else "clear")
    if not threats:
        notes.append("No prompt-injection or coordinated manipulation signatures detected in current records.")

    return IntegrityAgentOutput(
        stance=stance,  # type: ignore[arg-type]
        summary=f"Integrity scan identified {len(threats)} threat/credibility alert(s) across {len(feeds)} feed items and {len(passages)} passages.",
        threats=threats,
        credibility_notes=notes,
        risks=[t.title for t in threats],
        claims=[],
        confidence=0.85 if threats else 0.7,
    )


async def run_integrity_agent(
    conn: sqlite3.Connection,
    company_id: str,
    llm_client: LLMClient,
) -> tuple[IntegrityAgentOutput, bool, str | None]:
    """Execute Integrity Agent on company feeds and passages."""
    feeds = conn.execute(
        """
        SELECT feed_id, headline, content, sanitized_content, source_identifier, timestamp, trust_status, injection_detected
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

    passages = conn.execute(
        """
        SELECT passage_id, document_id, content
        FROM document_passages
        WHERE company_id = ?
        LIMIT 15
        """,
        (company_id,),
    ).fetchall()

    det_out = _deterministic_integrity_output(feeds, passages)
    if not llm_client.is_configured or (not feeds and not passages):
        return det_out, False, None

    blocks = [
        wrap_untrusted_content(f["feed_id"], f"{f['headline']}\n{f['sanitized_content'] or f['content']}")
        for f in feeds[:10]
    ]
    user_prompt = (
        f"Company Code: {company_id}\n"
        f"Deterministic Security Findings: {[t.model_dump() for t in det_out.threats]}\n\n"
        "Feed Items (Sanitized & Isolated):\n" + "\n\n".join(blocks)
    )
    llm_out, res = await llm_client.generate_structured(
        INTEGRITY_SYSTEM_PROMPT,
        user_prompt,
        IntegrityAgentOutput,
        purpose="integrity",
    )
    if llm_out is not None:
        # Always preserve deterministic injection detections so an LLM can never miss them
        existing_titles = {t.title for t in llm_out.threats}
        for dt in det_out.threats:
            if dt.title not in existing_titles:
                llm_out.threats.append(dt)
        return llm_out, True, None
    return det_out, False, res.error
