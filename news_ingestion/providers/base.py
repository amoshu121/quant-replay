from __future__ import annotations

import asyncio
import json
from abc import ABC, abstractmethod
from typing import Any

import aiohttp

from ..models import NewsItem, NewsQuery, RetryConfig


class ProviderRequestError(RuntimeError):
    pass


class BaseNewsProvider(ABC):
    provider_name: str = "base"
    retryable_statuses = {429, 500, 502, 503, 504}

    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        retry: RetryConfig | None = None,
        user_agent: str = "llm-quant-engine/news-ingestion",
        compact_max_chars: int = 420,
    ):
        self.timeout_seconds = timeout_seconds
        self.retry = retry or RetryConfig()
        self.user_agent = user_agent
        self.compact_max_chars = compact_max_chars

    @abstractmethod
    async def fetch(self, query: NewsQuery, session: aiohttp.ClientSession) -> list[NewsItem]:
        raise NotImplementedError

    async def _request_text(
        self,
        session: aiohttp.ClientSession,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> str:
        return await self._request(session, url, params=params, headers=headers, expect_json=False)

    async def _request_json(
        self,
        session: aiohttp.ClientSession,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        payload = await self._request(session, url, params=params, headers=headers, expect_json=True)
        if not isinstance(payload, dict):
            raise ProviderRequestError(f"{self.provider_name} returned a non-object JSON payload")
        return payload

    async def _request(
        self,
        session: aiohttp.ClientSession,
        url: str,
        *,
        params: dict[str, Any] | None,
        headers: dict[str, str] | None,
        expect_json: bool,
    ) -> Any:
        merged_headers = {"User-Agent": self.user_agent, **(headers or {})}
        last_error: Exception | None = None

        for attempt in range(1, self.retry.attempts + 1):
            try:
                async with session.get(
                    url,
                    params=params,
                    headers=merged_headers,
                    timeout=aiohttp.ClientTimeout(total=self.timeout_seconds),
                ) as response:
                    body_text = await response.text()
                    if response.status >= 400:
                        error = ProviderRequestError(
                            f"{self.provider_name} request failed with HTTP {response.status}: {body_text[:200]}"
                        )
                        if response.status not in self.retryable_statuses:
                            raise error
                        last_error = error
                        raise error

                    if expect_json:
                        return json.loads(body_text)
                    return body_text
            except (aiohttp.ClientError, asyncio.TimeoutError, ProviderRequestError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt >= self.retry.attempts:
                    raise ProviderRequestError(
                        f"{self.provider_name} failed after {self.retry.attempts} attempts"
                    ) from exc
                await asyncio.sleep(self.retry.backoff_seconds * attempt)

        raise ProviderRequestError(f"{self.provider_name} failed: {last_error}")
