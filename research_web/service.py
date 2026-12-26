from __future__ import annotations

from core.snapshots import public_config

from datetime import datetime
import json
from pathlib import Path
from typing import Any

import polars as pl

from core.backtest import run_backtest
from core.config import BacktestConfig

from .schemas import RunBacktestRequest

WEB_RUNS_DIR = Path("artifacts") / "web_runs"


def _parse_symbols(value: str) -> list[str]:
    return [symbol.strip().upper() for symbol in value.split(",") if symbol.strip()]


def _parse_csv_like(value: str, *, lower: bool = False) -> list[str]:
    items = [item.strip() for item in value.replace("|", ",").split(",") if item.strip()]
    if lower:
        items = [item.lower() for item in items]
    return items


def _serialize_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _serialize_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: _serialize_value(val) for key, val in row.items()} for row in rows]


def build_config(payload: RunBacktestRequest) -> BacktestConfig:
    config = BacktestConfig()
    config.market.symbols = _parse_symbols(payload.symbols) or ["AAPL"]
    config.market.source = payload.market_source
    config.market.bar_count = payload.bar_count
    config.news.source = payload.news_source
    config.news.live_topics = _parse_csv_like(payload.live_topics)
    config.news.live_limit = payload.live_limit
    config.news.align_live_to_market_range = payload.align_live_to_market_range
    config.news.ingestion.providers = _parse_csv_like(payload.news_providers, lower=True) or ["nasdaq_rss"]
    if payload.alpha_vantage_api_key.strip():
        config.news.ingestion.alpha_vantage_api_key = payload.alpha_vantage_api_key.strip()
    config.llm.provider = payload.provider
    config.event_bus.backend = payload.bus
    config.strategy.tech_weight = payload.tech_weight
    config.strategy.sentiment_weight = payload.sentiment_weight
    config.strategy.entry_threshold = payload.entry_threshold
    config.strategy.exit_threshold = payload.exit_threshold
    config.strategy.order_size = payload.order_size
    config.broker.commission_bps = payload.commission_bps
    config.broker.slippage_bps = payload.slippage_bps
    config.portfolio.initial_cash = payload.initial_cash

    if payload.llm_model.strip():
        config.llm.model = payload.llm_model.strip()
    if payload.market_csv_path.strip():
        config.market.csv_path = payload.market_csv_path.strip()
    if payload.news_csv_path.strip():
        config.news.csv_path = payload.news_csv_path.strip()
    if payload.market_source == "csv" and not config.market.csv_path:
        raise ValueError("market_source=csv requires market_csv_path")
    if payload.news_source == "csv" and not config.news.csv_path:
        raise ValueError("news_source=csv requires news_csv_path")
    if payload.news_source == "live" and not config.news.ingestion.providers:
        raise ValueError("news_source=live requires at least one news provider")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    if any(not symbol.replace(".", "").replace("-", "").replace("^", "").isalnum() for symbol in config.market.symbols):
        raise ValueError("Invalid ticker symbol")
    joined_symbols = "-".join(config.market.symbols[:3]).lower()
    config.output_dir = str(WEB_RUNS_DIR / f"{timestamp}_{joined_symbols}")
    return config


async def run_backtest_for_web(payload: RunBacktestRequest) -> dict[str, Any]:
    config = build_config(payload)
    results = await run_backtest(config)

    return {
        "summary": results["summary"].model_dump(mode="json"),
        "config": public_config(config.model_dump(mode="json")),
        "equity_curve": _serialize_rows(results["equity_curve"].to_dicts()),
        "trades": _serialize_rows(results["trades"].to_dicts()),
        "news_count": int(results["news_data"].height),
        "market_rows": int(results["market_data"].height),
        "output_dir": config.output_dir,
    }


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_csv_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    frame = pl.read_csv(path, try_parse_dates=True)
    return _serialize_rows(frame.to_dicts())


def list_run_history(limit: int = 12) -> list[dict[str, Any]]:
    if not WEB_RUNS_DIR.exists():
        return []

    history: list[dict[str, Any]] = []
    for run_dir in sorted((path for path in WEB_RUNS_DIR.iterdir() if path.is_dir()), reverse=True):
        summary_path = run_dir / "summary.json"
        if not summary_path.exists():
            continue
        try:
            summary = _read_json(summary_path)
        except json.JSONDecodeError:
            continue

        history.append(
            {
                "run_id": run_dir.name,
                "output_dir": str(run_dir),
                "summary": summary,
            }
        )
        if len(history) >= limit:
            break
    return history


def load_run_detail(run_id: str) -> dict[str, Any]:
    safe_run_id = run_id.replace("/", "").replace("\\", "").strip()
    if safe_run_id in {"", ".", ".."} or safe_run_id != run_id or ":" in run_id:
        raise ValueError("run_id is required")

    run_dir = WEB_RUNS_DIR / safe_run_id
    if run_dir.resolve().parent != WEB_RUNS_DIR.resolve() or not run_dir.is_dir():
        raise FileNotFoundError(f"Unknown run_id: {run_id}")

    summary = _read_json(run_dir / "summary.json")
    config_snapshot = _read_json(run_dir / "config.json") if (run_dir / "config.json").exists() else {}
    run_meta = _read_json(run_dir / "run_meta.json") if (run_dir / "run_meta.json").exists() else {}
    equity_curve = _read_csv_records(run_dir / "equity_curve.csv")
    trades = _read_csv_records(run_dir / "trades.csv")

    return {
        "run_id": safe_run_id,
        "output_dir": str(run_dir),
        "summary": summary,
        "config": public_config(config_snapshot),
        "equity_curve": equity_curve,
        "trades": trades,
        "market_rows": int(run_meta.get("market_rows", len(equity_curve))),
        "news_count": int(run_meta.get("news_count", 0)),
    }
