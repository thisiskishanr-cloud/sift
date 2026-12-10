"""Independent Evidence Verification Engine."""

import re
import sqlite3
import uuid
from typing import Any

from app.schemas.agents import ClaimInput

STOPWORDS: set[str] = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "is", "was", "are", "were", "be", "been", "has", "have",
    "had", "that", "this", "it", "as", "its", "into", "over", "under", "than",
}

POSITIVE_WORDS = {"increased", "rose", "grew", "growth", "profit", "surplus", "expanded", "outperformed", "beat", "strong", "higher"}
NEGATIVE_WORDS = {"decreased", "fell", "declined", "decline", "loss", "deficit", "contracted", "underperformed", "missed", "weak", "lower"}


def _tokenize(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9.%]+", text.lower())
    return {t for t in tokens if len(t) > 2 and t not in STOPWORDS}


def _extract_numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?%?", text))


def _detect_polarity_contradiction(claim_text: str, passage_text: str) -> bool:
    c_tokens = set(re.findall(r"[a-z]+", claim_text.lower()))
    p_tokens = set(re.findall(r"[a-z]+", passage_text.lower()))
    c_pos = bool(c_tokens & POSITIVE_WORDS)
    c_neg = bool(c_tokens & NEGATIVE_WORDS)
    p_pos = bool(p_tokens & POSITIVE_WORDS)
    p_neg = bool(p_tokens & NEGATIVE_WORDS)
    return (c_pos and not c_neg and p_neg and not p_pos) or (c_neg and not c_pos and p_pos and not p_neg)


def _evaluate_alignment(claim_text: str, passage_text: str) -> tuple[str, str]:
    c_tokens = _tokenize(claim_text)
    p_tokens = _tokenize(passage_text)
    if not c_tokens or not p_tokens:
        return "unverified", "Insufficient lexical content to verify claim against passage."

    overlap = len(c_tokens & p_tokens) / len(c_tokens)
    c_nums = _extract_numbers(claim_text)
    p_nums = _extract_numbers(passage_text)
    num_match = bool(c_nums and (c_nums & p_nums))
    num_conflict = bool(c_nums and p_nums and not (c_nums & p_nums))

    if _detect_polarity_contradiction(claim_text, passage_text) and overlap >= 0.20:
        return "contradicted", f"Passage polarity contradicts claim (overlap={overlap:.2f})."

    if num_conflict and overlap >= 0.30 and len(c_nums) == 1 and len(p_nums) == 1:
        return "contradicted", f"Numeric figure in claim ({next(iter(c_nums))}) conflicts with passage ({next(iter(p_nums))})."

    if overlap >= 0.35 or (overlap >= 0.22 and num_match):
        return "verified", f"Claim supported by resolved source passage (lexical overlap={overlap:.2f})."

    if overlap >= 0.15:
        return "partially_supported", f"Partial lexical alignment with source passage (overlap={overlap:.2f})."

    return "unverified", f"Resolved passage does not sufficiently support claim (overlap={overlap:.2f})."


def verify_and_store_claims(
    conn: sqlite3.Connection,
    research_id: str,
    company_id: str,
    agent_name: str,
    claims: list[ClaimInput],
) -> list[dict[str, Any]]:
    """Resolve citations against indexed dataset passages and persist verification results."""
    results: list[dict[str, Any]] = []

    for c in claims:
        claim_id = f"clm_{uuid.uuid4().hex[:12]}"
        citation_id = f"cit_{uuid.uuid4().hex[:12]}"

        doc_row = None
        passage_row = None

        if c.passage_id:
            passage_row = conn.execute(
                """
                SELECT p.*, d.title AS doc_title, d.source_name
                FROM document_passages p
                JOIN source_documents d ON d.document_id = p.document_id
                WHERE p.passage_id = ? AND (p.company_id = ? OR p.company_id IS NULL)
                """,
                (c.passage_id, company_id),
            ).fetchone()

        if not passage_row and c.document_id:
            doc_row = conn.execute(
                """
                SELECT * FROM source_documents
                WHERE document_id = ? AND (company_id = ? OR company_id IS NULL)
                """,
                (c.document_id, company_id),
            ).fetchone()
            if doc_row:
                # Try matching quote_hint or highest token overlap passage in this document
                candidates = conn.execute(
                    "SELECT * FROM document_passages WHERE document_id = ? ORDER BY passage_index ASC",
                    (c.document_id,),
                ).fetchall()
                c_tokens = _tokenize(c.claim_text)
                best_score = -1.0
                for cand in candidates:
                    if c.quote_hint and c.quote_hint.lower() in cand["content"].lower():
                        passage_row = cand
                        break
                    p_tokens = _tokenize(cand["content"])
                    score = len(c_tokens & p_tokens) / max(1, len(c_tokens))
                    if score > best_score:
                        best_score = score
                        passage_row = cand

        if passage_row:
            doc_id = passage_row["document_id"]
            if not doc_row:
                doc_row = conn.execute(
                    "SELECT * FROM source_documents WHERE document_id = ?", (doc_id,)
                ).fetchone()
            doc_name = doc_row["title"] if doc_row else "Indexed Document"
            exact_passage = passage_row["content"]
            page_num = passage_row["page_number"]
            resolved = 1
            status, explanation = _evaluate_alignment(c.claim_text, exact_passage)
            pid = passage_row["passage_id"]
        else:
            doc_id = None
            pid = None
            doc_name = "UNAVAILABLE"
            exact_passage = ""
            page_num = None
            resolved = 0
            status = "unverified"
            explanation = "Citation could not be resolved to an indexed document passage for this company."

        conn.execute(
            """
            INSERT INTO claims (claim_id, research_id, company_id, agent_name, claim_text, verification_status, verification_explanation, confidence)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (claim_id, research_id, company_id, agent_name, c.claim_text, status, explanation, c.confidence),
        )

        conn.execute(
            """
            INSERT INTO citations (citation_id, claim_id, document_id, passage_id, document_name, exact_passage, page_number, resolved)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (citation_id, claim_id, doc_id, pid, doc_name, exact_passage, page_num, resolved),
        )

        results.append(
            {
                "claim_id": claim_id,
                "agent_name": agent_name,
                "claim_text": c.claim_text,
                "verification_status": status,
                "verification_explanation": explanation,
                "confidence": c.confidence,
                "citation": {
                    "citation_id": citation_id,
                    "document_id": doc_id,
                    "passage_id": pid,
                    "document_name": doc_name,
                    "exact_passage": exact_passage,
                    "page_number": page_num,
                    "resolved": bool(resolved),
                },
            }
        )

    return results
