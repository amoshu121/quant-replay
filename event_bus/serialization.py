from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

from core.events import Event, FillEvent, MarketEvent, NewsEvent, OrderEvent, SignalEvent

EVENT_TYPES = {
    "MarketEvent": MarketEvent,
    "NewsEvent": NewsEvent,
    "SignalEvent": SignalEvent,
    "OrderEvent": OrderEvent,
    "FillEvent": FillEvent,
}


def _serialize_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _serialize_value(val) for key, val in value.items()}
    if isinstance(value, list):
        return [_serialize_value(item) for item in value]
    return value


def _deserialize_value(key: str, value: Any) -> Any:
    if key == "timestamp" and isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    return value


def serialize_event(event: Event) -> dict[str, Any]:
    payload = asdict(event)
    return {
        "event_type": type(event).__name__,
        "payload": _serialize_value(payload),
    }


def deserialize_event(data: dict[str, Any]) -> Event:
    event_type = str(data["event_type"])
    payload = dict(data["payload"])
    event_cls = EVENT_TYPES.get(event_type)
    if event_cls is None:
        raise ValueError(f"Unsupported event type: {event_type}")

    restored = {key: _deserialize_value(key, value) for key, value in payload.items()}
    return event_cls(**restored)

