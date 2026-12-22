from __future__ import annotations

from abc import ABC, abstractmethod

from core.events import Event


class BaseMessageBus(ABC):
    async def start(self) -> None:
        return None

    @abstractmethod
    async def put(self, event: Event) -> None:
        raise NotImplementedError

    @abstractmethod
    async def get(self) -> Event:
        raise NotImplementedError

    @abstractmethod
    def task_done(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def empty(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def qsize(self) -> int:
        raise NotImplementedError

    async def aclose(self) -> None:
        return None

