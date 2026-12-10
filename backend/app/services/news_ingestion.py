"""Persist and rank GDELT news metadata without copying publisher article bodies."""

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from app.database.connection import db_session
from app.providers.base import ProviderError, ProviderHealth
from app.providers.news import GDELTArticle, GDELTNewsProvider
from app.security.sanitizer import inspect_and_sanitize_text
from app.services.provider_status import record_provider_health, utc_now

NEWS_SYNC_COOLDOWN_SECONDS = 900
NEWS_STALE_AFTER = timedelta(hours=48)
MAX_AGENT_NEWS_ITEMS_PER_SYNC = 10
MIN_AGENT_NEWS_RELEVANCE = 2.0


def _parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.astimezone(UTC)


def _article_type(headline: str) -> str:
    lowered = headline.casefold()
    if re.search(r"\b(opinion|op-ed|viewpoint)\b", lowered):
        return "opinion"
    if re.search(r"\b(editorial|commentary)\b", lowered):
        return "commentary"
    return "unknown"


def _rank_article(
    article: GDELTArticle,
    company_name: str,
    aliases: list[str],
    now: datetime,
) -> tuple[float, list[str], bool]:
    title = article.headline.casefold()
    reasons = ["matched provider search query"]
    score = 1.0
    terms = [company_name, *aliases]
    if any(term.strip() and term.casefold() in title for term in terms):
        score += 3.0
        reasons.append("company name or alias appears in headline")
    if article.source_country and article.source_country.casefold() in {"india", "in"}:
        score += 1.0
        reasons.append("publisher is identified as Indian by provider")
    seen_at = _parse_utc(article.provider_seen_at)
    stale = seen_at is None or now - seen_at > NEWS_STALE_AFTER
    if seen_at is not None and now - seen_at <= timedelta(hours=24):
        score += 1.5
        reasons.append("recently observed by provider")
    if stale:
        score -= 2.0
        reasons.append("older than 48 hours or missing provider timestamp")
    article_type = _article_type(article.headline)
    if article_type in {"opinion", "commentary"}:
        score -= 3.0
        reasons.append(f"classified as {article_type} from headline")
    return score, reasons, stale


def _record_sync_status(
    company_id: str,
    status: str,
    *,
    error_type: str | None = None,
    last_success: str | None = None,
    latest_data_at: str | None = None,
) -> None:
    synced_at = utc_now()
    provider = GDELTNewsProvider()
    with db_session() as conn:
        record_provider_health(
            conn,
            ProviderHealth(
                provider_name=provider.provider_name,
                provider_kind="supplementary_news_metadata",
                status=status,
                message=(
                    "GDELT returned article metadata."
                    if status == "available"
                    else "GDELT request did not complete successfully."
                ),
                feed_type="historical" if status == "available" else "unavailable",
                latest_data_at=latest_data_at,
            ),
            latest_data_at=latest_data_at,
        )
        conn.execute(
            """
            INSERT INTO provider_sync_state(
                provider_name, resource_key, last_synced_at, last_success_at,
                latest_data_at, status, error_type
            ) VALUES ('gdelt', ?, ?, ?, ?, ?, ?)
            ON CONFLICT(provider_name, resource_key) DO UPDATE SET
                last_synced_at = excluded.last_synced_at,
                last_success_at = COALESCE(excluded.last_success_at, provider_sync_state.last_success_at),
                latest_data_at = COALESCE(excluded.latest_data_at, provider_sync_state.latest_data_at),
                status = excluded.status,
                error_type = excluded.error_type
            """,
            (company_id, synced_at, last_success, latest_data_at, status, error_type),
        )


