from __future__ import annotations

import polars as pl

from .config import StrategyConfig
from .models import TechnicalAssessment
from .utils import clamp, score_to_direction


def enrich_with_indicators(history: pl.DataFrame, config: StrategyConfig) -> pl.DataFrame:
    """Compute MACD and moving-average features in Polars."""
    ordered = history.sort("timestamp")
    enriched = ordered.with_columns(
        [
            pl.col("close").ewm_mean(span=config.short_window, adjust=False).alias("ema_fast"),
            pl.col("close").ewm_mean(span=config.long_window, adjust=False).alias("ema_slow"),
            pl.col("close").rolling_mean(window_size=config.sma_short_window).alias("sma_short"),
            pl.col("close").rolling_mean(window_size=config.sma_long_window).alias("sma_long"),
        ]
    ).with_columns((pl.col("ema_fast") - pl.col("ema_slow")).alias("macd"))
    enriched = enriched.with_columns(pl.col("macd").ewm_mean(span=config.signal_window, adjust=False).alias("macd_signal"))
    return enriched.with_columns((pl.col("macd") - pl.col("macd_signal")).alias("macd_hist"))


def derive_technical_assessment(history: pl.DataFrame, config: StrategyConfig) -> TechnicalAssessment | None:
    """Condense the latest indicator state into a single directional score."""
    if history.height < config.min_bars:
        return None

    feature_frame = enrich_with_indicators(history, config)
    latest = feature_frame.tail(1).to_dicts()[0]
    if latest["sma_short"] is None or latest["sma_long"] is None:
        return None

    macd_bias = clamp(latest["macd"] - latest["macd_signal"], -2.0, 2.0) / 2.0
    trend_bias = clamp((latest["sma_short"] - latest["sma_long"]) / max(abs(latest["close"]), 1.0) * 25.0, -1.0, 1.0)
    histogram_bias = clamp(latest["macd_hist"] * 5.0, -1.0, 1.0)

    score = clamp((0.45 * macd_bias) + (0.35 * trend_bias) + (0.20 * histogram_bias), -1.0, 1.0)
    return TechnicalAssessment(
        direction=score_to_direction(score, threshold=0.12),
        score=score,
        macd=float(latest["macd"]),
        macd_signal=float(latest["macd_signal"]),
        macd_hist=float(latest["macd_hist"]),
        sma_short=float(latest["sma_short"]),
        sma_long=float(latest["sma_long"]),
    )
