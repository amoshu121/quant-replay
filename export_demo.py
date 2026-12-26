"""Rebuild the public demo using only synthetic prices and headlines."""
import asyncio
import json
from pathlib import Path

from core.backtest import run_backtest
from core.config import BacktestConfig


async def main() -> None:
    runs = []
    for weight in (0, .25, .45, .75, 1):
        config = BacktestConfig()
        config.market.source = config.news.source = "synthetic"
        config.llm.provider = "rule_based"
        config.strategy.tech_weight = 1 - weight
        config.strategy.sentiment_weight = weight
        config.output_dir = f"artifacts/demo-{weight}"
        result = await run_backtest(config)
        runs.append({
            "weight": weight,
            "summary": result["summary"].model_dump(mode="json"),
            "trades": result["trades"].to_dicts(),
            "equity": result["equity_curve"].to_dicts(),
        })
    path = Path(__file__).parent / "docs" / "runs.json"
    path.write_text(json.dumps(runs, default=str, separators=(",", ":"), allow_nan=False),
                    encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
