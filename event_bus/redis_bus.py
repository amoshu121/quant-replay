from __future__ import annotations

import asyncio
import json
from collections import deque

from core.events import Event

from .base import BaseMessageBus
from .config import RedisBusConfig
from .serialization import deserialize_event, serialize_event


class RedisMessageBus(BaseMessageBus):
    def __init__(self, config: RedisBusConfig):
        self.config = config
        self._redis = None
        self._pending_ids: deque[str] = deque()
        self._approx_size = 0
        self._ack_tasks: set[asyncio.Task] = set()

    async def start(self) -> None:
        if self._redis is not None:
            return
        from redis.asyncio import Redis
        from redis.exceptions import ResponseError

        self._redis = Redis.from_url(self.config.url, decode_responses=True)
        try:
            await self._redis.xgroup_create(
                name=self.config.stream_name,
                groupname=self.config.consumer_group,
                id="$",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def put(self, event: Event) -> None:
        await self.start()
        payload = json.dumps(serialize_event(event))
        await self._redis.xadd(
            self.config.stream_name,
            {"event": payload},
            maxlen=self.config.maxlen,
            approximate=True,
        )
        self._approx_size += 1

    async def get(self) -> Event:
        await self.start()
        while True:
            response = await self._redis.xreadgroup(
                groupname=self.config.consumer_group,
                consumername=self.config.consumer_name,
                streams={self.config.stream_name: ">"},
                count=1,
                block=self.config.block_ms,
            )
            if not response:
                await asyncio.sleep(0.05)
                continue
            _, entries = response[0]
            entry_id, fields = entries[0]
            self._pending_ids.append(entry_id)
            return deserialize_event(json.loads(fields["event"]))

    def task_done(self) -> None:
        if not self._pending_ids or self._redis is None:
            return
        entry_id = self._pending_ids.popleft()
        self._approx_size = max(self._approx_size - 1, 0)
        task = asyncio.create_task(self._ack(entry_id))
        self._ack_tasks.add(task)
        task.add_done_callback(self._ack_tasks.discard)

    async def _ack(self, entry_id: str) -> None:
        await self._redis.xack(self.config.stream_name, self.config.consumer_group, entry_id)
        await self._redis.xdel(self.config.stream_name, entry_id)

    def empty(self) -> bool:
        return self._approx_size <= 0 and not self._pending_ids

    def qsize(self) -> int:
        return max(self._approx_size, 0)

    async def aclose(self) -> None:
        if self._ack_tasks:
            await asyncio.gather(*list(self._ack_tasks), return_exceptions=True)
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
