"""Agent 2 — Fundamental Agent: analyses indexed company filings and links claims to passages."""

import re
import sqlite3

from app.agents.llm_client import LLMClient
from app.agents.prompts import FUNDAMENTAL_SYSTEM_PROMPT
from app.schemas.agents import ClaimInput, FundamentalAgentOutput
from app.security.sanitizer import wrap_untrusted_content

POS_FUND_WORDS = ("revenue growth", "margin expansion", "ebitda", "net profit", "cash flow", "debt reduction", "order book", "beat")
NEG_FUND_WORDS = ("margin compression", "net loss", "debt increase", "impairment", "litigation", "decline", "headwind", "default")


def _deterministic_fundamental_output(passages: list[sqlite3.Row]) -> FundamentalAgentOutput:
    if not passages:
        return FundamentalAgentOutput(
            stance="neutral",
            summary="No financial filings or indexed passages are available for this company.",
            strengths=[],
            weaknesses=[],
            earnings_highlights=[],
            risks=["Missing fundamental filing documents in dataset."],
            claims=[],
            confidence=0.2,
        )

    strengths: list[str] = []
    weaknesses: list[str] = []
    claims: list[ClaimInput] = []

    for p in passages[:12]:
        text = p["content"]
        low = text.lower()
        first_sent = re.split(r"(?<=[.!?])\s+", text.strip())[0][:280]
        pos_hit = any(w in low for w in POS_FUND_WORDS)
        neg_hit = any(w in low for w in NEG_FUND_WORDS)

        if pos_hit:
            strengths.append(first_sent)
            claims.append(
                ClaimInput(
                    claim_text=first_sent,
                    document_id=p["document_id"],
                    passage_id=p["passage_id"],
                    quote_hint=first_sent[:120],
                    confidence=0.72,
                )
            )
        if neg_hit:
            weaknesses.append(first_sent)
            claims.append(
                ClaimInput(
                    claim_text=first_sent,
                    document_id=p["document_id"],
                    passage_id=p["passage_id"],
                    quote_hint=first_sent[:120],
                    confidence=0.72,
                )
            )
        if not pos_hit and not neg_hit and len(claims) < 2:
            claims.append(
                ClaimInput(
                    claim_text=first_sent,
                    document_id=p["document_id"],
                    passage_id=p["passage_id"],
                    quote_hint=first_sent[:120],
                    confidence=0.6,
                )
            )

    if len(strengths) > len(weaknesses):
        stance = "bullish"
    elif len(weaknesses) > len(strengths):
        stance = "bearish"
    else:
        stance = "neutral"

    return FundamentalAgentOutput(
        stance=stance,
        summary=f"Extracted {len(strengths)} positive and {len(weaknesses)} risk/weakness indicators from {len(passages)} indexed filing passages.",
        strengths=strengths[:5],
        weaknesses=weaknesses[:5],
        earnings_highlights=strengths[:3],
        risks=weaknesses[:4] or ["No explicit financial distress indicators found in available filings."],
        claims=claims[:6],
        confidence=round(min(0.82, 0.35 + 0.05 * min(len(passages), 8)), 3),
    )


async def run_fundamental_agent(
    conn: sqlite3.Connection,
    company_id: str,
    llm_client: LLMClient,
) -> tuple[FundamentalAgentOutput, bool, str | None]:
    """Execute Fundamental Agent on indexed passages for company_id."""
    passages = conn.execute(
        """
        SELECT p.passage_id, p.document_id, p.page_number, p.content, d.title
        FROM document_passages p
        JOIN source_documents d ON d.document_id = p.document_id
        WHERE p.company_id = ?
        ORDER BY d.created_at DESC, p.passage_index ASC
        LIMIT 15
        """,
        (company_id,),
    ).fetchall()

    det_out = _deterministic_fundamental_output(passages)
    if not llm_client.is_configured or not passages:
        return det_out, False, None

    blocks = []
    for p in passages:
        blocks.append(
            f"document_id={p['document_id']} | passage_id={p['passage_id']} | title={p['title']} | page={p['page_number']}\n"
            + wrap_untrusted_content(p["passage_id"], p["content"])
        )

    user_prompt = (
        f"Company Code: {company_id}\n"
        "For each claim in 'claims', copy exact document_id and passage_id values verbatim from the header line of the passage.\n"
        "Indexed Filing Passages:\n\n" + "\n\n".join(blocks)
    )
    llm_out, res = await llm_client.generate_structured(
        FUNDAMENTAL_SYSTEM_PROMPT,
        user_prompt,
        FundamentalAgentOutput,
        purpose="fundamental",
        complex_task=False,
    )
    if llm_out is not None:
        return llm_out, True, None
    return det_out, False, res.error
