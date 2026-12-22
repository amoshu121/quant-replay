from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RunBacktestRequest(BaseModel):
    symbols: str = Field(default="AAPL,NVDA", description="Comma-separated symbol list")
    provider: Literal["auto", "rule_based", "openai", "gemini"] = "rule_based"
    llm_model: str = ""
    bus: Literal["memory", "redis", "rabbitmq"] = "memory"
    market_source: Literal["synthetic", "csv", "yfinance"] = "synthetic"
    news_source: Literal["synthetic", "csv", "live", "none"] = "synthetic"
    market_csv_path: str = ""
    news_csv_path: str = ""
    live_topics: str = ""
    news_providers: str = "nasdaq_rss"
    alpha_vantage_api_key: str = ""
    live_limit: int = 25
    align_live_to_market_range: bool = False
    initial_cash: float = 100_000.0
    bar_count: int = 100
    tech_weight: float = 0.55
    sentiment_weight: float = 0.45
    entry_threshold: float = 0.25
    exit_threshold: float = 0.08
    order_size: float = 10.0
    commission_bps: float = 2.0
    slippage_bps: float = 1.0
