from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class MemoryBusConfig(BaseModel):
    maxsize: int = 0


class RedisBusConfig(BaseModel):
    url: str = "redis://localhost:6379/0"
    stream_name: str = "llm_quant_events"
    consumer_group: str = "llm_quant_engine"
    consumer_name: str = "backtest_worker"
    block_ms: int = 1500
    maxlen: int = 10000
    claim_stale_after_ms: int = 30000


class RabbitMQBusConfig(BaseModel):
    url: str = "amqp://guest:guest@localhost/"
    queue_name: str = "llm_quant_events"
    durable: bool = True
    prefetch_count: int = 32


class MessageBusConfig(BaseModel):
    backend: Literal["memory", "redis", "rabbitmq"] = "memory"
    memory: MemoryBusConfig = Field(default_factory=MemoryBusConfig)
    redis: RedisBusConfig = Field(default_factory=RedisBusConfig)
    rabbitmq: RabbitMQBusConfig = Field(default_factory=RabbitMQBusConfig)

