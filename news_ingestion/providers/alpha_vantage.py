from __future__ import annotations

from typing import Any, Iterable

import aiohttp

from ..compaction import clean_text, compact_for_sentiment
from ..models import NewsItem, NewsQuery, RetryConfig
from ..utils import coerce_datetime, format_alpha_vantage_datetime, match_symbols_in_text, normalize_symbols
from .base import BaseNewsProvider, ProviderRequestError


class AlphaVantageNewsProvider(BaseNewsProvider):
    """Fetch real market news through Alpha Vantage's NEWS_SENTIMENT endpoint."""

    provider_name = "alpha_vantage"
    endpoint = "https://www.alphavantage.co/query"

    def __init__(
        self,
        *,
        api_key: str,
        default_topics: Iterable[str] = (),
        default_sort: str = "LATEST",
        default_limit: int = 50,
        timeout_seconds: float = 10.0,
        retry: RetryConfig | None = None,
        user_agent: str = "llm-quant-engine/news-ingestion",
        compact_max_chars: int = 420,
    ):
        if not api_key:
            raise ValueError("Alpha Vantage provider requires an API key")
        super().__init__(
            timeout_seconds=timeout_seconds,
            retry=retry,
            user_agent=user_agent,
            compact_max_chars=compact_max_chars,
        )
        self.api_key = api_key
        self.default_topics = [topic.lower() for topic in default_topics if str(topic).strip()]
        self.default_sort = default_sort.upper()
        self.default_limit = default_limit

    async def fetch(self, query: NewsQuery, session: aiohttp.ClientSession) -> list[NewsItem]:
        params: dict[str, Any] = {
            "function": "NEWS_SENTIMENT",
            "apikey": self.api_key,
            "sort": self.default_sort,
            "limit": min(query.limit, self.default_limit),
        }
        if query.symbols:
            params["tickers"] = ",".join(normalize_symbols(query.symbols))

        topics = normalize_symbols(query.topics) or self.default_topics
        if topics:
            params["topics"] = ",".join(topic.lower() for topic in topics)

        if query.since:
            params["time_from"] = format_alpha_vantage_datetime(query.since)
        if query.until:
            params["time_to"] = format_alpha_vantage_datetime(query.until)

        payload = await self._request_json(session, self.endpoint, params=params)
        return self.parse_payload(payload, query)

    def parse_payload(self, payload: dict[str, Any], query: NewsQuery) -> list[NewsItem]:
        if "Error Message" in payload:
            raise ProviderRequestError(payload["Error Message"])
        if "Note" in payload:
            raise ProviderRequestError(payload["Note"])
        if "Information" in payload and "feed" not in payload:
            raise ProviderRequestError(str(payload["Information"]))

        feed = payload.get("feed", [])
        items: list[NewsItem] = []
        for entry in feed:
            title = clean_text(str(entry.get("title") or ""))
            summary = clean_text(str(entry.get("summary") or ""))
            published = entry.get("time_published")
            if not title or not published:
                continue

            symbols = self._resolve_symbols(entry, title=title, summary=summary, candidates=query.symbols)
            timestamp = coerce_datetime(published)
            if query.since and timestamp < query.since:
                continue
            if query.until and timestamp > query.until:
                continue

            items.append(
                NewsItem(
                    timestamp=timestamp,
                    source=clean_text(str(entry.get("source") or "Alpha Vantage")),
                    symbols=symbols,
                    content=compact_for_sentiment(
                        title=title,
                        summary=summary,
                        symbols=symbols,
                        max_chars=self.compact_max_chars,
                    ),
                    metadata={
                        "provider": self.provider_name,
                        "title": title,
                        "summary": summary,
                        "url": clean_text(str(entry.get("url") or "")),
                        "authors": entry.get("authors") or [],
                        "source_domain": entry.get("source_domain"),
                        "banner_image": entry.get("banner_image"),
                        "category_within_source": entry.get("category_within_source"),
                        "overall_sentiment_score": entry.get("overall_sentiment_score"),
                        "overall_sentiment_label": entry.get("overall_sentiment_label"),
                        "topics": entry.get("topics") or [],
                        "ticker_sentiment": entry.get("ticker_sentiment") or [],
                    },
                )
            )

        items.sort(key=lambda item: item.timestamp, reverse=True)
        return items[: query.limit]

    def _resolve_symbols(
        self,
        entry: dict[str, Any],
        *,
        title: str,
        summary: str,
        candidates: Iterable[str],
    ) -> list[str]:
        ticker_sentiment = entry.get("ticker_sentiment") or []
        sentiment_symbols = [
            str(item.get("ticker")).upper()
            for item in ticker_sentiment
            if isinstance(item, dict) and item.get("ticker")
        ]
        normalized_sentiment_symbols = normalize_symbols(sentiment_symbols)
        if normalized_sentiment_symbols:
            return normalized_sentiment_symbols

        inferred = match_symbols_in_text(" ".join((title, summary)), candidates)
        if inferred:
            return inferred
        return normalize_symbols(candidates)
