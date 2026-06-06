import json
import os
from datetime import datetime
from typing import Any, Optional

from .interfaces import IStateStore
from .types import StateStoreSnapshot

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class StateStore(IStateStore):
    """
    Stores what is true *right now*.

    Answers: "What is the current state of the world?"
    Not history. Not tasks. Not routing config. Just facts.

    Examples:
        user_state       = "silent"
        assistant_state  = "waiting"
        current_window   = "Chrome"
    """

    def __init__(self, persist_path: Optional[str] = None):
        os.makedirs(DATA_DIR, exist_ok=True)
        self._path = persist_path or os.path.join(DATA_DIR, "state.json")
        self._state: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        if os.path.exists(self._path):
            try:
                with open(self._path) as f:
                    self._state = json.load(f)
            except Exception:
                self._state = {}

    def _save(self) -> None:
        with open(self._path, "w") as f:
            json.dump(self._state, f, indent=2)

    def get(self, key: str, default: Any = None) -> Any:
        return self._state.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._state[key] = value
        self._save()

    def snapshot(self) -> StateStoreSnapshot:
        return StateStoreSnapshot(data=dict(self._state))
