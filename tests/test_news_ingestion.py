from __future__ import annotations

import os
import unittest
from datetime import datetime
from unittest.mock import patch

from news_ingestion import NewsItem, build_news_facade
from news_ingestion.models import NewsQuery
from news_ingestion.providers.nasdaq_rss import NasdaqRSSProvider


NASDAQ_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Nasdaq Feed</title>
    <item>
      <title>Apple beats estimates on stronger services demand</title>
      <description>Management raised guidance and margin commentary improved.</description>
      <link>https://example.com/apple</link>
      <pubDate>Mon, 15 Apr 2024 13:30:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


class NewsIngestionTests(unittest.TestCase):
    def test_news_item_to_engine_payload(self) -> None:
        item = NewsItem(
            timestamp=datetime(2024, 4, 15, 13, 30),
            source="demo",
            symbols=["AAPL", "NVDA"],
            content="AAPL and NVDA rally on AI demand.",
            metadata={"foo": "bar"},
        )

        payload = item.to_engine_payload()
        self.assertEqual(payload["symbols"], "AAPL,NVDA")
        self.assertEqual(payload["metadata"]["foo"], "bar")

    def test_build_news_facade_uses_env_fallback_for_alpha_vantage(self) -> None:
        with patch.dict(os.environ, {"ALPHA_VANTAGE_API_KEY": "env-demo"}, clear=False):
            facade = build_news_facade({"providers": ["alpha_vantage"]})
        self.assertEqual(len(facade.providers), 1)
        self.assertEqual(facade.providers[0].provider_name, "alpha_vantage")

    def test_nasdaq_provider_parses_feed_text(self) -> None:
        provider = NasdaqRSSProvider()
        items = provider.parse_feed_text(
            NASDAQ_SAMPLE,
            NewsQuery(symbols=["AAPL"], limit=5),
            requested_symbol="AAPL",
            feed_name="unit-test",
        )

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].source, "Nasdaq Feed")
        self.assertEqual(items[0].symbols, ["AAPL"])
        self.assertIn("guidance", items[0].content.lower())


if __name__ == "__main__":
    unittest.main()

