# State Management — Deep Dive

> Four stores, four purposes, zero overlap.

---

## The Core Distinction

The most important architecture decision in this project is the **four-way state separation**:

```
State Store    = "What is true RIGHT NOW?"
Task Registry  = "What am I RESPONSIBLE FOR?"
Routing Memory = "What should influence FUTURE ROUTING DECISIONS?"
Event History  = "What HAPPENED in the past?"
```

Mixing these is how systems become unmaintainable state machines. Keep them separate.

---

## 1. State Store

### Purpose

A snapshot of current reality. The single source of truth for *what is happening right now*.

### What Goes In It

Only facts that are true at this moment and may change:

```typescript
interface StateStore {
  // User
  user_speaking: boolean;
  user_state: "speaking" | "silent" | "afk" | "focused";
  user_focused_on?: string;        // e.g., "gaming", "meeting"
  
  // Assistant
  assistant_speaking: boolean;
  assistant_state: "speaking" | "waiting" | "clarifying";
  
  // Environment
  current_window?: string;         // e.g., "Chrome", "League of Legends"
  current_game?: string;
  current_task?: string;           // Human-readable current focus
  
  // System
  last_updated: string;            // ISO timestamp
}
```

### What Does NOT Go In It

- History (use Event History)
- Task details (use Task Registry)
- Routing preferences (use Routing Memory)
- Conversation content (use Voice layer)

### Key Rule

The State Store is **write-heavy**. It updates frequently (user starts speaking, window changes, Ava starts responding). It should be optimized for fast reads and frequent writes.

When the user starts speaking: `user_speaking = true`
When they stop: `user_speaking = false`
When Ava starts TTS: `assistant_speaking = true`

The Intent Router reads the State Store on every evaluation.

---

## 2. Task Registry

### Purpose

Tracks everything Ava is currently responsible for. The answer to: *"What am I doing right now?"*

### What Goes In It

```typescript
interface Task {
  task_id: string;            // UUID
  task_name: string;          // Human-readable: "Research TikTok competitors"
  status: "pending" | "running" | "completed" | "failed";
  
  // What started this
  triggered_by_event_id: string;
  triggered_by_conversation_id?: string;
  
  // Timing
  created_at: string;
  started_at?: string;
  completed_at?: string;
  
  // Results
  result_event_id?: string;    // Links back to Event History when complete
  result_summary?: string;     // Short human-readable outcome
  
  // Metadata
  layer: "brain" | "hands" | "vision";   // Which layer is running this
  estimated_duration?: string;            // e.g., "minutes", "hours"
}
```

### The Continuity Problem

Without Task Registry, this happens:

```
[10:00] Research agent starts
[10:47] Research agent completes
[10:47] Event Bus: { type: "task_complete", task_id: "123" }
[10:47] Intent Router: ??? What was task 123?
```

With Task Registry, this happens:

```
[10:00] Research agent starts
         → Task Registry: { task_id: "123", task_name: "Research TikTok competitors", status: "running" }
[10:47] Research agent completes
         → Task Registry: { task_id: "123", status: "completed", result_summary: "Found 3 competitors..." }
[10:47] Event Bus: { type: "research_complete", task_id: "123" }
[10:47] Intent Router looks up task_id: "123" in Task Registry
         → "Research TikTok competitors finished."
```

The Task Registry preserves human-readable intent across long-running async work.

### Querying the Registry

```typescript
// What is Ava currently doing?
task_registry.getActive()
// → [{ task_name: "Research TikTok competitors", status: "running" }, ...]

// Did this specific task complete?
task_registry.get("123")
// → { status: "completed", result_summary: "..." }

// What tasks are waiting to start?
task_registry.getByStatus("pending")
```

---

## 3. Routing Memory

### Purpose

The persistent attention state that influences how the Intent Router makes decisions. The bridge between what the user *said they want* and how the system *routes future events*.

### What Goes In It

```typescript
interface RoutingMemory {
  // Active monitoring requests
  watching_game?: boolean;
  interrupt_for_boss_spawns?: boolean;
  interrupt_for_game_events?: boolean;
  monitoring_task_id?: string;      // Which task is doing the monitoring
  
  // Notification preferences
  preferred_notification_method?: "voice" | "visual" | "none";
  
  // Clarification state
  awaiting_clarification?: boolean;
  clarification_question?: string;
  clarification_context?: Record<string, unknown>;
  clarification_expires_at?: string;
  
  // User-set rules
  user_rules?: Array<{
    condition: string;
    action: string;
    set_at: string;
  }>;
}
```

### Why It's Separate From State Store

State Store contains facts: *"The user is currently speaking."*
Routing Memory contains preferences: *"The user wants to be interrupted when a boss spawns."*

These are different things. State is transient. Routing Memory is persistent across sessions.

### Example: Setting Routing Memory

```
User: "Keep an eye on my download and let me know when it's done."

→ System adds to Routing Memory:
  {
    download_monitoring: true,
    interrupt_on_download_complete: true,
    monitoring_task_id: "789"
  }

[30 minutes later]
Download completes.
Event Bus: { type: "download_complete", priority: "P2" }

Intent Router checks Routing Memory:
  download_monitoring: true → escalate to INTERRUPT
  
Action: INTERRUPT
Ava speaks: "Your download is done."

→ System removes from Routing Memory:
  { download_monitoring: false }
```

### Cleanup

Routing Memory entries should be cleaned up when:
- The monitored condition has occurred
- The user explicitly cancels ("never mind about that")
- A timeout is reached (some monitoring should expire)

---

## 4. Event History

Owned by the Event Bus (see `docs/event-bus.md`). Referenced here for completeness.

### What It Answers

*"What happened in the past?"*

### How It Relates to the Other Stores

Event History is the **immutable record**. The other three stores are **mutable present state**.

When something happens:
1. An event is published (→ Event History records it)
2. State Store may update (e.g., user_speaking changes)
3. Task Registry may update (e.g., task status changes)
4. Routing Memory may update (e.g., monitoring flag cleared)

All four stores reflect the same reality from different angles.

---

## State Flow Example: "Research our competitors"

```
User speaks: "Research our competitors"

State Store update:
  user_speaking = true → [user finishes] → user_speaking = false

Event Bus:
  { type: "user_speech", payload: { text: "Research our competitors" } }

Intent Router:
  duration = "minutes" → ACKNOWLEDGE_AND_WORK

Voice Layer:
  Speaks: "Yep, I'll get started on that."
  State Store: assistant_speaking = true → false

Brain Layer:
  Spawns research agent

Task Registry:
  { task_id: "123", task_name: "Research competitors", status: "running" }

State Store:
  current_task = "Researching competitors"

---[time passes]---

Research agent completes.

Task Registry:
  { task_id: "123", status: "completed", result_summary: "Found 3 competitors..." }

Event Bus:
  { type: "research_complete", task_id: "123", priority: "P2" }

State Store:
  current_task = null

Intent Router:
  User idle? → YES → deliver
  Action: INTERRUPT (or direct speech if user idle and no interruption needed)

Voice Layer:
  "The competitor research is done. Want me to go through it?"
```

---

## Implementation Priority

Build in this order:
1. **State Store** — simplest, needed immediately
2. **Task Registry** — needed before Brain layer
3. **Routing Memory** — needed before Intent Router can handle monitoring requests
4. **Event History** — owned by Event Bus (built in Phase 2)

All four should be implemented before the Intent Router, since the router reads from all of them.
