from __future__ import annotations

import asyncio
import json
import logging
import os
from abc import ABC, abstractmethod

import aiohttp

from .config import LLMConfig
from .events import NewsEvent, SignalEvent
from .models import SentimentAssessment
from .prompts import SENTIMENT_SYSTEM_PROMPT, build_sentiment_prompt
from .utils import clamp, score_to_direction

logger = logging.getLogger(__name__)


class BaseSentimentAnalyzer(ABC):
    provider_name: str = "rule_based"
    model_name: str = "rule_based"

    @abstractmethod
    async def analyze(self, symbol: str, news_event: NewsEvent) -> SentimentAssessment:
        raise NotImplementedError

    async def aclose(self) -> None:
        return None


class RuleBasedSentimentAnalyzer(BaseSentimentAnalyzer):
    provider_name = "rule_based"
    model_name = "keyword_lexicon_v1"

    POSITIVE_TERMS = {
        "beats": 0.30,
        "surge": 0.22,
        "upgrade": 0.24,
        "raises guidance": 0.32,
        "improved": 0.18,
        "expanding": 0.20,
        "strong": 0.16,
        "upside": 0.22,
        "constructive": 0.16,
        "traction": 0.18,
    }
    NEGATIVE_TERMS = {
        "miss": -0.28,
        "downgrade": -0.24,
        "regulatory": -0.18,
        "lawsuit": -0.30,
        "slowing": -0.20,
        "delays": -0.18,
        "weaker": -0.22,
        "downside": -0.24,
        "cutting expectations": -0.28,
        "pressure": -0.16,
    }

    async def analyze(self, symbol: str, news_event: NewsEvent) -> SentimentAssessment:
        text = news_event.content.lower()
        hits: list[str] = []
        raw_score = 0.0

        for phrase, weight in self.POSITIVE_TERMS.items():
            if phrase in text:
                raw_score += weight
                hits.append(phrase)
        for phrase, weight in self.NEGATIVE_TERMS.items():
            if phrase in text:
                raw_score += weight
                hits.append(phrase)

        score = clamp(raw_score, -1.0, 1.0)
        confidence = clamp(0.35 + (0.12 * len(hits)) + (0.30 * abs(score)), 0.20, 0.95)
        direction = score_to_direction(score, threshold=0.12)
        if not hits:
            summary = f"{symbol}: no strong directional language detected in the text."
        else:
            summary = f"{symbol}: rule-based engine detected {direction.lower()} cues from {', '.join(hits[:4])}."

        return SentimentAssessment(
            direction=direction,
            score=score,
            confidence=confidence,
            summary=summary,
            key_drivers=hits[:5],
            risk_flags=[],
        )


