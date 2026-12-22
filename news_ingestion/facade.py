from __future__ import annotations

import asyncio
import os
from typing import Any, Iterable

import aiohttp

from .dedupe import InMemoryDeduplicator, deduplicate_items
from .models import NewsIngestionConfig, NewsItem, NewsQuery
from .providers import AlphaVantageNewsProvider, BaseNewsProvider, NasdaqRSSProvider


class NewsIngestionFacade:
    """Concurrent facade the coordinator can call from core integration later."""

    def __init__(
        self,
        providers: Iterable[BaseNewsProvider],
        *,
        timeout_seconds: float = 10.0,
        deduplicator: InMemoryDeduplicator | None = None,
    ):
        self.providers = list(providers)
        self.timeout_seconds = timeout_seconds
        self.deduplicator = deduplicator or InMemoryDeduplicator()
        self.last_errors: list[str] = []
        self._session: aiohttp.ClientSession | None = None

    async def fetch(self, query: NewsQuery) -> list[NewsItem]:
        if not self.providers:
            return []

        session = await self._session_or_create()
        results = await asyncio.gather(
            *(provider.fetch(query, session) for provider in self.providers),
            return_exceptions=True,
        )

        items: list[NewsItem] = []
        errors: list[str] = []
        for provider, result in zip(self.providers, results):
            if isinstance(result, Exception):
                errors.append(f"{provider.provider_name}: {result}")
                continue
            items.extend(result)

        self.last_errors = errors

        latest_first = sorted(deduplicate_items(items), key=lambda item: item.timestamp, reverse=True)
        newest = latest_first[: query.limit]
        fresh = self.deduplicator.filter(newest)
        return sorted(fresh, key=lambda item: item.timestamp)

    async def fetch_engine_payloads(self, query: NewsQuery, *, include_metadata: bool = True) -> list[dict[str, Any]]:
        return [item.to_engine_payload(include_metadata=include_metadata) for item in await self.fetch(query)]

    async def aclose(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def _session_or_create(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session


def build_news_facade(config: NewsIngestionConfig | dict[str, Any] | None = None) -> NewsIngestionFacade:
    settings = config if isinstance(config, NewsIngestionConfig) else NewsIngestionConfig.model_validate(config or {})
    providers: list[BaseNewsProvider] = []
    alpha_vantage_api_key = settings.alpha_vantage_api_key or os.getenv("ALPHA_VANTAGE_API_KEY")

    if "nasdaq_rss" in settings.providers:
        providers.append(
            NasdaqRSSProvider(
                categories=settings.nasdaq_categories,
                timeout_seconds=settings.timeout_seconds,
                retry=settings.retry,
                user_agent=settings.user_agent,
                compact_max_chars=settings.compact_max_chars,
            )
        )

    if "alpha_vantage" in settings.providers and alpha_vantage_api_key:
        providers.append(
            AlphaVantageNewsProvider(
                api_key=alpha_vantage_api_key,
                default_topics=settings.alpha_vantage_topics,
                default_sort=settings.alpha_vantage_sort,
                default_limit=settings.alpha_vantage_limit,
                timeout_seconds=settings.timeout_seconds,
                retry=settings.retry,
                user_agent=settings.user_agent,
                compact_max_chars=settings.compact_max_chars,
            )
        )

    return NewsIngestionFacade(
        providers,
        timeout_seconds=settings.timeout_seconds,
        deduplicator=InMemoryDeduplicator(capacity=settings.dedupe_capacity),
    )


async def fetch_news_items(
    *,
    config: NewsIngestionConfig | dict[str, Any] | None = None,
    symbols: Iterable[str] = (),
    topics: Iterable[str] = (),
    since=None,
    until=None,
    limit: int = 25,
) -> list[NewsItem]:
    facade = build_news_facade(config)
    try:
        return await facade.fetch(
            NewsQuery(
                symbols=list(symbols),
                topics=list(topics),
                since=since,
                until=until,
                limit=limit,
            )
        )
    finally:
        await facade.aclose()


async def fetch_news_payloads(
    *,
    config: NewsIngestionConfig | dict[str, Any] | None = None,
    symbols: Iterable[str] = (),
    topics: Iterable[str] = (),
    since=None,
    until=None,
    limit: int = 25,
    include_metadata: bool = True,
) -> list[dict[str, Any]]:
    items = await fetch_news_items(
        config=config,
        symbols=symbols,
        topics=topics,
        since=since,
        until=until,
        limit=limit,
    )
    return [item.to_engine_payload(include_metadata=include_metadata) for item in items]
