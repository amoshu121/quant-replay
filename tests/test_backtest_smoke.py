from __future__ import annotations

import unittest
from pathlib import Path
import shutil

from core.backtest import run_backtest
from core.config import BacktestConfig


class BacktestSmokeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.workspace_tmp = Path("artifacts") / "test_tmp_backtest"
        if self.workspace_tmp.exists():
            shutil.rmtree(self.workspace_tmp, ignore_errors=True)
        self.workspace_tmp.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.workspace_tmp, ignore_errors=True)

    async def test_synthetic_backtest_writes_expected_artifacts(self) -> None:
        config = BacktestConfig()
        config.market.source = "synthetic"
        config.news.source = "synthetic"
        config.llm.provider = "rule_based"
        config.output_dir = str(self.workspace_tmp / "smoke_run")

        results = await run_backtest(config)
        output_dir = Path(config.output_dir)
        self.assertIn("summary", results)
        self.assertTrue((output_dir / "summary.json").exists())
        self.assertTrue((output_dir / "config.json").exists())
        self.assertTrue((output_dir / "run_meta.json").exists())


if __name__ == "__main__":
    unittest.main()
