from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import polars as pl

from .config import StrategyConfig
from .engine import Component
from .events import FillEvent, MarketEvent, OrderEvent, SignalEvent
from .indicators import derive_technical_assessment
from .utils import clamp


@dataclass
class SentimentState:
    timestamp: datetime
    score: float
    confidence: float
    source: str
    summary: str


class SignalFusionStrategy(Component):
    """Fuse Polars-based technical signals with LLM-derived sentiment alpha."""

    subscriptions = (MarketEvent, SignalEvent, FillEvent)

    def __init__(self, config: StrategyConfig):
        self.config = config
        self.history: dict[str, list[dict[str, float | datetime]]] = {}
        self.sentiment_state: dict[str, SentimentState] = {}
        self.current_position: dict[str, float] = {}

    async def on_event(self, event, context) -> None:
        if isinstance(event, SignalEvent):
            self._update_sentiment_state(event)
            return
        if isinstance(event, FillEvent):
            self._update_position_state(event)
            return
        if isinstance(event, MarketEvent):
            await self._process_market_bar(event, context)

    def _update_sentiment_state(self, event: SignalEvent) -> None:
        score = float((event.metadata or {}).get("score", 0.0))
        summary = str((event.metadata or {}).get("summary", ""))
        self.sentiment_state[event.symbol] = SentimentState(
            timestamp=event.timestamp,
            score=score,
            confidence=event.confidence,
            source=event.source,
            summary=summary,
        )

    def _update_position_state(self, event: FillEvent) -> None:
        position = self.current_position.get(event.symbol, 0.0)
        if event.direction == "BUY":
            position += event.quantity
        else:
            position -= event.quantity
        self.current_position[event.symbol] = position

    def _effective_sentiment_score(self, symbol: str, market_timestamp: datetime) -> tuple[float, SentimentState | None]:
        state = self.sentiment_state.get(symbol)
        if not state:
            return 0.0, None

        age_hours = max(0.0, (market_timestamp - state.timestamp).total_seconds() / 3600.0)
        if age_hours > self.config.sentiment_ttl_hours:
            return 0.0, None

        freshness = 1.0 - (age_hours / self.config.sentiment_ttl_hours)
        score = clamp(state.score * state.confidence * freshness, -1.0, 1.0)
        return score, state

    async def _process_market_bar(self, event: MarketEvent, context) -> None:
        bar = {
            "timestamp": event.timestamp,
            "open": float(event.data["open"]),
            "high": float(event.data["high"]),
            "low": float(event.data["low"]),
            "close": float(event.data["close"]),
            "volume": float(event.data["volume"]),
        }
        history = self.history.setdefault(event.symbol, [])
        history.append(bar)

        technical = derive_technical_assessment(pl.DataFrame(history), self.config)
        if technical is None:
            return

        sentiment_score, sentiment_state = self._effective_sentiment_score(event.symbol, event.timestamp)
        fused_score = clamp(
            (self.config.tech_weight * technical.score) + (self.config.sentiment_weight * sentiment_score),
            -1.0,
            1.0,
        )

        current_position = self.current_position.get(event.symbol, 0.0)
        target_position = self._target_position(fused_score)
        delta = round(target_position - current_position, 8)
        if abs(delta) < 1e-9:
            return

        direction = "BUY" if delta > 0 else "SELL"
        await context.publish(
            OrderEvent(
                symbol=event.symbol,
                timestamp=event.timestamp,
                order_type="MKT",
                quantity=abs(delta),
                direction=direction,
                metadata={
                    "fused_score": fused_score,
                    "technical_score": technical.score,
                    "technical_direction": technical.direction,
                    "sentiment_score": sentiment_score,
                    "sentiment_summary": sentiment_state.summary if sentiment_state else "",
                    "sentiment_source": sentiment_state.source if sentiment_state else "NONE",
                },
            )
        )

    def _target_position(self, fused_score: float) -> float:
        if fused_score >= self.config.entry_threshold:
            return self.config.order_size
        if fused_score <= -self.config.entry_threshold:
            return -self.config.order_size
        if abs(fused_score) <= self.config.exit_threshold:
            return 0.0
        return 0.0
