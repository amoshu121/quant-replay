from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from event_bus import MessageBusConfig
from news_ingestion import NewsIngestionConfig


class MarketDataConfig(BaseModel):
    source: Literal["synthetic", "csv", "yfinance"] = "synthetic"
    symbols: list[str] = Field(default_factory=lambda: ["AAPL"])
    csv_path: str | None = None
    start: datetime = Field(default_factory=lambda: datetime(2024, 1, 2))
    end: datetime = Field(default_factory=lambda: datetime(2024, 5, 31))
    interval: str = "1d"
    bar_count: int = 100
    seed: int = 11

    @model_validator(mode="after")
    def _validate_csv_requirements(self) -> "MarketDataConfig":
        if self.source == "csv" and not self.csv_path:
            raise ValueError("market.csv_path is required when market.source='csv'")
        return self


class NewsDataConfig(BaseModel):
    source: Literal["synthetic", "csv", "live", "none"] = "synthetic"
    csv_path: str | None = None
    live_limit: int = 25
    live_topics: list[str] = Field(default_factory=list)
    live_since: datetime | None = None
    live_until: datetime | None = None
    align_live_to_market_range: bool = False
    ingestion: NewsIngestionConfig = Field(default_factory=NewsIngestionConfig)

    @model_validator(mode="after")
    def _validate_csv_requirements(self) -> "NewsDataConfig":
        if self.source == "csv" and not self.csv_path:
            raise ValueError("news.csv_path is required when news.source='csv'")
        return self


class LLMConfig(BaseModel):
    provider: Literal["auto", "rule_based", "openai", "gemini"] = "auto"
    model: str | None = None
    timeout_seconds: int = 30
    max_concurrency: int = 8
    temperature: float = 0.1
    reasoning_effort: str | None = "minimal"


class StrategyConfig(BaseModel):
    short_window: int = 12
    long_window: int = 26
    signal_window: int = 9
    sma_short_window: int = 20
    sma_long_window: int = 50
    tech_weight: float = 0.55
    sentiment_weight: float = 0.45
    entry_threshold: float = 0.25
    exit_threshold: float = 0.08
    order_size: float = 10.0
    min_bars: int = 50
    sentiment_ttl_hours: float = 72.0


class BrokerConfig(BaseModel):
    exchange: str = "SIMULATED"
    commission_bps: float = 2.0
    slippage_bps: float = 1.0
    minimum_commission: float = 1.0


class PortfolioConfig(BaseModel):
    initial_cash: float = 100_000.0


class BacktestConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market: MarketDataConfig = Field(default_factory=MarketDataConfig)
    news: NewsDataConfig = Field(default_factory=NewsDataConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    strategy: StrategyConfig = Field(default_factory=StrategyConfig)
    broker: BrokerConfig = Field(default_factory=BrokerConfig)
    portfolio: PortfolioConfig = Field(default_factory=PortfolioConfig)
    event_bus: MessageBusConfig = Field(default_factory=MessageBusConfig)
    output_dir: str = "artifacts"


def load_config(config_path: str | None = None) -> BacktestConfig:
    """Load config JSON from disk, or return the default demo config."""
    if not config_path:
        return BacktestConfig()

    raw_payload = json.loads(Path(config_path).read_text(encoding="utf-8"))
    return BacktestConfig.model_validate(raw_payload)
