from __future__ import annotations

import asyncio

from core.events import Event

from .base import BaseMessageBus


class InMemoryMessageBus(BaseMessageBus):
    def __init__(self, maxsize: int = 0):
        self._queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=maxsize)

    async def put(self, event: Event) -> None:
        await self._queue.put(event)

    async def get(self) -> Event:
        return await self._queue.get()

    def task_done(self) -> None:
        self._queue.task_done()

    def empty(self) -> bool:
        return self._queue.empty()

    def qsize(self) -> int:
        return self._queue.qsize()

