import unittest
from core.snapshots import public_config
from research_web.service import load_run_detail


class SnapshotTest(unittest.TestCase):
    def test_removes_connection_credentials_without_altering_input(self):
        config = {"news": {"ingestion": {"alpha_vantage_api_key": "fixture"}},
                  "event_bus": {"redis": {"url": "redis://demo:fixture@localhost:6379/0?token=fixture"}}}
        public = public_config(config)
        self.assertNotIn("fixture", str(public))
        self.assertIn("fixture", str(config))
        self.assertEqual(public["event_bus"]["redis"]["url"], "redis://localhost:6379/0")

    def test_reject_invalid_run_id(self):
        for value in (".", "..", "a/b", "x:y"):
            with self.assertRaises(ValueError):
                load_run_detail(value)
