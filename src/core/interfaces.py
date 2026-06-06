from abc import ABC, abstractmethod
from typing import Any, Callable, Optional

from .types import (
    Event, EventSource, EventPriority, EventState,
    RouterInput, RouterAction,
    Task, TaskStatus,
    RoutingMemoryEntry,
    StateStoreSnapshot,
)


class IEventBus(ABC):
    @abstractmethod
    def publish(self, event: Event) -> str: ...

    @abstractmethod
    def subscribe(
        self,
        source: Optional[EventSource],
        callback: Callable[[Event], None],
    ) -> str: ...

    @abstractmethod
    def unsubscribe(self, subscription_id: str) -> None: ...

    @abstractmethod
    def mark_consumed(self, event_id: str) -> None: ...

    @abstractmethod
    def archive(self, event_id: str) -> None: ...

    @abstractmethod
    def get_pending(self) -> list[Event]: ...

    @abstractmethod
    def get_history(
        self,
        source:   Optional[EventSource]   = None,
        priority: Optional[EventPriority] = None,
        state:    Optional[EventState]    = None,
    ) -> list[Event]: ...


class IStateStore(ABC):
    @abstractmethod
    def get(self, key: str, default: Any = None) -> Any: ...

    @abstractmethod
    def set(self, key: str, value: Any) -> None: ...

    @abstractmethod
    def snapshot(self) -> StateStoreSnapshot: ...


class ITaskRegistry(ABC):
    @abstractmethod
    def register(self, task_name: str) -> Task: ...

    @abstractmethod
    def update(self, task_id: str, status: TaskStatus, error: Optional[str] = None) -> None: ...

    @abstractmethod
    def complete(self, task_id: str, result_event_id: Optional[str] = None) -> None: ...

    @abstractmethod
    def fail(self, task_id: str, error: str) -> None: ...

    @abstractmethod
    def get_active(self) -> list[Task]: ...

    @abstractmethod
    def get_all(self) -> list[Task]: ...

    @abstractmethod
    def get(self, task_id: str) -> Optional[Task]: ...


class IRoutingMemory(ABC):
    @abstractmethod
    def get(self, key: str, default: Any = None) -> Any: ...

    @abstractmethod
    def set(self, key: str, value: Any) -> None: ...

    @abstractmethod
    def clear(self, key: str) -> None: ...

    @abstractmethod
    def all(self) -> dict[str, Any]: ...


class IIntentRouter(ABC):
    @abstractmethod
    def route(self, router_input: RouterInput) -> RouterAction: ...


class IMemoryStore(ABC):
    @abstractmethod
    def write(
        self,
        content:    str,
        source:     str,
        session_id: str,
        tags:       Optional[list] = None,
        pinned:     bool = False,
    ) -> str: ...

    @abstractmethod
    def retrieve(
        self,
        query:     str,
        top_k:     int   = 5,
        threshold: float = 0.75,
    ) -> list[dict]: ...

    @abstractmethod
    def retrieve_recent(self, top_k: int = 5) -> list[dict]: ...

    @abstractmethod
    def session_context(self, query: str, top_k: int = 5) -> list[dict]: ...

    @abstractmethod
    def format_context_block(self, records: list[dict]) -> str: ...

    @abstractmethod
    def pin(self, record_id: str) -> None: ...

    @abstractmethod
    def unpin(self, record_id: str) -> None: ...

    @abstractmethod
    def delete(self, record_id: str) -> None: ...

    @abstractmethod
    def edit(self, record_id: str, new_content: str) -> None: ...

    @abstractmethod
    def get(self, record_id: str) -> Optional[dict]: ...

    @abstractmethod
    def get_all(self, pinned_only: bool = False) -> list[dict]: ...

    @abstractmethod
    def search(self, text: str) -> list[dict]: ...

    @abstractmethod
    def ttl_candidates(self) -> list[dict]: ...

    @abstractmethod
    def stats(self) -> dict: ...
