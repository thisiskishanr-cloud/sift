"""Tests for dataset parsing, invalid dataset handling, and company filtering."""

from app.core.config import get_settings
from app.ingestion.parser import parse_csv_bytes, parse_json_bytes, parse_text_bytes


def test_parse_csv_market_records():
    csv_data = (
        b"company_code,trade_date,close_price,volume,benchmark_close,sector\n"
        b"ENT_01,2026-01-01,150.5,10000,22000,TECH\n"
        b"ENT_01,2026-01-02,155.0,12000,22100,TECH\n"
    )
    bundle = parse_csv_bytes(csv_data, "prices.csv")
    assert "ENT_01" in bundle.companies
    assert len(bundle.market_rows) == 2
    assert bundle.market_rows[1].close_price == 155.0


def test_parse_json_documents_and_feeds():
    json_data = b"""{
      "documents": [{"company_code": "ENT_02", "title": "Filing", "content": "Revenue rose 12%."}],
      "feed_items": [{"company_code": "ENT_02", "headline": "News", "content": "Positive update.", "source_identifier": "wire", "timestamp": "2026-01-02T10:00:00Z"}]
    }"""
    bundle = parse_json_bytes(json_data, "data.json")
    assert len(bundle.documents) == 1
    assert len(bundle.documents[0]["passages"]) == 1
    assert len(bundle.feed_rows) == 1


def test_parse_text_infers_company_code():
    txt_data = b"COMPANY: ENT_99\n\nOperating profit increased by 9% in Q2."
    bundle = parse_text_bytes(txt_data, "filing.txt")
    assert bundle.documents[0]["company_code"] == "ENT_99"


def test_invalid_upload_rejected_by_api(client):
    resp = client.post(
        "/api/dataset/upload",
        files={"file": ("malware.exe", b"binary", "application/octet-stream")},
    )
    assert resp.status_code == 400
    assert "Unsupported file extension" in resp.json()["detail"]


def test_upload_size_limit_is_checked_before_full_body_read(client, monkeypatch):
    monkeypatch.setenv("SIFT_MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()

    resp = client.post(
        "/api/dataset/upload",
        files={"file": ("large.csv", b"x" * (1024 * 1024 + 1), "text/csv")},
    )

    assert resp.status_code == 413
    assert "maximum allowed size of 1 MB" in resp.json()["detail"]


def test_company_search_filtering(client):
    res = client.post("/api/dataset/load-fixtures")
    assert res.status_code == 200
    alpha = client.get("/api/companies", params={"search": "ALPHA"}).json()["companies"]
    assert len(alpha) == 1
    assert alpha[0]["code"] == "COMP_ALPHA"


def test_parse_json_promptwaves_synonym_keys():
    json_data = b"""{
      "prices": [{"company_code": "A17", "date": "2025-02-01", "close": 210.5, "sector": "PHARMA"}],
      "transcripts": [{"company_code": "A17", "title": "Q4 Call", "transcript": "Management expects steady R&D spend."}],
      "macro_events": [{"title": "RBI Policy Hold", "summary": "Repo rate unchanged at 6.5%.", "source": "rbi_wire", "date": "2025-02-02"}],
      "social_feed": [{"company_code": "A17", "title": "Social buzz", "body": "Retail chatter surges.", "source": "forum"}]
    }"""
    bundle = parse_json_bytes(json_data, "bundle.json")
    assert "A17" in bundle.companies
    assert len(bundle.market_rows) == 1
    assert len(bundle.documents) == 1
    assert bundle.documents[0]["doc_type"] == "earnings_call"
    assert len(bundle.feed_rows) == 2
    assert {r.category for r in bundle.feed_rows} == {"market_news", "macro_rate"}
