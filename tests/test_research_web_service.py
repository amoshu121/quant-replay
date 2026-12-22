from __future__ import annotations

import json
import unittest
from pathlib import Path
import shutil

from research_web.schemas import RunBacktestRequest
from research_web import service


class ResearchWebServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace_tmp = Path("artifacts") / "test_tmp_web_service"
        if self.workspace_tmp.exists():
            shutil.rmtree(self.workspace_tmp, ignore_errors=True)
        self.workspace_tmp.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace_tmp, ignore_errors=True)

    def test_build_config_maps_live_news_and_bus_options(self) -> None:
        payload = RunBacktestRequest(
            symbols="aapl,nvda",
            bus="redis",
            news_source="live",
            live_topics="earnings,technology",
            news_providers="nasdaq_rss,alpha_vantage",
            alpha_vantage_api_key="secret",
            live_limit=40,
            align_live_to_market_range=True,
        )

        config = service.build_config(payload)
        self.assertEqual(config.market.symbols, ["AAPL", "NVDA"])
        self.assertEqual(config.event_bus.backend, "redis")
        self.assertEqual(config.news.source, "live")
        self.assertEqual(config.news.live_topics, ["earnings", "technology"])
        self.assertEqual(config.news.ingestion.providers, ["nasdaq_rss", "alpha_vantage"])
        self.assertEqual(config.news.ingestion.alpha_vantage_api_key, "secret")
        self.assertTrue(config.news.align_live_to_market_range)

    def test_history_listing_and_detail_loading(self) -> None:
        run_root = self.workspace_tmp
        run_dir = run_root / "20260421_120000_aapl"
        run_dir.mkdir(parents=True)

        (run_dir / "summary.json").write_text(
            json.dumps(
                {
                    "final_equity": 101000.0,
                    "total_return_pct": 1.0,
                    "max_drawdown_pct": 0.5,
                    "sharpe_ratio": 1.2,
                    "trade_count": 3,
                    "symbols": ["AAPL"],
                    "llm_provider": "rule_based",
                    "llm_model": "demo",
                }
            ),
            encoding="utf-8",
        )
        (run_dir / "config.json").write_text(
            json.dumps({"market": {"source": "synthetic", "symbols": ["AAPL"]}, "event_bus": {"backend": "memory"}}),
            encoding="utf-8",
        )
        (run_dir / "run_meta.json").write_text(
            json.dumps({"market_rows": 100, "news_count": 5}),
            encoding="utf-8",
        )
        (run_dir / "equity_curve.csv").write_text("timestamp,equity,cash,gross_exposure\n2024-01-02,100000,100000,0\n", encoding="utf-8")
        (run_dir / "trades.csv").write_text("timestamp,symbol,direction,quantity,execution_price,commission,cash_after,position_after,fused_score\n", encoding="utf-8")

        original_root = service.WEB_RUNS_DIR
        service.WEB_RUNS_DIR = run_root
        try:
            history = service.list_run_history(limit=5)
            detail = service.load_run_detail("20260421_120000_aapl")
        finally:
            service.WEB_RUNS_DIR = original_root

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["run_id"], "20260421_120000_aapl")
        self.assertEqual(detail["market_rows"], 100)
        self.assertEqual(detail["news_count"], 5)
        self.assertEqual(detail["config"]["event_bus"]["backend"], "memory")


if __name__ == "__main__":
    unittest.main()
