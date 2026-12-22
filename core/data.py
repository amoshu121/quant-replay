from __future__ import annotations

import asyncio
import math
import random
from datetime import timedelta
from pathlib import Path

import polars as pl
from news_ingestion import fetch_news_payloads

from .config import MarketDataConfig, NewsDataConfig
from .events import MarketEvent, NewsEvent
from .utils import ensure_datetime, parse_symbols


def _standardize_columns(frame: pl.DataFrame) -> pl.DataFrame:
    rename_map = {
        column: column.lower().replace(" ", "_")
        for column in frame.columns
    }
    frame = frame.rename(rename_map)

    if "date" in frame.columns and "timestamp" not in frame.columns:
        frame = frame.rename({"date": "timestamp"})
    if "datetime" in frame.columns and "timestamp" not in frame.columns:
        frame = frame.rename({"datetime": "timestamp"})

    if "adj_close" in frame.columns and "close" not in frame.columns:
        frame = frame.rename({"adj_close": "close"})

    return frame


def _normalize_market_frame(frame: pl.DataFrame, default_symbol: str | None = None) -> pl.DataFrame:
    frame = _standardize_columns(frame)
    if "symbol" not in frame.columns:
        if not default_symbol:
            raise ValueError("Market data must include a symbol column or default_symbol")
        frame = frame.with_columns(pl.lit(default_symbol).alias("symbol"))

    if frame.schema.get("timestamp") not in {pl.Datetime, pl.Date}:
        frame = frame.with_columns(pl.col("timestamp").cast(pl.Utf8).str.to_datetime(strict=False))
    if frame.schema.get("timestamp") == pl.Date:
        frame = frame.with_columns(pl.col("timestamp").cast(pl.Datetime))

    numeric_columns = [column for column in ("open", "high", "low", "close", "volume") if column in frame.columns]
    frame = frame.with_columns([pl.col(column).cast(pl.Float64) for column in numeric_columns])
    return frame.select("timestamp", "symbol", "open", "high", "low", "close", "volume").sort(["timestamp", "symbol"])


def _normalize_news_frame(frame: pl.DataFrame) -> pl.DataFrame:
    frame = _standardize_columns(frame)
    if frame.schema.get("timestamp") not in {pl.Datetime, pl.Date}:
        frame = frame.with_columns(pl.col("timestamp").cast(pl.Utf8).str.to_datetime(strict=False))
    if frame.schema.get("timestamp") == pl.Date:
        frame = frame.with_columns(pl.col("timestamp").cast(pl.Datetime))

    if "symbols" not in frame.columns and "symbol" in frame.columns:
        frame = frame.with_columns(pl.col("symbol").cast(pl.Utf8).alias("symbols"))
    if "symbols" not in frame.columns:
        frame = frame.with_columns(pl.lit("").alias("symbols"))
    if "source" not in frame.columns:
        frame = frame.with_columns(pl.lit("news").alias("source"))
    if "metadata" not in frame.columns:
        frame = frame.with_columns(pl.lit(None).alias("metadata"))

    return frame.select("timestamp", "source", "symbols", "content", "metadata").sort("timestamp")


def _generate_synthetic_market_data(config: MarketDataConfig) -> pl.DataFrame:
    rows: list[dict[str, object]] = []
    rng = random.Random(config.seed)

    for index, symbol in enumerate(config.symbols):
        base_price = 100.0 + (index * 25.0)
        previous_close = base_price
        for offset in range(config.bar_count):
            timestamp = config.start + timedelta(days=offset)
            cyclical = math.sin(offset / 4.5) * 2.2
            drift = offset * (0.18 + (index * 0.02))
            shock = rng.uniform(-1.25, 1.25)
            close_price = max(5.0, base_price + cyclical + drift + shock)
            open_price = max(5.0, previous_close + rng.uniform(-0.8, 0.8))
            high_price = max(open_price, close_price) + rng.uniform(0.2, 1.4)
            low_price = min(open_price, close_price) - rng.uniform(0.2, 1.4)
            volume = 1_000_000 + (offset * 15_000) + rng.randint(-120_000, 120_000)
            rows.append(
                {
                    "timestamp": timestamp,
                    "symbol": symbol,
                    "open": round(open_price, 4),
                    "high": round(high_price, 4),
                    "low": round(low_price, 4),
                    "close": round(close_price, 4),
                    "volume": float(volume),
                }
            )
            previous_close = close_price

    return _normalize_market_frame(pl.DataFrame(rows))