async def sync_company_news(company_id: str, *, force: bool = False) -> dict[str, Any]:
    provider = GDELTNewsProvider()
    with db_session() as conn:
        company = conn.execute(
            """
            SELECT c.company_id, c.code, c.sector,
                   COALESCE(
                       (SELECT i.company_name FROM market_instruments i
                        WHERE i.company_id = c.company_id
                        ORDER BY i.mapping_verified DESC, i.is_primary DESC, i.exchange, i.symbol
                        LIMIT 1),
                       c.code
                   ) AS company_name
            FROM companies c WHERE c.company_id = ?
            """,
            (company_id,),
        ).fetchone()
        if company is None:
            raise ValueError("Company not found.")
        sync_state = conn.execute(
            """
            SELECT last_synced_at, status, latest_data_at
            FROM provider_sync_state WHERE provider_name = 'gdelt' AND resource_key = ?
            """,
            (company_id,),
        ).fetchone()
        aliases = [
            row["alias"]
            for row in conn.execute(
                "SELECT alias FROM company_aliases WHERE company_id = ?",
                (company_id,),
            ).fetchall()
        ]

    last_sync = _parse_utc(sync_state["last_synced_at"]) if sync_state else None
    if (
        not force
        and last_sync is not None
        and (datetime.now(UTC) - last_sync).total_seconds() < NEWS_SYNC_COOLDOWN_SECONDS
    ):
        return {
            "status": sync_state["status"],
            "provider": provider.provider_name,
            "cached": True,
            "articles_imported": 0,
            "latest_data_at": sync_state["latest_data_at"],
        }

    started = datetime.now(UTC)
    try:
        articles = await provider.search_company(company["company_name"])
    except ProviderError as error:
        status = "unavailable" if error.code in {"timeout", "network_error", "http_error"} else "degraded"
        _record_sync_status(company_id, status, error_type=error.code)
        raise

    now = datetime.now(UTC)
    retrieved_at = utc_now()
    imported = 0
    duplicates = 0
    latest_data_at: str | None = None
    agent_candidates: list[tuple[float, GDELTArticle, bool]] = []
    with db_session() as conn:
        for article in articles:
            url_hash = hashlib.sha256(article.canonical_url.encode("utf-8")).hexdigest()
            article_id = f"news_{url_hash[:24]}"
            relevance_score, reasons, stale = _rank_article(
                article,
                company["company_name"],
                aliases,
                now,
            )
            duplicate = conn.execute(
                "SELECT article_id FROM news_articles WHERE url_hash = ?",
                (url_hash,),
            ).fetchone()
            if duplicate:
                duplicates += 1
                continue
            seen_date = article.provider_seen_at[:10] if article.provider_seen_at else ""
            duplicate_title = conn.execute(
                """
                SELECT article_id FROM news_articles
                WHERE company_id = ? AND lower(trim(headline)) = lower(trim(?))
                  AND substr(COALESCE(provider_seen_at, ''), 1, 10) = ?
                ORDER BY retrieved_at DESC LIMIT 1
                """,
                (company_id, article.headline, seen_date),
            ).fetchone()
            duplicate_of = duplicate_title["article_id"] if duplicate_title else None
            article_type = _article_type(article.headline)
            metadata = {
                "date_semantics": "GDELT provider seen time, not publisher publication time",
                "source_country": article.source_country,
                "query_company_id": company_id,
                "ranking_reasons": reasons,
            }
            conn.execute(
                """
                INSERT INTO news_articles (
                    article_id, provider_name, provider_article_id, canonical_url, url_hash,
                    headline, publisher, published_at, provider_seen_at, retrieved_at,
                    company_id, sector, content_excerpt, content_extraction_permitted,
                    relevance_score, relevance_reasons_json, article_type, sentiment_label,
                    verification_state, duplicate_of, is_stale, language, is_fixture,
                    metadata_json
                ) VALUES (?, 'gdelt', ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, '', 0, ?, ?, ?, 'unknown',
                          'unverified', ?, ?, ?, 0, ?)
                """,
                (
                    article_id,
                    url_hash,
                    article.canonical_url,
                    url_hash,
                    article.headline,
                    article.publisher,
                    article.provider_seen_at,
                    retrieved_at,
                    company_id,
                    company["sector"],
                    relevance_score,
                    json.dumps(reasons),
                    article_type,
                    duplicate_of,
                    1 if stale else 0,
                    article.language,
                    json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                ),
            )
            imported += 1
            if duplicate_of:
                duplicates += 1
            elif (
                not stale
                and article_type not in {"opinion", "commentary"}
                and relevance_score >= MIN_AGENT_NEWS_RELEVANCE
            ):
                agent_candidates.append((relevance_score, article, stale))
            if article.provider_seen_at and (
                latest_data_at is None or article.provider_seen_at > latest_data_at
            ):
                latest_data_at = article.provider_seen_at

        for _, article, _ in sorted(agent_candidates, key=lambda candidate: candidate[0], reverse=True)[
            :MAX_AGENT_NEWS_ITEMS_PER_SYNC
        ]:
            url_hash = hashlib.sha256(article.canonical_url.encode("utf-8")).hexdigest()
            feed_id = f"gdelt_{url_hash[:24]}"
            sanitized = inspect_and_sanitize_text(article.headline)
            conn.execute(
                """
                INSERT OR IGNORE INTO feed_items (
                    feed_id, company_id, headline, content, source_identifier, timestamp,
                    document_reference, category, trust_status, scenario_tag, is_fixture,
                    injection_detected, sanitized_content
                ) VALUES (?, ?, ?, '', ?, ?, ?, 'market_news', ?, NULL, 0, ?, ?)
                """,
                (
                    feed_id,
                    company_id,
                    article.headline,
                    article.publisher,
                    article.provider_seen_at or retrieved_at,
                    article.canonical_url,
                    "flagged" if sanitized.is_suspicious else "unverified",
                    1 if sanitized.is_suspicious else 0,
                    sanitized.sanitized_text,
                ),
            )

        record_provider_health(
            conn,
            ProviderHealth(
                provider_name=provider.provider_name,
                provider_kind="supplementary_news_metadata",
                status="available",
                message=(
                    f"GDELT returned {len(articles)} metadata item(s); publisher content was not fetched."
                ),
                feed_type="historical",
                latest_data_at=latest_data_at,
            ),
            latest_data_at=latest_data_at,
            latency_ms=int((datetime.now(UTC) - started).total_seconds() * 1000),
        )
        conn.execute(
            """
            INSERT INTO provider_sync_state(
                provider_name, resource_key, last_synced_at, last_success_at,
                latest_data_at, status, error_type
            ) VALUES ('gdelt', ?, ?, ?, ?, 'available', NULL)
            ON CONFLICT(provider_name, resource_key) DO UPDATE SET
                last_synced_at = excluded.last_synced_at,
                last_success_at = excluded.last_success_at,
                latest_data_at = COALESCE(excluded.latest_data_at, provider_sync_state.latest_data_at),
                status = 'available',
                error_type = NULL
            """,
            (company_id, retrieved_at, retrieved_at, latest_data_at),
        )

    return {
        "status": "available",
        "provider": provider.provider_name,
        "cached": False,
        "articles_returned": len(articles),
        "articles_imported": imported,
        "duplicates_detected": duplicates,
        "latest_data_at": latest_data_at,
    }


