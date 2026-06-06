# Event Bus — Deep Dive

> The nervous system. Everything flows through here.

---

## What the Event Bus Is

The Event Bus is the single communication channel between all layers of Ava.

No layer calls another layer directly. Instead:
- Layers **publish** events to the bus
- Layers **subscribe** to event types they care about
- The bus **distributes** events to all subscribers

This decoupling means:
- A Brain task running for 2 hours doesn't block Voice responses
- Vision can observe without being called
- New layers can be added without touching existing ones

---

## What the Event Bus Owns

**Only these four things:**

1. **Event creation** — accepting events published by layers
2. **Event storage** — persisting events in their lifecycle state
3. **Event distribution** — fan-out to subscribers
4. **Event history** — the immutable record of what happened

Nothing else. The bus does not:
- Make priority decisions
- Decide when to speak
- Manage user attention
- Route events to the right handler (that's the Intent Router)
- Store current state (that's the State Store)
- Track tasks (that's the Task Registry)
- Remember routing preferences (that's Routing Memory)

---

## Event Structure

```typescript
interface Event {
  // Identity
  id: string;                    // UUID, auto-generated
  type: string;                  // e.g., "user_speech", "research_complete", "boss_spawned"
  
  // Routing metadata
  source: EventSource;           // Which layer published this
  priority: Priority;            // P0–P4
  expected_duration?: Duration;  // Estimated handling time
  
  // Content
  payload: Record<string, unknown>;  // Event-specific data
  
  // Lifecycle
  state: "pending" | "consumed" | "archived";
  created_at: string;            // ISO timestamp
  consumed_at?: string;          // When router consumed it
  archived_at?: string;          // When it was archived
  
  // Traceability
  task_id?: string;              // Links to Task Registry if from an agent
  conversation_id?: string;      // Links to conversation context
}
```

---

## Event Sources

```typescript
type EventSource =
  | "user_speech"        // User spoke
  | "game"               // Game state changed
  | "research"           // Research agent produced output
  | "reminder"           // User-set reminder fired
  | "notification"       // External notification (email, Discord)
  | "screen"             // Screen observation (Vision layer)
  | "system"             // System-level event (battery, etc.)
  | "cron"               // Scheduled trigger
  | "monitoring";        // Monitoring agent output
```

---

## Event Lifecycle

Every event moves through exactly these states:

```
Published
    │
    ▼
 pending      ← Event exists, waiting for Intent Router
    │
    ▼
consumed      ← Intent Router has processed this event
    │
    ▼
archived      ← Event is retained in history
```

**Events are never deleted.** They move to `archived` when done. This is what enables Ava to reconstruct what happened while the user was away.

---

## Pub/Sub Pattern

### Publishing (any layer → Event Bus)

```typescript
event_bus.publish({
  type: "research_complete",
  source: "research",
  priority: "P2",
  payload: {
    task_id: "123",
    summary: "Found 3 main competitors...",
    full_report_path: "/tmp/research-123.md"
  }
});
```

### Subscribing (Intent Router → Event Bus)

```typescript
// The Intent Router subscribes to all events
event_bus.subscribe("*", (event) => {
  intent_router.evaluate(event);
});

// A monitoring component subscribes to specific events
event_bus.subscribe("game", (event) => {
  if (event.type === "boss_spawned") {
    // check Routing Memory...
  }
});
```

---

## Event Distribution Flow

```
Layer publishes event
        │
        ▼
Event Bus stores event (state: "pending")
        │
        ▼
Event Bus fans out to all subscribers
        │
    ┌───┼───┐
    ▼   ▼   ▼
Subscriber Subscriber Subscriber
(Router)  (Monitor)  (Logger)
        │
        ▼
Intent Router evaluates event
        │
        ▼
Event state → "consumed"
        │
(later)
        ▼
Event state → "archived"
```

---

## Event History

The Event Bus maintains a queryable history of all events.

```typescript
// Get all events from the last hour
event_bus.getHistory({
  since: new Date(Date.now() - 3600000)
});

// Get all research events
event_bus.getHistory({
  source: "research"
});

// Get all pending events (shouldn't normally have any)
event_bus.getHistory({
  state: "pending"
});

// Get events related to a specific task
event_bus.getHistory({
  task_id: "123"
});
```

This is what allows Ava to say: *"While you were away, the research finished, and you got an important message."*

---

## The "While You Were Away" Feature

When a user returns from AFK:

1. Query Event History for events that arrived while `user_state = "afk"`
2. Filter for events with state `consumed` (processed by router → queued) but not yet delivered
3. Group by source and priority
4. Generate a natural-language summary: *"While you were gone, the research finished and there's a message from Sarah."*

This is a first-class feature, not an afterthought. It's what makes Ava feel like she was watching while you were away.

---

## Retention Policy

Events should have a retention policy to prevent unbounded growth:

| Event type | Suggested retention |
|------------|-------------------|
| `user_speech` | 30 days (conversation history) |
| `research` | Until explicitly cleared |
| `game` | 24 hours (transient) |
| `notification` | 7 days |
| `system` | 7 days |
| `screen` | 1 hour (very high frequency) |

Retention can be enforced by a background cleanup job, not inline.

---

## Implementation Notes

- The Event Bus should be the **first thing implemented** in Phase 2
- All other components depend on it; none should be built without it
- Start with an in-memory implementation
- Add SQLite persistence as the second step (for event history across restarts)
- The pub/sub implementation can use a simple observer pattern initially
- Eventually: consider Redis pub/sub if event volume becomes large

---

## Things NOT to Put in Events

- Current user state (goes in State Store, not events)
- Conversation history (goes in Voice layer memory)
- Task status (goes in Task Registry)
- Routing preferences (goes in Routing Memory)

Events should be **what happened**, not **what is**.
