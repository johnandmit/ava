# Queue System — Deep Dive

> Two queues. One job: hold things until it's the right moment.

---

## Overview

The queue system exists because the world doesn't wait for the user to be available. Events arrive while the user is speaking, gaming, in meetings, or asleep. The queue system holds these events and delivers them at the right time.

Two queues, distinct purposes:

| Queue | Purpose | Who populates it |
|-------|---------|-----------------|
| **Immediate Queue** | Events awaiting Intent Router evaluation | Event Bus (all incoming events) |
| **Background Queue** | Events the Router said "not now" to | Intent Router (QUEUE action) |

---

## Immediate Queue

### What It Is

Every event published to the Event Bus enters the Immediate Queue first, before the Intent Router sees it.

This is a buffer between the raw event stream and the routing decision. It gives the system a moment to:
- Check for duplicate events
- Apply initial priority filtering (P4 events can be dropped here)
- Batch similar events if they arrive simultaneously

### What It's Not

The Immediate Queue is not where events wait indefinitely. Events should move from Immediate → Router evaluation quickly (within milliseconds). Long waits here indicate a bottleneck in the routing pipeline.

### Expected Behavior

```
Event published to Event Bus
        │
        ▼
  Immediate Queue
        │
   [router evaluates]
        │
   ─────┼─────────────────────────────────────
   │              │              │
   ▼              ▼              ▼
ANSWER_NOW   QUEUE to       DISCARD
INTERRUPT    Background
ACKNOWLEDGE  Queue
```

---

## Background Queue

### What It Is

Where events go when the Intent Router said: *"This is important enough to keep, but now is not the right time."*

Events in the Background Queue are waiting for:
- The user to stop speaking
- The user to return from AFK
- The current interaction to complete
- A P1/P2 lull in activity

### Priority Within the Queue

Events in the Background Queue are ordered by priority:

```
P0 — Should not normally be here (interrupts immediately)
P1 — Delivered as soon as user is available
P2 — Delivered when user is idle
P3 — Delivered at next natural break
P4 — Discarded
```

### Queue Drain

The Background Queue is "drained" (processed) when:

1. **User transitions to idle** — user stops speaking, nothing else happening
2. **User returns from AFK** — generate "while you were away" summary
3. **Explicit request** — user says "anything I missed?"

### Queue Drain Strategy

Don't dump everything at once. Prioritize and summarize:

```
User becomes idle.
Background Queue: [P2: research_complete, P3: email_arrived, P3: discord_message]

Instead of:
  "Your research finished. You got an email. You got a Discord message."

Do:
  "Your competitor research finished — want me to go through it? 
   Also, there are a couple notifications when you're ready."
```

The goal is to be useful, not exhaustive.

---

## Queue State Transitions

```typescript
// Event in Immediate Queue
{ state: "pending", queue: "immediate" }

// Router said: deliver later
{ state: "pending", queue: "background" }

// Router said: deliver now → Voice says it → consumed
{ state: "consumed", queue: null }

// Archived after delivery + acknowledgment
{ state: "archived", queue: null }

// Discarded (P4 or explicitly dropped)
{ state: "archived", queue: null, discarded: true }
```

---

## The "While You Were Away" Flow

This is a first-class feature, not a side effect.

```
User state: afk
Background Queue accumulates over 30 minutes:
  [P2] research_complete   — "TikTok competitor research done"
  [P3] email_arrived        — "Email from john@work.com"
  [P2] download_complete    — "Download of project files done"
  [P3] discord_message      — "Message in #general"

User returns (afk → idle)

System generates summary:
  "Welcome back. A few things happened while you were gone:
   your research and download both finished,
   and there are a couple messages when you're ready."

Queue state: all events consumed, archived
```

### Summary Generation Rules

1. Group by type (research + download = "a couple tasks finished")
2. Lead with high-priority items
3. Don't enumerate everything verbatim
4. Offer detail: "want me to go through the research?"

---

## Edge Cases

### Duplicate Events

If two "email_arrived" events arrive in quick succession, deduplicate:
- Keep the most recent
- Archive the duplicate with a note

### Queue Overflow

If the Background Queue grows very large (user gone for days):
- Summarize by category, not event
- Discard low-priority events (P3/P4) older than threshold
- Preserve P1/P2 events

### P0 in Background Queue

If a P0 event somehow ends up in the Background Queue (shouldn't happen by design), it should be immediately escalated and delivered regardless of user state.

### User Never Returns

Some events have a natural expiry:
- "Boss spawned" — irrelevant after the game ends
- "Meeting starts in 30 seconds" — irrelevant after the meeting time passes

Queue items should have optional `expires_at` timestamps. Expired items are archived without delivery.

---

## Implementation Notes

### Data Structure

The Background Queue is a priority queue. Events are ordered by:
1. Priority (P0 first, P4 last)
2. Created time (older events first within same priority)

```typescript
class BackgroundQueue {
  private items: Event[];
  
  enqueue(event: Event): void;
  drain(options?: { max_items?: number }): Event[];
  peek(): Event | null;         // See next without removing
  discard(event_id: string): void;
  expireOld(): void;            // Called periodically
}
```

### Immediate Queue

The Immediate Queue can be much simpler — essentially a FIFO buffer that feeds the router:

```typescript
class ImmediateQueue {
  private items: Event[];
  
  push(event: Event): void;
  pop(): Event | null;
  size(): number;
}
```

### Queue Monitoring

The router should log:
- Items added to Background Queue (with reason)
- Items drained (with trigger: idle, afk-return, user-request)
- Items discarded or expired

This logging is essential for debugging: *"Why didn't Ava tell me about X?"*