def list_company_news(
    company_id: str | None = None,
    *,
    include_stale: bool = True,
    limit: int = 50,
) -> list[dict[str, Any]]:
    safe_limit = min(max(limit, 1), 100)
    filters: list[str] = []
    params: list[Any] = []
    if company_id:
        filters.append("n.company_id = ?")
        params.append(company_id)
    if not include_stale:
        filters.append("n.is_stale = 0")
    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""
    params.append(safe_limit)
    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT n.article_id, n.provider_name, n.canonical_url, n.headline, n.publisher,
                   n.published_at, n.provider_seen_at, n.retrieved_at, n.company_id,
                   n.sector, n.content_excerpt, n.content_extraction_permitted,
                   n.relevance_score, n.relevance_reasons_json, n.article_type,
                   n.sentiment_label, n.sentiment_score, n.verification_state,
                   n.duplicate_of, n.is_stale, n.language, n.is_fixture
            FROM news_articles n
            {where_clause}
            ORDER BY n.duplicate_of IS NULL DESC, n.is_stale ASC,
                     n.relevance_score DESC, COALESCE(n.provider_seen_at, n.retrieved_at) DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
    results = []
    for row in rows:
        item = dict(row)
        item["relevance_reasons"] = json.loads(item.pop("relevance_reasons_json") or "[]")
        results.append(item)
    return results
