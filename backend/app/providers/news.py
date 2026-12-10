"""GDELT article-metadata adapter; never downloads publisher article bodies."""

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from app.core.config import get_settings
from app.providers.base import ProviderError, ProviderHealth

GDELT_DOC_ENDPOINT = "https://api.gdeltproject.org/api/v2/doc/doc"
TRACKING_QUERY_PREFIXES = ("utm_", "fbclid", "gclid", "ocid", "ref")


@dataclass(frozen=True)
class GDELTArticle:
    canonical_url: str
    headline: str
    publisher: str
    provider_seen_at: str | None
    language: str | None
    source_country: str | None


class GDELTNewsProvider:
    provider_name = "gdelt"

    def __init__(
        self,
        timeout_seconds: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds or get_settings().provider_timeout_seconds
        self.transport = transport

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            provider_kind="supplementary_news_metadata",
            status="not_tested",
            message=(
                "GDELT's public DOC API is configured for headline and URL metadata only; "
                "publisher pages are not fetched or republished."
            ),
        )

    async def search_company(
        self,
        company_name: str,
        *,
        max_records: int = 50,
    ) -> list[GDELTArticle]:
        query_name = self._safe_query_name(company_name)
        max_records = min(max(int(max_records), 1), 50)
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout_seconds),
                transport=self.transport,
                headers={"User-Agent": "SIFT/1.0 (financial news metadata; contact: local operator)"},
            ) as client:
                response = await client.get(
                    GDELT_DOC_ENDPOINT,
                    params={
                        "query": f'"{query_name}"',
                        "mode": "ArtList",
                        "format": "json",
                        "maxrecords": str(max_records),
                        "timespan": "7d",
                        "sort": "datedesc",
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException as exc:
            raise ProviderError("timeout", "GDELT request timed out.", retryable=True) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                "http_error",
                f"GDELT returned HTTP {exc.response.status_code}.",
                retryable=exc.response.status_code >= 500,
            ) from None
        except httpx.HTTPError as exc:
            raise ProviderError("network_error", "GDELT could not be reached.", retryable=True) from exc
        except ValueError as exc:
            raise ProviderError("invalid_response", "GDELT returned invalid JSON.") from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("articles", []), list):
            raise ProviderError("invalid_response", "GDELT returned an unexpected article-list response.")

        normalized: list[GDELTArticle] = []
        for item in payload.get("articles", []):
            if not isinstance(item, dict):
                continue
            article = self._normalize_article(item)
            if article is not None:
                normalized.append(article)
        return normalized

    @staticmethod
    def _safe_query_name(company_name: str) -> str:
        name = " ".join(company_name.split())
        name = re.sub(r"[\x00-\x1f\x7f\"{}]", " ", name).strip()
        if not name or len(name) > 100:
            raise ProviderError("invalid_company_name", "A company name of 1-100 characters is required.")
        return name

    @staticmethod
    def _normalize_article(item: dict) -> GDELTArticle | None:
        headline = html.unescape(str(item.get("title", ""))).strip()
        raw_url = str(item.get("url", "")).strip()
        if not headline or len(headline) > 800:
            return None
        canonical_url = canonicalize_article_url(raw_url)
        if canonical_url is None:
            return None

        seen_at = _parse_gdelt_seen_at(item.get("seendate"))
        publisher = str(item.get("domain", "")).strip().lower()[:200]
        if not publisher:
            publisher = urlsplit(canonical_url).hostname or "unknown"
        language = str(item.get("language", "")).strip()[:40] or None
        country = str(item.get("sourceCountry", "")).strip()[:80] or None
        return GDELTArticle(
            canonical_url=canonical_url,
            headline=headline,
            publisher=publisher,
            provider_seen_at=seen_at,
            language=language,
            source_country=country,
        )


def canonicalize_article_url(raw_url: str) -> str | None:
    """Normalize tracking parameters and reject non-web or credential-bearing URLs."""
    try:
        parsed = urlsplit(raw_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        if parsed.username is not None or parsed.password is not None:
            return None
        hostname = parsed.hostname.lower()
        port = f":{parsed.port}" if parsed.port else ""
        path = parsed.path.rstrip("/") or "/"
        query = urlencode(
            sorted(
                (key, value)
                for key, value in parse_qsl(parsed.query, keep_blank_values=True)
                if not any(key.lower().startswith(prefix) for prefix in TRACKING_QUERY_PREFIXES)
            )
        )
    except ValueError:
        return None
    return urlunsplit((parsed.scheme.lower(), hostname + port, path, query, ""))


def _parse_gdelt_seen_at(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    except ValueError:
        return None
    return parsed.isoformat(timespec="seconds").replace("+00:00", "Z")
