from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Awaitable, Callable

from .events import Event
from .queue import BaseMessageBus, MessageQueue

logger = logging.getLogger(__name__)


class Component:
    """Base class for event-driven engine components."""

    subscriptions: tuple[type[Event], ...] = tuple()

    async def on_event(self, event: Event, context: "EventContext") -> None:
        raise NotImplementedError

    async def aclose(self) -> None:
        """Async cleanup hook for components that own resources."""
        return None


@dataclass
class EventContext:
    publish: Callable[[Event], Awaitable[None]]
    spawn: Callable[[Awaitable[None]], asyncio.Task]


class EventEngine:
    """Single-process event dispatcher with support for background async tasks."""

    def __init__(self, message_queue: BaseMessageBus | None = None):
        self.queue = message_queue or MessageQueue()
        self.components: list[Component] = []
        self._background_tasks: set[asyncio.Task] = set()
        self._background_errors: list[BaseException] = []
        self._pending_events = 0
        self._started = False

    def register(self, component: Component) -> None:
        self.components.append(component)

    async def publish(self, event: Event) -> None:
        await self._ensure_started()
        await self.queue.put(event)
        self._pending_events += 1

    async def _ensure_started(self) -> None:
        if self._started:
            return
        await self.queue.start()
        self._started = True

    def spawn(self, awaitable: Awaitable[None]) -> asyncio.Task:
        task = asyncio.create_task(awaitable)
        self._background_tasks.add(task)
        task.add_done_callback(self._track_background_completion)
        return task

    def _track_background_completion(self, task: asyncio.Task) -> None:
        self._background_tasks.discard(task)
        try:
            task.result()
        except Exception as exc:  # pragma: no cover - surfaces during runtime, not syntax tests
            logger.exception("Background task failed", exc_info=exc)
            self._background_errors.append(exc)

    async def _dispatch(self, event: Event) -> None:
        handlers = [
            component.on_event(event, EventContext(publish=self.publish, spawn=self.spawn))
            for component in self.components
            if any(isinstance(event, event_type) for event_type in component.subscriptions)
        ]
        if not handlers:
            return

        results = await asyncio.gather(*handlers, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                raise result

    async def run_until_idle(self) -> None:
        """Drain all queued events and any background tasks created by handlers."""
        await self._ensure_started()
        await self.drain_pending(wait_for_background=True)
        await self.aclose()

    async def drain_pending(self, wait_for_background: bool = False) -> None:
        """Process queued events, optionally waiting for background tasks to finish too."""
        await self._ensure_started()
        while True:
            if self._background_errors:
                raise RuntimeError("Background task failure") from self._background_errors[0]

            if self._pending_events > 0:
                event = await self.queue.get()
                try:
                    await self._dispatch(event)
                finally:
                    self.queue.task_done()
                    self._pending_events = max(self._pending_events - 1, 0)
                continue

            if self._background_tasks:
                if not wait_for_background:
                    break
                await asyncio.wait(self._background_tasks, return_when=asyncio.FIRST_COMPLETED)
                continue

            break

    async def aclose(self) -> None:
        seen: set[int] = set()
        for component in self.components:
            if id(component) in seen:
                continue
            seen.add(id(component))
            await component.aclose()
        await self.queue.aclose()
