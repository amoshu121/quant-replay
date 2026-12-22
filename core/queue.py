from __future__ import annotations

from typing import Any

from event_bus import BaseMessageBus, InMemoryMessageBus, MessageBusConfig, create_message_bus


MessageQueue = InMemoryMessageBus


def build_message_queue(config: MessageBusConfig | dict[str, Any] | None = None) -> BaseMessageBus:
    """Construct the configured message bus backend."""
    return create_message_bus(config)
