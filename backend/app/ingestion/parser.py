"""Format-agnostic parsing for CSV, JSON, TXT/MD, and PDF market & filing documents."""

import csv
import hashlib
import io
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pypdf import PdfReader


@dataclass
class ParsedPassage:
    passage_index: int
    page_number: int | None
    section_label: str
    content: str
    content_hash: str


@dataclass
class ParsedMarketRow:
    company_code: str
    trade_date: str
    close_price: float
    open_price: float | None = None
    high_price: float | None = None
    low_price: float | None = None
    volume: float | None = None
    benchmark_close: float | None = None
    sector: str | None = None


@dataclass
class ParsedFeedRow:
    company_code: str | None
    headline: str
    content: str
    source_identifier: str
    timestamp: str
    category: str = "market_news"


@dataclass
class ParsedDatasetBundle:
    companies: dict[str, dict[str, str]] = field(default_factory=dict)
    market_rows: list[ParsedMarketRow] = field(default_factory=list)
    feed_rows: list[ParsedFeedRow] = field(default_factory=list)
    documents: list[dict[str, Any]] = field(default_factory=list)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_text_into_passages(text: str, page_number: int | None = None, max_chars: int = 900) -> list[ParsedPassage]:
    """Split document text into clean, deterministic passages for citation resolution."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    passages: list[ParsedPassage] = []
    idx = 0
    for para in paragraphs:
        if len(para) <= max_chars:
            passages.append(
                ParsedPassage(
                    passage_index=idx,
                    page_number=page_number,
                    section_label=f"Page {page_number}" if page_number else f"Section {idx + 1}",
                    content=para,
                    content_hash=sha256_text(para),
                )
            )
            idx += 1
        else:
            sentences = re.split(r"(?<=[.!?])\s+", para)
            buf = ""
            for sent in sentences:
                if len(buf) + len(sent) + 1 > max_chars and buf:
                    passages.append(
                        ParsedPassage(
                            passage_index=idx,
                            page_number=page_number,
                            section_label=f"Page {page_number}" if page_number else f"Section {idx + 1}",
                            content=buf.strip(),
                            content_hash=sha256_text(buf.strip()),
                        )
                    )
                    idx += 1
                    buf = sent
                else:
                    buf = f"{buf} {sent}".strip()
            if buf:
                passages.append(
                    ParsedPassage(
                        passage_index=idx,
                        page_number=page_number,
                        section_label=f"Page {page_number}" if page_number else f"Section {idx + 1}",
                        content=buf.strip(),
                        content_hash=sha256_text(buf.strip()),
                    )
                )
                idx += 1
    return passages


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        num = float(str(val).replace(",", "").strip())
        return None if math.isnan(num) else num
    except (ValueError, TypeError):
        return None


def _pick(row: dict[str, Any], *keys: str) -> str | None:
    lower_map = {str(k).strip().lower(): v for k, v in row.items()}
    for key in keys:
        if key in lower_map and lower_map[key] not in (None, ""):
            return str(lower_map[key]).strip()
    return None


def parse_csv_bytes(raw_bytes: bytes, filename: str) -> ParsedDatasetBundle:
    """Parse CSV files containing market prices, company metadata, or feed items."""
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    bundle = ParsedDatasetBundle()

    for row in reader:
        code = _pick(row, "company_code", "company_id", "code", "ticker", "symbol", "entity_id")
        date_val = _pick(row, "trade_date", "date", "timestamp", "dt")
        close_val = _safe_float(_pick(row, "close_price", "close", "adj_close", "price"))

        if code and date_val and close_val is not None:
            sector = _pick(row, "sector", "industry") or "UNCLASSIFIED"
            bundle.companies.setdefault(
                code,
                {
                    "code": code,
                    "sector": sector,
                    "market_cap_bucket": _pick(row, "market_cap_bucket", "cap_bucket") or "UNKNOWN",
                    "description": _pick(row, "description") or f"Anonymised entity {code}",
                },
            )
            bundle.market_rows.append(
                ParsedMarketRow(
                    company_code=code,
                    trade_date=date_val[:10],
                    close_price=close_val,
                    open_price=_safe_float(_pick(row, "open_price", "open")),
                    high_price=_safe_float(_pick(row, "high_price", "high")),
                    low_price=_safe_float(_pick(row, "low_price", "low")),
                    volume=_safe_float(_pick(row, "volume", "vol")),
                    benchmark_close=_safe_float(_pick(row, "benchmark_close", "benchmark", "index_close")),
                    sector=sector,
                )
            )
            continue

        # Feed / news CSV row
        headline = _pick(row, "headline", "title", "subject")
        content = _pick(row, "content", "body", "text", "summary")
        if headline and content:
            if code:
                bundle.companies.setdefault(
                    code,
                    {"code": code, "sector": _pick(row, "sector") or "UNCLASSIFIED", "market_cap_bucket": "UNKNOWN", "description": f"Anonymised entity {code}"},
                )
            bundle.feed_rows.append(
                ParsedFeedRow(
                    company_code=code,
                    headline=headline,
                    content=content,
                    source_identifier=_pick(row, "source_identifier", "source", "publisher") or filename,
                    timestamp=date_val or "1970-01-01T00:00:00Z",
                    category=_pick(row, "category", "event_type") or "market_news",
                )
            )
            continue

        # Company directory CSV row
        if code:
            bundle.companies[code] = {
                "code": code,
                "sector": _pick(row, "sector", "industry") or "UNCLASSIFIED",
                "market_cap_bucket": _pick(row, "market_cap_bucket", "cap_bucket") or "UNKNOWN",
                "description": _pick(row, "description", "profile") or f"Anonymised entity {code}",
            }

    return bundle


def _append_json_market_row(bundle: ParsedDatasetBundle, mr: dict[str, Any]) -> bool:
    code = mr.get("company_code") or mr.get("code") or mr.get("company_id") or mr.get("symbol")
    close_val = _safe_float(mr.get("close_price") if mr.get("close_price") is not None else mr.get("close"))
    trade_date = mr.get("trade_date") or mr.get("date")
    if not (code and trade_date and close_val is not None):
        return False
    sector = mr.get("sector") or mr.get("industry") or "UNCLASSIFIED"
    bundle.companies.setdefault(
        code,
        {
            "code": code,
            "sector": sector,
            "market_cap_bucket": mr.get("market_cap_bucket", "UNKNOWN"),
            "description": mr.get("description", f"Anonymised entity {code}"),
        },
    )
    bundle.market_rows.append(
        ParsedMarketRow(
            company_code=code,
            trade_date=str(trade_date)[:10],
            close_price=close_val,
            open_price=_safe_float(mr.get("open_price") if mr.get("open_price") is not None else mr.get("open")),
            high_price=_safe_float(mr.get("high_price") if mr.get("high_price") is not None else mr.get("high")),
            low_price=_safe_float(mr.get("low_price") if mr.get("low_price") is not None else mr.get("low")),
            volume=_safe_float(mr.get("volume")),
            benchmark_close=_safe_float(
                mr.get("benchmark_close") if mr.get("benchmark_close") is not None else mr.get("benchmark")
            ),
            sector=sector,
        )
    )
    return True


def _append_json_feed(
    bundle: ParsedDatasetBundle,
    fi: dict[str, Any],
    filename: str,
    default_category: str = "market_news",
) -> bool:
    headline = fi.get("headline") or fi.get("title") or fi.get("subject")
    content = fi.get("content") or fi.get("body") or fi.get("text") or fi.get("summary")
    if not (headline and content):
        return False
    bundle.feed_rows.append(
        ParsedFeedRow(
            company_code=fi.get("company_code") or fi.get("company_id") or fi.get("code"),
            headline=str(headline),
            content=str(content),
            source_identifier=str(fi.get("source_identifier") or fi.get("source") or filename),
            timestamp=str(fi.get("timestamp") or fi.get("published_at") or fi.get("date") or "1970-01-01T00:00:00Z"),
            category=str(fi.get("category") or fi.get("event_type") or default_category),
        )
    )
    return True


def _append_json_document(
    bundle: ParsedDatasetBundle,
    doc: dict[str, Any],
    filename: str,
    default_doc_type: str = "filing",
) -> bool:
    text = doc.get("content") or doc.get("text") or doc.get("transcript") or ""
    if not text:
        return False
    bundle.documents.append(
        {
            "company_code": doc.get("company_code") or doc.get("company_id") or doc.get("code"),
            "title": doc.get("title", filename),
            "doc_type": doc.get("doc_type", default_doc_type),
            "source_name": doc.get("source_name", filename),
            "published_at": doc.get("published_at") or doc.get("date"),
            "passages": chunk_text_into_passages(str(text)),
        }
    )
    return True


def parse_json_bytes(raw_bytes: bytes, filename: str) -> ParsedDatasetBundle:
    """Parse JSON objects or arrays containing companies, market records, filings, or feed items."""
    payload = json.loads(raw_bytes.decode("utf-8"))
    bundle = ParsedDatasetBundle()

    if isinstance(payload, dict):
        for comp in payload.get("companies", []):
            code = comp.get("code") or comp.get("company_code") or comp.get("company_id")
            if code:
                bundle.companies[code] = {
                    "code": code,
                    "sector": comp.get("sector", "UNCLASSIFIED"),
                    "market_cap_bucket": comp.get("market_cap_bucket", "UNKNOWN"),
                    "description": comp.get("description", f"Anonymised entity {code}"),
                }

        for key in ("market_records", "prices", "market_data"):
            for mr in payload.get(key, []):
                if isinstance(mr, dict):
                    _append_json_market_row(bundle, mr)

        for key, default_cat in (
            ("feed_items", "market_news"),
            ("news", "market_news"),
            ("posts", "market_news"),
            ("social_feed", "market_news"),
            ("macro_events", "macro_rate"),
        ):
            for fi in payload.get(key, []):
                if isinstance(fi, dict):
                    _append_json_feed(bundle, fi, filename, default_category=default_cat)

        for key, default_dtype in (
            ("documents", "filing"),
            ("filings", "filing"),
            ("transcripts", "earnings_call"),
            ("earnings_calls", "earnings_call"),
            ("reports", "filing"),
        ):
            for doc in payload.get(key, []):
                if isinstance(doc, dict):
                    _append_json_document(bundle, doc, filename, default_doc_type=default_dtype)
    elif isinstance(payload, list):
        for item in payload:
            if not isinstance(item, dict):
                continue
            if _append_json_market_row(bundle, item):
                continue
            if _append_json_feed(bundle, item, filename):
                continue
            _append_json_document(bundle, item, filename)
    return bundle


def parse_text_bytes(raw_bytes: bytes, filename: str, company_code: str | None = None) -> ParsedDatasetBundle:
    """Parse TXT or Markdown filing documents."""
    text = raw_bytes.decode("utf-8", errors="replace")
    bundle = ParsedDatasetBundle()
    inferred_code = company_code
    if not inferred_code:
        m = re.search(r"(?:COMPANY|ENTITY|CODE)\s*[:\-]\s*([A-Z0-9_\-]+)", text[:500])
        if m:
            inferred_code = m.group(1)
    bundle.documents.append(
        {
            "company_code": inferred_code,
            "title": Path(filename).stem.replace("_", " ").title(),
            "doc_type": "filing",
            "source_name": filename,
            "published_at": None,
            "passages": chunk_text_into_passages(text),
        }
    )
    return bundle


def parse_pdf_bytes(raw_bytes: bytes, filename: str, company_code: str | None = None) -> ParsedDatasetBundle:
    """Parse PDF filings page-by-page, preserving page numbers for citations."""
    reader = PdfReader(io.BytesIO(raw_bytes))
    all_passages: list[ParsedPassage] = []
    idx_offset = 0
    inferred_code = company_code

    for page_num, page in enumerate(reader.pages, start=1):
        page_text = (page.extract_text() or "").strip()
        if not page_text:
            continue
        if not inferred_code and page_num == 1:
            m = re.search(r"(?:COMPANY|ENTITY|CODE)\s*[:\-]\s*([A-Z0-9_\-]+)", page_text[:500])
            if m:
                inferred_code = m.group(1)
        page_passages = chunk_text_into_passages(page_text, page_number=page_num)
        for p in page_passages:
            p.passage_index = idx_offset
            idx_offset += 1
            all_passages.append(p)

    bundle = ParsedDatasetBundle()
    bundle.documents.append(
        {
            "company_code": inferred_code,
            "title": Path(filename).stem.replace("_", " ").title(),
            "doc_type": "pdf_filing",
            "source_name": filename,
            "published_at": None,
            "passages": all_passages,
        }
    )
    return bundle


def parse_file_bytes(
    raw_bytes: bytes,
    filename: str,
    company_code: str | None = None,
) -> ParsedDatasetBundle:
    """Dispatch file parsing based on extension."""
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        return parse_csv_bytes(raw_bytes, filename)
    if ext == ".json":
        return parse_json_bytes(raw_bytes, filename)
    if ext in (".txt", ".md"):
        return parse_text_bytes(raw_bytes, filename, company_code=company_code)
    if ext == ".pdf":
        return parse_pdf_bytes(raw_bytes, filename, company_code=company_code)
    raise ValueError(f"Unsupported file format: {ext}")
