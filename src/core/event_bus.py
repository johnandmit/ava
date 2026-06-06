import json
import os
import sqlite3
import uuid
from datetime import datetime
from typing import Any, Callable, Optional

from .interfaces import IEventBus
from .types import Event, EventPriority, EventSource, EventState

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class EventBus(IEventBus):
    """
    In-memory pub/sub with SQLite persistence for full event history.

    - publish()      → stores event, fans out to subscribers
    - mark_consumed() → pending → consumed
    - archive()      → consumed → archived, removed from in-memory cache
    - get_history()  → queries SQLite (includes archived events)
    - get_pending()  → in-memory only (fast path for router)

    Events are never deleted from SQLite — only archived.
    The system can reconstruct what happened at any point.
    """

    def __init__(self, db_path: Optional[str] = None):
        os.makedirs(DATA_DIR, exist_ok=True)
        self._db_path = db_path or os.path.join(DATA_DIR, "events.db")
        self._subscribers: dict[str, tuple[Optional[EventSource], Callable]] = {}
        self._events: dict[str, Event] = {}  # in-memory cache (pending + consumed only)
        self._init_db()
        self._load_active_events()

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def _init_db(self) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id          TEXT PRIMARY KEY,
                    source      TEXT NOT NULL,
                    priority    INTEGER NOT NULL,
                    payload     TEXT NOT NULL,
                    state       TEXT NOT NULL,
                    created_at  TEXT NOT NULL,
                    consumed_at TEXT,
                    archived_at TEXT
                )
            """)
            conn.commit()

    def _load_active_events(self) -> None:
        """Reload pending/consumed events on startup for replayability."""
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE state != 'archived' ORDER BY created_at ASC"
            ).fetchall()
        for row in rows:
            event = self._row_to_event(row)
            self._events[event.id] = event
        if self._events:
            print(f"[EventBus] Reloaded {len(self._events)} active event(s) from disk.")

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_event(row: tuple) -> Event:
        id_, source, priority, payload, state, created_at, consumed_at, archived_at = row
        return Event(
            id=id_,
            source=EventSource(source),
            priority=EventPriority(int(priority)),
            payload=json.loads(payload),
            state=EventState(state),
            created_at=datetime.fromisoformat(created_at),
            consumed_at=datetime.fromisoformat(consumed_at) if consumed_at else None,
            archived_at=datetime.fromisoformat(archived_at) if archived_at else None,
        )

    def _persist(self, event: Event) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO events
                    (id, source, priority, payload, state, created_at, consumed_at, archived_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.id,
                    event.source.value,
                    event.priority.value,
                    json.dumps(event.payload),
                    event.state.value,
                    event.created_at.isoformat(),
                    event.consumed_at.isoformat() if event.consumed_at else None,
                    event.archived_at.isoformat() if event.archived_at else None,
                ),
            )
            conn.commit()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def publish(self, event: Event) -> str:
        self._events[event.id] = event
        self._persist(event)

        for sub_id, (source_filter, callback) in self._subscribers.items():
            if source_filter is None or source_filter == event.source:
                try:
                    callback(event)
                except Exception as exc:
                    print(f"[EventBus] Subscriber {sub_id[:8]} error: {exc}")

        return event.id

    def subscribe(
        self,
        source: Optional[EventSource],
        callback: Callable[[Event], None],
    ) -> str:
        sub_id = str(uuid.uuid4())
        self._subscribers[sub_id] = (source, callback)
        return sub_id

    def unsubscribe(self, subscription_id: str) -> None:
        self._subscribers.pop(subscription_id, None)

    def mark_consumed(self, event_id: str) -> None:
        event = self._events.get(event_id)
        if event and event.state == EventState.PENDING:
            event.state = EventState.CONSUMED
            event.consumed_at = datetime.utcnow()
            self._persist(event)

    def archive(self, event_id: str) -> None:
        event = self._events.get(event_id)
        if event:
            event.state = EventState.ARCHIVED
            event.archived_at = datetime.utcnow()
            self._persist(event)
            del self._events[event_id]

    def get_pending(self) -> list[Event]:
        return [e for e in self._events.values() if e.state == EventState.PENDING]

    def get_history(
        self,
        source:   Optional[EventSource]   = None,
        priority: Optional[EventPriority] = None,
        state:    Optional[EventState]    = None,
    ) -> list[Event]:
        query = "SELECT * FROM events WHERE 1=1"
        params: list[Any] = []

        if source is not None:
            query += " AND source = ?"
            params.append(source.value)
        if priority is not None:
            query += " AND priority = ?"
            params.append(priority.value)
        if state is not None:
            query += " AND state = ?"
            params.append(state.value)

        query += " ORDER BY created_at DESC"

        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(query, params).fetchall()

        return [self._row_to_event(row) for row in rows]
