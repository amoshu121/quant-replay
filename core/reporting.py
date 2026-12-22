from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import polars as pl

from .models import BacktestSummary


def render_summary(summary: BacktestSummary) -> str:
    return (
        "Event-Driven LLM Quant Engine Backtest\n"
        f"symbols         : {', '.join(summary.symbols)}\n"
        f"llm             : {summary.llm_provider} / {summary.llm_model}\n"
        f"final equity    : {summary.final_equity:,.2f}\n"
        f"total return    : {summary.total_return_pct:.2f}%\n"
        f"max drawdown    : {summary.max_drawdown_pct:.2f}%\n"
        f"sharpe ratio    : {summary.sharpe_ratio:.3f}\n"
        f"trade count     : {summary.trade_count}"
    )


def save_artifacts(
    output_dir: str,
    summary: BacktestSummary,
    equity_curve: pl.DataFrame,
    trades: pl.DataFrame,
    config_snapshot: dict[str, Any] | None = None,
    run_metadata: dict[str, Any] | None = None,
) -> None:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    equity_curve.write_csv(output_path / "equity_curve.csv")
    trades.write_csv(output_path / "trades.csv")
    (output_path / "summary.json").write_text(
        json.dumps(summary.model_dump(mode="json"), indent=2),
        encoding="utf-8",
    )
    if config_snapshot is not None:
        (output_path / "config.json").write_text(
            json.dumps(config_snapshot, indent=2),
            encoding="utf-8",
        )
    if run_metadata is not None:
        (output_path / "run_meta.json").write_text(
            json.dumps(run_metadata, indent=2),
            encoding="utf-8",
        )
