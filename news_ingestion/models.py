from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .utils import coerce_datetime, normalize_symbols


def _normalize_text_list(value: object, *, lower: bool = False) -> list[str]:
    if value is None:
        return []

    if isinstance(value, str):
        parts = value.replace("|", ",").split(",")
    else:
        parts = list(value) if not isinstance(value, (int, float, bool)) else [value]

    cleaned: list[str] = []
    seen: set[str] = set()
    for part in parts:
        token = str(part).strip()
        if lower:
            token = token.lower()
        if not token or token in seen:
            continue
        cleaned.append(token)
        seen.add(token)
    return cleaned


class RetryConfig(BaseModel):
    attempts: int = 3
    backoff_seconds: float = 0.75


class NewsQuery(BaseModel):
    symbols: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    since: datetime | None = None
    until: datetime | None = None
    limit: int = 25

    @field_validator("symbols", "topics", mode="before")
    @classmethod
    def _normalize_sequences(cls, value: object) -> list[str]:
        return normalize_symbols(value)

    @field_validator("since", "until", mode="before")
    @classmethod
    def _coerce_datetime(cls, value: object) -> datetime | None:
        if value is None:
            return None
        return coerce_datetime(value)


class NewsItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: datetime
    source: str
    symbols: list[str] = Field(default_factory=list)
    content: str
    metadata: dict[str, Any] | None = None

    @field_validator("timestamp", mode="before")
    @classmethod
    def _coerce_timestamp(cls, value: object) -> datetime:
        return coerce_datetime(value)

    @field_validator("symbols", mode="before")
    @classmethod
    def _normalize_symbols(cls, value: object) -> list[str]:
        return normalize_symbols(value)

    @field_validator("source", "content")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Text fields may not be empty")
        return cleaned

    def to_engine_payload(self, include_metadata: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "timestamp": self.timestamp,
            "source": self.source,
            "symbols": ",".join(self.symbols),
            "content": self.content,
        }
        if include_metadata and self.metadata:
            payload["metadata"] = self.metadata
        return payload


class NewsIngestionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    providers: list[Literal["nasdaq_rss", "alpha_vantage"]] = Field(default_factory=lambda: ["nasdaq_rss"])
    timeout_seconds: float = 10.0
    retry: RetryConfig = Field(default_factory=RetryConfig)
    user_agent: str = "llm-quant-engine/news-ingestion"
    compact_max_chars: int = 420
    dedupe_capacity: int = 4096
    nasdaq_categories: list[str] = Field(default_factory=lambda: ["stocks"])
    alpha_vantage_api_key: str | None = None
    alpha_vantage_topics: list[str] = Field(default_factory=list)
    alpha_vantage_sort: Literal["LATEST", "EARLIEST", "RELEVANCE"] = "LATEST"
    alpha_vantage_limit: int = 50

    @field_validator("providers", "nasdaq_categories", "alpha_vantage_topics", mode="before")
    @classmethod
    def _normalize_text_lists(cls, value: object) -> list[str]:
        return _normalize_text_list(value, lower=True)
