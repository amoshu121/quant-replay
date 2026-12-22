from __future__ import annotations

import asyncio
from datetime import datetime

from core.events import NewsEvent

from .config import MessageBusConfig
from .factory import create_message_bus


async def main() -> None:
    bus = create_message_bus(MessageBusConfig())
    await bus.start()
    await bus.put(
        NewsEvent(
            source="demo",
            timestamp=datetime(2024, 4, 15, 13, 30),
            content="AAPL raises guidance after stronger services demand.",
            symbols=["AAPL"],
            metadata={"demo": True},
        )
    )
    event = await bus.get()
    print(type(event).__name__, event.symbols, event.content)
    bus.task_done()
    await bus.aclose()


if __name__ == "__main__":
    asyncio.run(main())

