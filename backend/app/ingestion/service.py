"""Database persistence for ingested datasets and clearly labelled synthetic fixtures."""

import hashlib
import json
import sqlite3
import uuid
from pathlib import Path

from app.ingestion.parser import ParsedDatasetBundle, parse_file_bytes
from app.security.audit import record_audit_event
from app.security.sanitizer import inspect_and_sanitize_text


def ingest_bundle(
    conn: sqlite3.Connection,
    bundle: ParsedDatasetBundle,
    is_fixture: bool = False,
    data_source: str = "upload",
) -> dict[str, int]:
    """Persist a parsed dataset bundle into SQLite inside a transaction."""
    counts = {"companies": 0, "market_records": 0, "documents": 0, "passages": 0, "feed_items": 0, "threats": 0}
    fixture_flag = 1 if is_fixture else 0

    def ensure_company(code: str, sector: str = "UNCLASSIFIED", bucket: str = "UNKNOWN", desc: str = "") -> str:
        row = conn.execute("SELECT company_id FROM companies WHERE code = ?", (code,)).fetchone()
        if row:
            return row["company_id"]
        cid = code
        conn.execute(
            """
            INSERT INTO companies (company_id, code, sector, market_cap_bucket, description, data_source, is_fixture)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (cid, code, sector, bucket, desc or f"Anonymised entity {code}", data_source, fixture_flag),
        )
        counts["companies"] += 1
        return cid

    for code, meta in bundle.companies.items():
        ensure_company(
            code,
            sector=meta.get("sector", "UNCLASSIFIED"),
            bucket=meta.get("market_cap_bucket", "UNKNOWN"),
            desc=meta.get("description", ""),
        )

    for mr in bundle.market_rows:
        cid = ensure_company(mr.company_code, sector=mr.sector or "UNCLASSIFIED")
        conn.execute(
            """
            INSERT OR REPLACE INTO market_records
            (company_id, trade_date, open_price, high_price, low_price, close_price, volume, benchmark_close, is_fixture)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cid,
                mr.trade_date,
                mr.open_price,
                mr.high_price,
                mr.low_price,
                mr.close_price,
                mr.volume,
                mr.benchmark_close,
                fixture_flag,
            ),
        )
        counts["market_records"] += 1

    for doc in bundle.documents:
        cid = ensure_company(doc["company_code"]) if doc.get("company_code") else None
        raw_joined = "\n".join(p.content for p in doc["passages"])
        doc_hash = hashlib.sha256(raw_joined.encode("utf-8")).hexdigest()
        doc_id = f"doc_{doc_hash[:12]}"

        existing = conn.execute("SELECT document_id FROM source_documents WHERE document_id = ?", (doc_id,)).fetchone()
        if not existing:
            conn.execute(
                """
                INSERT INTO source_documents
                (document_id, company_id, title, doc_type, source_name, published_at, file_hash, is_fixture, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    cid,
                    doc["title"],
                    doc["doc_type"],
                    doc["source_name"],
                    doc.get("published_at"),
                    doc_hash,
                    fixture_flag,
                    json.dumps({"data_source": data_source}),
                ),
            )
            counts["documents"] += 1

            for p in doc["passages"]:
                pid = f"{doc_id}::p{p.passage_index}"
                san = inspect_and_sanitize_text(p.content)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO document_passages
                    (passage_id, document_id, company_id, page_number, section_label, passage_index, content, content_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        doc_id,
                        cid,
                        p.page_number,
                        p.section_label,
                        p.passage_index,
                        p.content,
                        p.content_hash,
                    ),
                )
                counts["passages"] += 1
                if san.is_suspicious:
                    conn.execute(
                        """
                        INSERT INTO threat_alerts
                        (threat_id, company_id, document_id, threat_type, severity, title, explanation, raw_excerpt, isolated)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
                        """,
                        (
                            f"thr_{uuid.uuid4().hex[:10]}",
                            cid,
                            doc_id,
                            "prompt_injection",
                            san.severity,
                            f"Suspicious instruction detected in {doc['title']}",
                            f"Matched security rules: {', '.join(san.matched_rules)}",
                            p.content[:400],
                        ),
                    )
                    counts["threats"] += 1

    for fi in bundle.feed_rows:
        cid = ensure_company(fi.company_code) if fi.company_code else None
        san = inspect_and_sanitize_text(f"{fi.headline}\n{fi.content}")
        feed_id = f"feed_{hashlib.sha256((fi.headline + fi.timestamp).encode('utf-8')).hexdigest()[:12]}"
        conn.execute(
            """
            INSERT OR IGNORE INTO feed_items
            (feed_id, company_id, headline, content, source_identifier, timestamp, category, trust_status, is_fixture, injection_detected, sanitized_content)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                feed_id,
                cid,
                fi.headline,
                fi.content,
                fi.source_identifier,
                fi.timestamp,
                fi.category,
                "flagged" if san.is_suspicious else "unverified",
                fixture_flag,
                1 if san.is_suspicious else 0,
                san.sanitized_text,
            ),
        )
        counts["feed_items"] += 1
        if san.is_suspicious:
            conn.execute(
                """
                INSERT INTO threat_alerts
                (threat_id, company_id, feed_id, threat_type, severity, title, explanation, raw_excerpt, isolated)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    f"thr_{uuid.uuid4().hex[:10]}",
                    cid,
                    feed_id,
                    "prompt_injection",
                    san.severity,
                    f"Prompt injection isolated in feed: {fi.headline[:80]}",
                    f"Matched security rules: {', '.join(san.matched_rules)}",
                    fi.content[:400],
                ),
            )
            counts["threats"] += 1

    record_audit_event(
        conn,
        event_type="dataset_ingested",
        resource_type="dataset",
        details={"data_source": data_source, "is_fixture": is_fixture, "counts": counts},
    )
    return counts


def ingest_file(
    conn: sqlite3.Connection,
    raw_bytes: bytes,
    filename: str,
    company_code: str | None = None,
    is_fixture: bool = False,
    data_source: str = "upload",
) -> dict[str, int]:
    """Parse and persist a single uploaded or fixture file."""
    bundle = parse_file_bytes(raw_bytes, filename, company_code=company_code)
    return ingest_bundle(conn, bundle, is_fixture=is_fixture, data_source=data_source)


def load_fixture_directory(conn: sqlite3.Connection, fixtures_dir: Path) -> dict[str, int]:
    """Load clearly labelled synthetic test fixtures from data/fixtures/."""
    totals = {"companies": 0, "market_records": 0, "documents": 0, "passages": 0, "feed_items": 0, "threats": 0}
    if not fixtures_dir.exists():
        return totals
    for path in sorted(fixtures_dir.iterdir()):
        if path.is_file() and path.suffix.lower() in {".csv", ".json", ".txt", ".md", ".pdf"}:
            res = ingest_file(
                conn,
                path.read_bytes(),
                path.name,
                is_fixture=True,
                data_source="synthetic_fixture",
            )
            for k, v in res.items():
                totals[k] += v
    return totals
