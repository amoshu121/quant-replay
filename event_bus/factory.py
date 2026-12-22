from __future__ import annotations

from typing import Any

from .base import BaseMessageBus
from .config import MessageBusConfig
from .memory import InMemoryMessageBus
from .rabbitmq_bus import RabbitMQMessageBus
from .redis_bus import RedisMessageBus


def create_message_bus(config: MessageBusConfig | dict[str, Any] | None = None) -> BaseMessageBus:
    settings = config if isinstance(config, MessageBusConfig) else MessageBusConfig.model_validate(config or {})
    if settings.backend == "redis":
        return RedisMessageBus(settings.redis)
    if settings.backend == "rabbitmq":
        return RabbitMQMessageBus(settings.rabbitmq)
    return InMemoryMessageBus(maxsize=settings.memory.maxsize)

