# Ava — Event Bus (Design Spec)

> Design specification. For implementation deep-dive see `docs/event-bus.md`.
> Last updated: Session 6, 2026-06-04.

---

## Role

The Event Bus is the distribution and storage layer that sits between Senses and the Intent Router. All external events arrive here first. The Event Bus holds them, distributes them to subscribers, and archives them. It does not act on them.

**What the Event Bus owns:**
- Event creation and storage
- Push distribution to all registered subscribers
- TTL enforcement and priority escalation
- Event history and archival
- The OCR persistent state record

**What the Event Bus does not own:**
- Priority decisions — the `priority` field on all incoming events is always empty. The Intent Router calculates effective priority internally.
- Routing or filtering
- Speech or user attention

**Two things bypass this layer entirely:**
- User voice — goes direct to the Voice layer
- Senses internals — only Senses' final output events arrive here

---

## Event Lifecycle

```
Created → Pending → Consumed by Intent Router → Archived
```

Events are immutable after creation. The Intent Router calculates an effective priority internally when processing each event — it does not rewrite the event. The Event Bus archive always retains the original Senses confidence score and empty priority field.

**Events are replayable.** Every event carries a state: Pending, Consumed, or Archived. If the user was away when an event fired, Ava can later say "while you were gone, the research finished."

---

## Push Model

The Event Bus pushes to all registered subscribers immediately on event creation. The Intent Router does not poll.

```python
import asyncio
import time
from typing import Callable, Dict

class EventBus:
    def __init__(self):
        self._subscribers: Dict[str, Callable] = {}
        self._queue: list = []
        self._archive: list = []
        self._ocr_state: dict = {}           # persistent OCR record, separate from queue

    def subscribe(self, name: str, callback: Callable):
        """Called once at startup by each subscriber."""
        self._subscribers[name] = callback

    async def publish(self, event: dict):
        """
        Create event → set state=pending → notify all subscribers immediately.
        Priority field must be empty on arrival. Reject if not.
        """
        assert event.get("priority") == "", "Senses must not assign priority."
        event["state"] = "pending"
        event["timestamp"] = time.time()
        self._queue.append(event)

        for name, callback in self._subscribers.items():
            asyncio.create_task(callback(event))

    def consume(self, event_id: str):
        """Intent Router calls this after routing decision is made."""
        # move from queue to archive, set state=consumed

    async def run_ttl_loop(self):
        """Background loop. Runs every 60 seconds."""
        while True:
            await asyncio.sleep(60)
            now = time.time()
            for event in list(self._queue):
                age_minutes = (now - event["timestamp"]) / 60
                effective_priority = event.get("_effective_priority", "")

                if effective_priority in ("P3", "P4"):
                    if age_minutes >= 20:
                        self._discard(event)

                elif effective_priority in ("P0", "P1", "P2"):
                    escalations = int(age_minutes // 30)
                    if escalations > 0:
                        self._escalate(event, escalations)
```

`_effective_priority` is a temporary field written by the Intent Router to the in-memory event object during processing. It is not part of the published event schema and is stripped before archival — the archive retains the original empty priority field. The Intent Router writes it so the TTL loop can read it for queue management without re-running the full routing calculation.

---

## Subscriber Registration

```python
# At startup:
event_bus.subscribe("intent_router", intent_router.on_event)    # primary consumer
event_bus.subscribe("memory_writer", memory_writer.on_event)    # read-only
event_bus.subscribe("notification_feed", feed.on_event)         # read-only
```

Each subscriber receives every event. The Intent Router is the only subscriber that drives action. Others are read-only consumers. Adding a new subscriber is a single `subscribe(...)` call — no architectural change needed.

---

## Event Schema

All events share a common schema. The `priority` field is always empty on arrival.

```json
{
  "type": "screen_observation",
  "source": "senses.vision",
  "priority": "",
  "summary": "Boss enemy spawned bottom lane",
  "confidence": 87,
  "trigger_task": "watching_game",
  "task_id": "abc123",
  "timestamp": 1234567890,
  "state": "pending"
}
```

**Event types:**

| Type | Source |
|------|--------|
| `screen_observation` | Senses vision pipeline |
| `audio_transcription` | Senses audio pipeline |
| `scene_change` | Senses pixel diff upper threshold |
| `system_notification` | OS notification layer |
| `orchestrator_completion` | Orchestrator (task done or failed) |
| `orchestrator_milestone` | Orchestrator (long-running task progress update) |
| `cron_trigger` | Scheduled task fired |
| `routing_memory_stale` | System startup / session reconnect validation |

---

## OCR Persistent State

OCR output is not a queued event. It is a persistent state record with a stable ID that is updated in place on every OCR trigger.

```json
{
  "type": "screen_text_state",
  "id": "ocr_persistent",
  "source": "senses.ocr",
  "content": "full text content of screen at this moment",
  "timestamp": 1234567890,
  "state": "current"
}
```

The Intent Router reads this record as current state when a routing decision requires screen text awareness. It does not route on OCR changes.

---

## TTL and Escalation Rules

| Priority | Behaviour |
|----------|-----------|
| P3, P4 | Discarded after 20 minutes in queue |
| P2 | Escalates to P1 after 30 minutes. Does not escalate further. |
| P1 | Escalates to P0 only if the event is from a source that was already P1 on creation (i.e. user explicitly requested notification). Non-emergency events never reach P0 via escalation. |
| P0 | Only assigned by the Intent Router for genuine emergencies. Never reached via escalation from lower levels. |

The escalation ceiling exists because P0 means "interrupt anything." A "download finished" notification should never become an emergency regardless of how long it sits in the queue. P0 is reserved for events the system or user has explicitly classified as emergencies — not for stale low-priority events.

All TTL values configurable. Users can view the live event queue in the interface.

---

## Supporting Stores

Three stores sit alongside the Event Bus. They are separate concerns and are not part of the event queue.

### State Store
What is true right now. Current facts about the environment — not history, only present state.

```json
{
  "user_speaking": false,
  "ava_speaking": true,
  "active_window": "League of Legends",
  "current_task": "watching_game",
  "user_idle": false,
  "last_interrupted_at": 1234567880
}
```

Updated by: Voice layer (`user_speaking`, `ava_speaking`, `last_interrupted_at`), Senses system state thread (everything else). Read by the Intent Router when making routing decisions.

### Task Registry
What Ava is currently responsible for.

```json
{
  "task_id": "abc123",
  "task_name": "Watch League game for important events",
  "status": "active",
  "started": 1234567800
}
```

When an event arrives, the Intent Router cross-references the Task Registry. If the event belongs to an active task, its effective priority is elevated.

### Routing Memory
What should influence future routing decisions. Persistent attention state — not conversational memory, not long-term memory.

```json
{
  "watching_game": true,
  "interrupt_for_boss_spawns": true,
  "interrupt_for_team_fights": false,
  "preferred_notification_style": "voice",
  "awaiting_clarification": false
}
```

Set conversationally. Persists across the session. Validated on startup and reconnect against current system state (see Intent Router spec).