def _generate_synthetic_news_data(news_config: NewsDataConfig, symbols: list[str], start) -> pl.DataFrame:
    del news_config
    templates = [
        (5, "macro-wire", "Demand is accelerating, management raised guidance, and margins expanded faster than analysts expected."),
        (12, "finx", "A regulatory review and weaker near-term demand are pressuring forecasts, with multiple analysts trimming expectations."),
        (20, "macro-wire", "New product traction remains strong, enterprise bookings improved, and channel checks point to upside."),
        (33, "finx", "Suppliers flagged shipment delays and rising costs, creating downside risk to the next quarter."),
        (48, "market-blog", "Execution is stabilizing, cash generation improved, and investor sentiment turned constructive after the latest update."),
        (63, "market-blog", "Social chatter is deteriorating amid lawsuit headlines and slowing user growth, though management denied the worst claims."),
    ]

    rows: list[dict[str, object]] = []
    for symbol_index, symbol in enumerate(symbols):
        for day_offset, source, content in templates:
            rows.append(
                {
                    "timestamp": start + timedelta(days=day_offset + symbol_index),
                    "source": source,
                    "symbols": symbol,
                    "content": f"{symbol}: {content}",
                }
            )

    return _normalize_news_frame(pl.DataFrame(rows))


def _download_yfinance_payload(config: MarketDataConfig) -> pl.DataFrame:
    import yfinance as yf

    all_rows: list[dict[str, object]] = []
    for symbol in config.symbols:
        downloaded = yf.download(
            symbol,
            start=config.start.strftime("%Y-%m-%d"),
            end=config.end.strftime("%Y-%m-%d"),
            interval=config.interval,
            auto_adjust=False,
            progress=False,
            threads=False,
        )
        if downloaded.empty:
            continue

        downloaded = downloaded.reset_index()
        for row in downloaded.to_dict(orient="records"):
            timestamp = ensure_datetime(row.get("Date") or row.get("Datetime"))
            all_rows.append(
                {
                    "timestamp": timestamp,
                    "symbol": symbol,
                    "open": row["Open"],
                    "high": row["High"],
                    "low": row["Low"],
                    "close": row["Close"],
                    "volume": row.get("Volume", 0.0) or 0.0,
                }
            )

    if not all_rows:
        raise ValueError("No market data returned by yfinance")

    return _normalize_market_frame(pl.DataFrame(all_rows))


async def load_market_data(config: MarketDataConfig) -> pl.DataFrame:
    """Load market bars from synthetic, CSV, or yfinance sources."""
    if config.source == "synthetic":
        return _generate_synthetic_market_data(config)

    if config.source == "csv":
        frame = pl.read_csv(Path(config.csv_path), try_parse_dates=True)
        return _normalize_market_frame(frame)

    return await asyncio.to_thread(_download_yfinance_payload, config)


async def load_news_data(config: NewsDataConfig, symbols: list[str], market_start, market_end=None) -> pl.DataFrame:
    """Load news/tweet-style events from synthetic or CSV sources."""
    if config.source == "none":
        return pl.DataFrame(
            schema={
                "timestamp": pl.Datetime,
                "source": pl.Utf8,
                "symbols": pl.Utf8,
                "content": pl.Utf8,
                "metadata": pl.Object,
            }
        )

    if config.source == "synthetic":
        return _generate_synthetic_news_data(config, symbols, market_start)

    if config.source == "live":
        since = config.live_since
        until = config.live_until
        if config.align_live_to_market_range:
            since = since or market_start
            until = until or market_end
        payloads = await fetch_news_payloads(
            config=config.ingestion,
            symbols=symbols,
            topics=config.live_topics,
            since=since,
            until=until,
            limit=config.live_limit,
            include_metadata=True,
        )
        if not payloads:
            return pl.DataFrame(
                schema={
                    "timestamp": pl.Datetime,
                    "source": pl.Utf8,
                    "symbols": pl.Utf8,
                    "content": pl.Utf8,
                    "metadata": pl.Object,
                }
            )
        return _normalize_news_frame(pl.DataFrame(payloads))

    frame = pl.read_csv(Path(config.csv_path), try_parse_dates=True)
    return _normalize_news_frame(frame)


class HistoricalReplaySource:
    """Merge structured bars and unstructured news into a single time-ordered stream."""

    def __init__(self, market_data: pl.DataFrame, news_data: pl.DataFrame):
        self.market_data = market_data
        self.news_data = news_data

    def iter_events(self):
        timeline: list[tuple[object, int, object]] = []

        for row in self.market_data.iter_rows(named=True):
            timeline.append(
                (
                    row["timestamp"],
                    1,
                    MarketEvent(
                        symbol=str(row["symbol"]),
                        timestamp=ensure_datetime(row["timestamp"]),
                        data={
                            "open": float(row["open"]),
                            "high": float(row["high"]),
                            "low": float(row["low"]),
                            "close": float(row["close"]),
                            "volume": float(row["volume"]),
                        },
                    ),
                )
            )

        for row in self.news_data.iter_rows(named=True):
            timeline.append(
                (
                    row["timestamp"],
                    0,
                    NewsEvent(
                        symbols=parse_symbols(row["symbols"]),
                        source=str(row["source"]),
                        timestamp=ensure_datetime(row["timestamp"]),
                        content=str(row["content"]),
                        metadata=row.get("metadata"),
                    ),
                )
            )

        timeline.sort(key=lambda item: (item[0], item[1]))
        for _, _, event in timeline:
            yield event
