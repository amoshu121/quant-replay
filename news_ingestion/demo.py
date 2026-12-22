from __future__ import annotations

import json

from .facade import build_news_facade
from .models import NewsQuery
from .providers.alpha_vantage import AlphaVantageNewsProvider
from .providers.nasdaq_rss import NasdaqRSSProvider

NASDAQ_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Nasdaq Market Activity</title>
    <item>
      <title>Apple guidance beats expectations as services revenue rises</title>
      <description>Management raised guidance and analysts pointed to stronger margin expansion.</description>
      <link>https://example.com/apple-guidance</link>
      <pubDate>Mon, 15 Apr 2024 13:30:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""

ALPHA_VANTAGE_SAMPLE = {
    "feed": [
        {
            "title": "NVIDIA signs major AI infrastructure partnership",
            "summary": "The company announced a new enterprise contract with upside to demand expectations.",
            "time_published": "20240415T153000",
            "source": "Alpha Vantage",
            "url": "https://example.com/nvda-deal",
            "ticker_sentiment": [{"ticker": "NVDA"}],
            "topics": [{"topic": "technology"}],
        }
    ]
}


def main() -> None:
    query = NewsQuery(symbols=["AAPL", "NVDA"], limit=10)

    nasdaq_items = NasdaqRSSProvider().parse_feed_text(
        NASDAQ_SAMPLE,
        query,
        requested_symbol="AAPL",
        feed_name="demo",
    )
    alpha_items = AlphaVantageNewsProvider(api_key="demo").parse_payload(ALPHA_VANTAGE_SAMPLE, query)
    facade = build_news_facade({"providers": ["nasdaq_rss"]})

    print("nasdaq_items:", len(nasdaq_items))
    print("alpha_items:", len(alpha_items))
    print("facade_provider_count:", len(facade.providers))
    print("sample_payload:", json.dumps(alpha_items[0].to_engine_payload(), default=str, indent=2))


if __name__ == "__main__":
    main()

