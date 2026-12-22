from __future__ import annotations

import unittest

from main import _build_parser


class CliArgumentTests(unittest.TestCase):
    def test_parser_accepts_remote_bus_and_live_news_options(self) -> None:
        parser = _build_parser()
        args = parser.parse_args(
            [
                "--bus",
                "redis",
                "--redis-url",
                "redis://localhost:6379/0",
                "--redis-stream",
                "events_test",
                "--redis-group",
                "group_test",
                "--redis-consumer",
                "consumer_test",
                "--news-source",
                "live",
                "--news-providers",
                "nasdaq_rss",
                "alpha_vantage",
                "--live-topics",
                "earnings",
                "technology",
                "--live-limit",
                "20",
                "--align-live-to-market-range",
                "--rabbitmq-url",
                "amqp://guest:guest@localhost/",
                "--rabbitmq-queue",
                "events_test",
            ]
        )

        self.assertEqual(args.bus, "redis")
        self.assertEqual(args.redis_stream, "events_test")
        self.assertEqual(args.news_providers, ["nasdaq_rss", "alpha_vantage"])
        self.assertEqual(args.live_topics, ["earnings", "technology"])
        self.assertEqual(args.live_limit, 20)
        self.assertTrue(args.align_live_to_market_range)


if __name__ == "__main__":
    unittest.main()

