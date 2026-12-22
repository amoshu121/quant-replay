from __future__ import annotations

import asyncio
import json
from collections import deque

from core.events import Event

from .base import BaseMessageBus
from .config import RabbitMQBusConfig
from .serialization import deserialize_event, serialize_event


class RabbitMQMessageBus(BaseMessageBus):
    def __init__(self, config: RabbitMQBusConfig):
        self.config = config
        self._connection = None
        self._channel = None
        self._queue = None
        self._consumer_tag = None
        self._local_buffer: asyncio.Queue = asyncio.Queue()
        self._pending_messages: deque[object] = deque()
        self._approx_size = 0
        self._ack_tasks: set[asyncio.Task] = set()

    async def start(self) -> None:
        if self._connection is not None:
            return
        import aio_pika

        self._connection = await aio_pika.connect_robust(self.config.url)
        self._channel = await self._connection.channel()
        await self._channel.set_qos(prefetch_count=self.config.prefetch_count)
        self._queue = await self._channel.declare_queue(
            self.config.queue_name,
            durable=self.config.durable,
        )
        self._consumer_tag = await self._queue.consume(self._on_message, no_ack=False)

    async def _on_message(self, message) -> None:
        await self._local_buffer.put(message)

    async def put(self, event: Event) -> None:
        await self.start()
        import aio_pika

        payload = json.dumps(serialize_event(event)).encode("utf-8")
        message = aio_pika.Message(
            body=payload,
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT if self.config.durable else aio_pika.DeliveryMode.NOT_PERSISTENT,
        )
        await self._channel.default_exchange.publish(message, routing_key=self.config.queue_name)
        self._approx_size += 1

    async def get(self) -> Event:
        await self.start()
        message = await self._local_buffer.get()
        self._pending_messages.append(message)
        return deserialize_event(json.loads(message.body.decode("utf-8")))

    def task_done(self) -> None:
        if not self._pending_messages:
            return
        message = self._pending_messages.popleft()
        self._approx_size = max(self._approx_size - 1, 0)
        task = asyncio.create_task(message.ack())
        self._ack_tasks.add(task)
        task.add_done_callback(self._ack_tasks.discard)

    def empty(self) -> bool:
        return self._local_buffer.empty() and not self._pending_messages and self._approx_size <= 0

    def qsize(self) -> int:
        return max(self._approx_size, 0)

    async def aclose(self) -> None:
        if self._ack_tasks:
            await asyncio.gather(*list(self._ack_tasks), return_exceptions=True)
        if self._queue is not None and self._consumer_tag is not None:
            await self._queue.cancel(self._consumer_tag)
        if self._channel is not None:
            await self._channel.close()
        if self._connection is not None:
            await self._connection.close()
        self._connection = None
        self._channel = None
        self._queue = None
        self._consumer_tag = None
