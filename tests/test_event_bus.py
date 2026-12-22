from __future__ import annotations

import unittest
from datetime import datetime

from core.events import FillEvent, MarketEvent, NewsEvent, OrderEvent, SignalEvent
from event_bus import InMemoryMessageBus, deserialize_event, serialize_event


class EventSerializationTests(unittest.TestCase):
    def test_roundtrip_preserves_event_types(self) -> None:
        events = [
            MarketEvent(symbol="AAPL", timestamp=datetime(2024, 1, 2), data={"close": 100.0}),
            NewsEvent(source="demo", timestamp=datetime(2024, 1, 2, 9, 30), content="AAPL up", symbols=["AAPL"]),
            SignalEvent(symbol="AAPL", timestamp=datetime(2024, 1, 2, 9, 31), direction="LONG", confidence=0.9, source="demo"),
            OrderEvent(symbol="AAPL", timestamp=datetime(2024, 1, 2, 9, 32), order_type="MKT", quantity=10.0, direction="BUY"),
            FillEvent(timestamp=datetime(2024, 1, 2, 9, 33), symbol="AAPL", exchange="SIM", quantity=10.0, direction="BUY", fill_cost=1000.0, commission=1.0),
        ]

        for event in events:
            restored = deserialize_event(serialize_event(event))
            self.assertEqual(type(restored), type(event))
            self.assertEqual(restored.timestamp, event.timestamp)


class InMemoryMessageBusTests(unittest.IsolatedAsyncioTestCase):
    async def test_put_get_task_done_roundtrip(self) -> None:
        bus = InMemoryMessageBus()
        event = NewsEvent(
            source="demo",
            timestamp=datetime(2024, 4, 15, 13, 30),
            content="AAPL raises guidance.",
            symbols=["AAPL"],
        )

        await bus.put(event)
        self.assertFalse(bus.empty())
        received = await bus.get()
        self.assertEqual(received.content, event.content)
        bus.task_done()
        self.assertEqual(bus.qsize(), 0)


if __name__ == "__main__":
    unittest.main()

