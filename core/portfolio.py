from __future__ import annotations

import math

import polars as pl

from .config import PortfolioConfig
from .engine import Component
from .events import FillEvent, MarketEvent
from .models import BacktestSummary


class Portfolio(Component):
    """Track cash, positions, equity curve, and executed trades during the backtest."""

    subscriptions = (MarketEvent, FillEvent)

    def __init__(self, config: PortfolioConfig):
        self.initial_cash = config.initial_cash
        self.cash = config.initial_cash
        self.positions: dict[str, float] = {}
        self.last_prices: dict[str, float] = {}
        self.equity_curve: list[dict[str, float | object]] = []
        self.trade_log: list[dict[str, float | object]] = []

    async def on_event(self, event, context) -> None:
        del context
        if isinstance(event, FillEvent):
            self._apply_fill(event)
            self._snapshot(event.timestamp)
            return
        if isinstance(event, MarketEvent):
            self.last_prices[event.symbol] = float(event.data["close"])
            self._snapshot(event.timestamp)

    def _apply_fill(self, event: FillEvent) -> None:
        execution_price = float((event.metadata or {}).get("execution_price", 0.0))
        signed_quantity = event.quantity if event.direction == "BUY" else -event.quantity
        self.positions[event.symbol] = self.positions.get(event.symbol, 0.0) + signed_quantity

        if event.direction == "BUY":
            self.cash -= event.fill_cost + event.commission
        else:
            self.cash += event.fill_cost - event.commission

        self.trade_log.append(
            {
                "timestamp": event.timestamp,
                "symbol": event.symbol,
                "direction": event.direction,
                "quantity": event.quantity,
                "execution_price": execution_price,
                "commission": event.commission,
                "cash_after": self.cash,
                "position_after": self.positions[event.symbol],
                "fused_score": (event.metadata or {}).get("order_metadata", {}).get("fused_score", 0.0),
            }
        )

    def _snapshot(self, timestamp) -> None:
        market_value = sum(quantity * self.last_prices.get(symbol, 0.0) for symbol, quantity in self.positions.items())
        gross_exposure = sum(abs(quantity) * self.last_prices.get(symbol, 0.0) for symbol, quantity in self.positions.items())
        self.equity_curve.append(
            {
                "timestamp": timestamp,
                "equity": self.cash + market_value,
                "cash": self.cash,
                "gross_exposure": gross_exposure,
            }
        )

    def equity_frame(self) -> pl.DataFrame:
        if not self.equity_curve:
            return pl.DataFrame(
                schema={
                    "timestamp": pl.Datetime,
                    "equity": pl.Float64,
                    "cash": pl.Float64,
                    "gross_exposure": pl.Float64,
                }
            )
        frame = pl.DataFrame(self.equity_curve).sort("timestamp")
        return frame.group_by("timestamp", maintain_order=True).agg(
            [
                pl.col("equity").last().alias("equity"),
                pl.col("cash").last().alias("cash"),
                pl.col("gross_exposure").last().alias("gross_exposure"),
            ]
        )

    def trades_frame(self) -> pl.DataFrame:
        if not self.trade_log:
            return pl.DataFrame(
                schema={
                    "timestamp": pl.Datetime,
                    "symbol": pl.Utf8,
                    "direction": pl.Utf8,
                    "quantity": pl.Float64,
                    "execution_price": pl.Float64,
                    "commission": pl.Float64,
                    "cash_after": pl.Float64,
                    "position_after": pl.Float64,
                    "fused_score": pl.Float64,
                }
            )
        return pl.DataFrame(self.trade_log).sort("timestamp")

    def build_summary(self, symbols: list[str], llm_provider: str, llm_model: str) -> BacktestSummary:
        equity_frame = self.equity_frame()
        if equity_frame.is_empty():
            return BacktestSummary(
                final_equity=self.initial_cash,
                total_return_pct=0.0,
                max_drawdown_pct=0.0,
                sharpe_ratio=0.0,
                trade_count=0,
                symbols=symbols,
                llm_provider=llm_provider,
                llm_model=llm_model,
            )

        enriched = equity_frame.with_columns(
            [
                pl.col("equity").cum_max().alias("rolling_peak"),
                pl.col("equity").pct_change().alias("returns"),
            ]
        ).with_columns(((pl.col("equity") / pl.col("rolling_peak")) - 1.0).alias("drawdown"))
        returns = enriched["returns"].drop_nulls()

        sharpe = 0.0
        if len(returns) > 1:
            std = float(returns.std() or 0.0)
            mean = float(returns.mean() or 0.0)
            if std > 0:
                sharpe = mean / std * math.sqrt(252.0)

        final_equity = float(enriched["equity"][-1])
        total_return_pct = ((final_equity / self.initial_cash) - 1.0) * 100.0
        max_drawdown_pct = abs(float(enriched["drawdown"].min() or 0.0)) * 100.0

        return BacktestSummary(
            final_equity=final_equity,
            total_return_pct=total_return_pct,
            max_drawdown_pct=max_drawdown_pct,
            sharpe_ratio=sharpe,
            trade_count=len(self.trade_log),
            symbols=symbols,
            llm_provider=llm_provider,
            llm_model=llm_model,
        )
