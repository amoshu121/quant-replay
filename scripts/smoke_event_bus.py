from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.events import NewsEvent
from event_bus import MessageBusConfig, create_message_bus


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Smoke test the configured event bus backend.")
    parser.add_argument("--backend", choices=["memory", "redis", "rabbitmq"], default="memory")
    parser.add_argument("--redis-url", default="redis://localhost:6379/0")
    parser.add_argument("--redis-stream", default="llm_quant_events_smoke")
    parser.add_argument("--redis-group", default="llm_quant_engine_smoke")
    parser.add_argument("--redis-consumer", default="smoke_worker")
    parser.add_argument("--rabbitmq-url", default="amqp://guest:guest@localhost/")
    parser.add_argument("--rabbitmq-queue", default="llm_quant_events_smoke")
    return parser


async def run_smoke(args: argparse.Namespace) -> None:
    config = MessageBusConfig()
    config.backend = args.backend
    config.redis.url = args.redis_url
    config.redis.stream_name = args.redis_stream
    config.redis.consumer_group = args.redis_group
    config.redis.consumer_name = args.redis_consumer
    config.rabbitmq.url = args.rabbitmq_url
    config.rabbitmq.queue_name = args.rabbitmq_queue

    bus = create_message_bus(config)
    await bus.start()
    try:
        event = NewsEvent(
            source="smoke",
            timestamp=datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0),
            content="AAPL rises after a successful smoke test roundtrip.",
            symbols=["AAPL"],
            metadata={"backend": args.backend},
        )
        await bus.put(event)
        received = await asyncio.wait_for(bus.get(), timeout=10)
        print(f"backend={args.backend}")
        print(f"event_type={type(received).__name__}")
        print(f"symbols={received.symbols}")
        print(f"content={received.content}")
        bus.task_done()
    finally:
        await bus.aclose()


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        asyncio.run(run_smoke(args))
    except Exception as exc:  # pragma: no cover - CLI convenience
        print(f"smoke failed for backend={args.backend}: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
