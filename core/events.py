from dataclasses import dataclass, field
from typing import Any, Optional
from datetime import datetime


@dataclass
class Event:
    """Base Event class"""

    pass


@dataclass
class MarketEvent(Event):
    """
    Handles receipt of new structured market data (e.g., K-lines/OHLCV).
    """

    symbol: str
    timestamp: datetime
    data: Any  # Typically a Polars DataFrame row or dict


@dataclass
class NewsEvent(Event):
    """
    Handles receipt of new unstructured text data (News, Tweets).
    """

    source: str
    timestamp: datetime
    content: str
    symbols: list[str] = field(default_factory=list)
    metadata: Optional[dict] = None


@dataclass
class SignalEvent(Event):
    """
    Emitted by Strategy or LLM to signal a directional view.
    Direction: 'LONG', 'SHORT', or 'NEUTRAL'
    """

    symbol: str
    timestamp: datetime
    direction: str
    confidence: float
    source: str  # e.g., 'MACD', 'GEMINI_SENTIMENT'
    metadata: Optional[dict] = None


@dataclass
class OrderEvent(Event):
    """
    Emitted by Strategy to place a trade.
    """

    symbol: str
    timestamp: datetime
    order_type: str  # 'MKT', 'LMT'
    quantity: float
    direction: str  # 'BUY', 'SELL'
    metadata: Optional[dict] = None


@dataclass
class FillEvent(Event):
    """
    Emitted by Broker after order execution.
    """

    timestamp: datetime
    symbol: str
    exchange: str
    quantity: float
    direction: str
    fill_cost: float
    commission: float
    metadata: Optional[dict] = None
