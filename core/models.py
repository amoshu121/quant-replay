from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .utils import clamp


class SentimentAssessment(BaseModel):
    direction: Literal["LONG", "SHORT", "NEUTRAL"]
    score: float = Field(description="Directional sentiment score in [-1, 1].")
    confidence: float = Field(description="Model confidence in [0, 1].")
    summary: str = Field(description="Short thesis explaining the sentiment.")
    key_drivers: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)

    @field_validator("score", mode="before")
    @classmethod
    def _clamp_score(cls, value: float) -> float:
        return clamp(float(value), -1.0, 1.0)

    @field_validator("confidence", mode="before")
    @classmethod
    def _clamp_confidence(cls, value: float) -> float:
        return clamp(float(value), 0.0, 1.0)


class TechnicalAssessment(BaseModel):
    direction: Literal["LONG", "SHORT", "NEUTRAL"]
    score: float = Field(description="Composite technical score in [-1, 1].")
    macd: float
    macd_signal: float
    macd_hist: float
    sma_short: float
    sma_long: float


class BacktestSummary(BaseModel):
    final_equity: float
    total_return_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    trade_count: int
    symbols: list[str]
    llm_provider: str
    llm_model: str
