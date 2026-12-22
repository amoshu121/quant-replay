from __future__ import annotations

import asyncio
from typing import Iterable
from xml.etree import ElementTree as ET

import aiohttp

from ..compaction import clean_text, compact_for_sentiment
from ..models import NewsItem, NewsQuery, RetryConfig
from ..utils import coerce_datetime, match_symbols_in_text, normalize_symbols
from .base import BaseNewsProvider


class NasdaqRSSProvider(BaseNewsProvider):
    """Fetch market news from Nasdaq's public RSS feeds."""

    provider_name = "nasdaq_rss"
    endpoint = "https://www.nasdaq.com/feed/rssoutbound"

    def __init__(
        self,
        *,
        categories: Iterable[str] = ("stocks",),
        timeout_seconds: float = 10.0,
        retry: RetryConfig | None = None,
        user_agent: str = "llm-quant-engine/news-ingestion",
        compact_max_chars: int = 420,
    ):
        super().__init__(
            timeout_seconds=timeout_seconds,
            retry=retry,
            user_agent=user_agent,
            compact_max_chars=compact_max_chars,
        )
        self.categories = [category.lower() for category in categories if str(category).strip()]

    async def fetch(self, query: NewsQuery, session: aiohttp.ClientSession) -> list[NewsItem]:
        tasks: list[asyncio.Task[list[NewsItem]]] = []
        for symbol in normalize_symbols(query.symbols):
            tasks.append(asyncio.create_task(self._fetch_symbol_feed(session, symbol, query)))

        if not tasks or self.categories:
            for category in self.categories:
                tasks.append(asyncio.create_task(self._fetch_category_feed(session, category, query)))

        if not tasks:
            return []

        results = await asyncio.gather(*tasks, return_exceptions=True)
        items: list[NewsItem] = []
        for response in results:
            if isinstance(response, Exception):
                continue
            items.extend(response)
        return items

    async def _fetch_symbol_feed(
        self,
        session: aiohttp.ClientSession,
        symbol: str,
        query: NewsQuery,
    ) -> list[NewsItem]:
        xml_text = await self._request_text(session, self.endpoint, params={"symbol": symbol.lower()})
        return self.parse_feed_text(xml_text, query, requested_symbol=symbol, feed_name=f"symbol:{symbol}")

    async def _fetch_category_feed(
        self,
        session: aiohttp.ClientSession,
        category: str,
        query: NewsQuery,
    ) -> list[NewsItem]:
        xml_text = await self._request_text(session, self.endpoint, params={"category": category})
        return self.parse_feed_text(xml_text, query, requested_symbol=None, feed_name=f"category:{category}")

    def parse_feed_text(
        self,
        xml_text: str,
        query: NewsQuery,
        *,
        requested_symbol: str | None,
        feed_name: str,
    ) -> list[NewsItem]:
        root = ET.fromstring(xml_text)
        channel_title = clean_text(root.findtext("./channel/title")) or "Nasdaq"

        items: list[NewsItem] = []
        for entry in root.findall("./channel/item"):
            title = clean_text(entry.findtext("title"))
            description = clean_text(entry.findtext("description"))
            link = clean_text(entry.findtext("link"))
            pub_date = clean_text(entry.findtext("pubDate"))
            if not title or not pub_date:
                continue

            article_symbols = self._resolve_symbols(
                title=title,
                description=description,
                requested_symbol=requested_symbol,
                candidates=query.symbols,
            )
            if query.symbols and not set(article_symbols).intersection(set(normalize_symbols(query.symbols))):
                continue

            timestamp = coerce_datetime(pub_date)
            if query.since and timestamp < query.since:
                continue
            if query.until and timestamp > query.until:
                continue

            items.append(
                NewsItem(
                    timestamp=timestamp,
                    source=channel_title,
                    symbols=article_symbols,
                    content=compact_for_sentiment(
                        title=title,
                        summary=description,
                        symbols=article_symbols,
                        max_chars=self.compact_max_chars,
                    ),
                    metadata={
                        "provider": self.provider_name,
                        "title": title,
                        "summary": description,
                        "url": link,
                        "feed": feed_name,
                    },
                )
            )

        items.sort(key=lambda item: item.timestamp, reverse=True)
        return items[: query.limit]

    def _resolve_symbols(
        self,
        *,
        title: str,
        description: str,
        requested_symbol: str | None,
        candidates: Iterable[str],
    ) -> list[str]:
        inferred = match_symbols_in_text(" ".join((title, description)), candidates)
        if inferred:
            return inferred
        if requested_symbol:
            return [requested_symbol]
        return []