class OpenAISentimentAnalyzer(BaseSentimentAnalyzer):
    provider_name = "openai"

    def __init__(self, config: LLMConfig):
        self.model_name = config.model or "gpt-5-mini"
        self.timeout_seconds = config.timeout_seconds
        self.reasoning_effort = config.reasoning_effort
        self._semaphore = asyncio.Semaphore(config.max_concurrency)
        self._session: aiohttp.ClientSession | None = None

    async def _session_or_create(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def analyze(self, symbol: str, news_event: NewsEvent) -> SentimentAssessment:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")

        session = await self._session_or_create()
        schema = SentimentAssessment.model_json_schema()
        payload: dict[str, object] = {
            "model": self.model_name,
            "instructions": SENTIMENT_SYSTEM_PROMPT,
            "input": build_sentiment_prompt(symbol, news_event),
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "sentiment_assessment",
                    "schema": schema,
                    "strict": True,
                }
            },
        }
        if self.reasoning_effort:
            payload["reasoning"] = {"effort": self.reasoning_effort}

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        async with self._semaphore:
            async with session.post("https://api.openai.com/v1/responses", headers=headers, json=payload) as response:
                body_text = await response.text()
                if response.status >= 400:
                    raise RuntimeError(f"OpenAI error {response.status}: {body_text}")
                payload = json.loads(body_text)

        response_text = self._extract_text(payload)
        return SentimentAssessment.model_validate_json(response_text)

    def _extract_text(self, payload: dict) -> str:
        output = payload.get("output", [])
        collected: list[str] = []
        for item in output:
            for content in item.get("content", []):
                text = content.get("text")
                if isinstance(text, str):
                    collected.append(text)
        if not collected:
            raise ValueError("No text content found in OpenAI response payload")
        return "\n".join(collected)

    async def aclose(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()


class GeminiSentimentAnalyzer(BaseSentimentAnalyzer):
    provider_name = "gemini"

    def __init__(self, config: LLMConfig):
        self.model_name = config.model or "gemini-2.5-flash"
        self.timeout_seconds = config.timeout_seconds
        self.temperature = config.temperature
        self._semaphore = asyncio.Semaphore(config.max_concurrency)
        self._session: aiohttp.ClientSession | None = None

    async def _session_or_create(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def analyze(self, symbol: str, news_event: NewsEvent) -> SentimentAssessment:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")

        session = await self._session_or_create()
        payload = {
            "system_instruction": {
                "parts": [{"text": SENTIMENT_SYSTEM_PROMPT}]
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": build_sentiment_prompt(symbol, news_event)}],
                }
            ],
            "generationConfig": {
                "temperature": self.temperature,
                "responseMimeType": "application/json",
                "responseJsonSchema": SentimentAssessment.model_json_schema(),
            },
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent"
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }
        async with self._semaphore:
            async with session.post(url, headers=headers, json=payload) as response:
                body_text = await response.text()
                if response.status >= 400:
                    raise RuntimeError(f"Gemini error {response.status}: {body_text}")
                payload = json.loads(body_text)

        response_text = payload["candidates"][0]["content"]["parts"][0]["text"]
        return SentimentAssessment.model_validate_json(response_text)

    async def aclose(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()


class FallbackSentimentAnalyzer(BaseSentimentAnalyzer):
    """Try the preferred model first, then degrade gracefully to a deterministic analyzer."""

    def __init__(self, primary: BaseSentimentAnalyzer, fallback: BaseSentimentAnalyzer):
        self.primary = primary
        self.fallback = fallback
        self.provider_name = primary.provider_name
        self.model_name = primary.model_name

    async def analyze(self, symbol: str, news_event: NewsEvent) -> SentimentAssessment:
        try:
            return await self.primary.analyze(symbol, news_event)
        except Exception as exc:
            logger.warning("Primary analyzer failed, falling back to rule-based mode: %s", exc)
            return await self.fallback.analyze(symbol, news_event)

    async def aclose(self) -> None:
        await self.primary.aclose()
        await self.fallback.aclose()


def build_sentiment_analyzer(config: LLMConfig) -> BaseSentimentAnalyzer:
    """Choose a provider based on config and available API keys."""
    provider = config.provider
    if provider == "auto":
        if os.getenv("OPENAI_API_KEY"):
            provider = "openai"
        elif os.getenv("GEMINI_API_KEY"):
            provider = "gemini"
        else:
            provider = "rule_based"

    if provider == "openai":
        return FallbackSentimentAnalyzer(OpenAISentimentAnalyzer(config), RuleBasedSentimentAnalyzer())
    if provider == "gemini":
        return FallbackSentimentAnalyzer(GeminiSentimentAnalyzer(config), RuleBasedSentimentAnalyzer())
    return RuleBasedSentimentAnalyzer()


class SentimentSignalEngine:
    """Convert unstructured text events into structured SignalEvent objects."""

    subscriptions = (NewsEvent,)

    def __init__(self, analyzer: BaseSentimentAnalyzer):
        self.analyzer = analyzer

    async def on_event(self, event: NewsEvent, context) -> None:
        for symbol in event.symbols:
            context.spawn(self._analyze_symbol(symbol, event, context))

    async def _analyze_symbol(self, symbol: str, event: NewsEvent, context) -> None:
        assessment = await self.analyzer.analyze(symbol, event)
        await context.publish(
            SignalEvent(
                symbol=symbol,
                timestamp=event.timestamp,
                direction=assessment.direction,
                confidence=assessment.confidence,
                source=f"{self.analyzer.provider_name.upper()}_SENTIMENT",
                metadata={
                    "score": assessment.score,
                    "summary": assessment.summary,
                    "key_drivers": assessment.key_drivers,
                    "risk_flags": assessment.risk_flags,
                    "model": self.analyzer.model_name,
                },
            )
        )

    async def aclose(self) -> None:
        await self.analyzer.aclose()
