import json
import os
from datetime import datetime
from typing import Any, Optional

from .interfaces import IRoutingMemory
from .types import RoutingMemoryEntry

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class RoutingMemory(IRoutingMemory):
    """
    Persists the information that should influence future routing decisions.

    Answers: "What should change how I route the next event?"
    Not current facts (State Store). Not active tasks (Task Registry).
    Just persistent attention state that the router needs across turns.

    Examples:
        watching_game              = True
        interrupt_for_boss_spawns  = True
        awaiting_clarification     = False
        preferred_notification     = "voice"
    """

    def __init__(self, persist_path: Optional[str] = None):
        os.makedirs(DATA_DIR, exist_ok=True)
        self._path = persist_path or os.path.join(DATA_DIR, "routing_memory.json")
        self._memory: dict[str, RoutingMemoryEntry] = {}
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self._path):
            return
        try:
            with open(self._path) as f:
                data = json.load(f)
            for key, entry in data.items():
                self._memory[key] = RoutingMemoryEntry(
                    key=key,
                    value=entry["value"],
                    set_at=datetime.fromisoformat(entry["set_at"]),
                )
        except Exception:
            self._memory = {}

    def _save(self) -> None:
        data = {
            key: {"value": entry.value, "set_at": entry.set_at.isoformat()}
            for key, entry in self._memory.items()
        }
        with open(self._path, "w") as f:
            json.dump(data, f, indent=2)

    def get(self, key: str, default: Any = None) -> Any:
        entry = self._memory.get(key)
        return entry.value if entry else default

    def set(self, key: str, value: Any) -> None:
        self._memory[key] = RoutingMemoryEntry(key=key, value=value)
        self._save()

    def clear(self, key: str) -> None:
        self._memory.pop(key, None)
        self._save()

    def all(self) -> dict[str, Any]:
        return {k: v.value for k, v in self._memory.items()}
