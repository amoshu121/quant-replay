from __future__ import annotations

import argparse
import asyncio
import logging

from core.backtest import run_backtest
from core.config import load_config
from core.reporting import render_summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Event-Driven LLM Quant Engine")
    parser.add_argument("--config", help="Path to a JSON config file", default=None)
    parser.add_argument("--provider", choices=["auto", "rule_based", "openai", "gemini"], default=None)
    parser.add_argument("--bus", choices=["memory", "redis", "rabbitmq"], default=None)
    parser.add_argument("--market-source", choices=["synthetic", "csv", "yfinance"], default=None)
    parser.add_argument("--news-source", choices=["synthetic", "csv", "live", "none"], default=None)
    parser.add_argument("--symbols", nargs="+", default=None, help="One or more tradable symbols")
    parser.add_argument("--news-providers", nargs="+", default=None, help="Live news providers such as nasdaq_rss alpha_vantage")
    parser.add_argument("--live-topics", nargs="+", default=None, help="Optional live news topics")
    parser.add_argument("--live-limit", type=int, default=None, help="Max number of live news items to fetch")
    parser.add_argument("--alpha-vantage-key", default=None, help="Optional Alpha Vantage API key for live news")
    parser.add_argument("--align-live-to-market-range", action="store_true", help="Constrain live news fetch window to market start/end")
    parser.add_argument("--redis-url", default=None, help="Redis connection URL for the redis event bus")
    parser.add_argument("--redis-stream", default=None, help="Redis stream name for the redis event bus")
    parser.add_argument("--redis-group", default=None, help="Redis consumer group for the redis event bus")
    parser.add_argument("--redis-consumer", default=None, help="Redis consumer name for the redis event bus")
    parser.add_argument("--rabbitmq-url", default=None, help="RabbitMQ connection URL for the rabbitmq event bus")
    parser.add_argument("--rabbitmq-queue", default=None, help="RabbitMQ queue name for the rabbitmq event bus")
    parser.add_argument("--output-dir", default=None, help="Where to write summary/trade artifacts")
    parser.add_argument("--log-level", default="INFO", help="Python logging level")
    return parser


async def _main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    config = load_config(args.config)
    if args.provider:
        config.llm.provider = args.provider
    if args.bus:
        config.event_bus.backend = args.bus
    if args.market_source:
        config.market.source = args.market_source
    if args.news_source:
        config.news.source = args.news_source
    if args.symbols:
        config.market.symbols = [symbol.upper() for symbol in args.symbols]
    if args.news_providers:
        config.news.ingestion.providers = [provider.strip().lower() for provider in args.news_providers if provider.strip()]
    if args.live_topics:
        config.news.live_topics = [topic.strip().lower() for topic in args.live_topics if topic.strip()]
    if args.live_limit is not None:
        config.news.live_limit = args.live_limit
    if args.alpha_vantage_key:
        config.news.ingestion.alpha_vantage_api_key = args.alpha_vantage_key
    if args.align_live_to_market_range:
        config.news.align_live_to_market_range = True
    if args.redis_url:
        config.event_bus.redis.url = args.redis_url
    if args.redis_stream:
        config.event_bus.redis.stream_name = args.redis_stream
    if args.redis_group:
        config.event_bus.redis.consumer_group = args.redis_group
    if args.redis_consumer:
        config.event_bus.redis.consumer_name = args.redis_consumer
    if args.rabbitmq_url:
        config.event_bus.rabbitmq.url = args.rabbitmq_url
    if args.rabbitmq_queue:
        config.event_bus.rabbitmq.queue_name = args.rabbitmq_queue
    if args.output_dir:
        config.output_dir = args.output_dir

    results = await run_backtest(config)
    print(render_summary(results["summary"]))
    print(f"artifacts saved : {config.output_dir}")


if __name__ == "__main__":
    asyncio.run(_main())
