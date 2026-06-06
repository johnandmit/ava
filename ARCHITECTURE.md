# Architecture

> The technical design of Ava. Read PRODUCT_VISION.md first to understand *why* before understanding *how*.

---

## System Overview

```
Input Sources
─────────────────────────────
Voice    Vision    Tools    Agents/Tasks    Cron    Monitoring
                        │
                        ▼
                   Event Bus
                (creates, stores,
                 distributes events)
                        │
              ┌─────────┼─────────┐
              ▼         ▼         ▼
        State Store  Task      Routing
                    Registry   Memory
              └─────────┼─────────┘
                        │
                        ▼
                 Intent Router
                (deterministic first,
                 LLM only if needed)
                   │         │
           (complex)         (mundane)
              │                   │
              ▼                   ▼
      Conversation LLM     Trigger task/action
      (personality +        (research, search,
        reasoning)              control...)
              │
              ▼
             TTS
```

---

## The Six Core Components

### 1. Event Bus

**Job:** Create, store, distribute, and archive events.

**What it owns:**
- Event creation
- Event storage
- Event distribution (fan-out to subscribers)
- Event history

**What it does NOT own:**
- Priority decisions
- Speech decisions
- Interruption logic
- User attention state
- Routing
- Task state
- Memory

**Event lifecycle:**
```
Published → Stored → [Task Registry Updated] → Intent Router Consumes → Decision → Conversation → Archived
```

**Event states:**
```
pending → consumed → archived
```

Events are **replayable**. If the user was away when something happened, Ava can reconstruct what occurred. Every event persists until explicitly archived.

---

### 2. State Store

**Job:** Store what is true *right now*.

**What it contains:**
```json
{
  "user_speaking": false,
  "assistant_speaking": true,
  "current_game": "League of Legends",
  "current_window": "Chrome",
  "current_task": "Researching TikTok competitors",
  "user_state": "focused"
}
```

**Key rule:** The State Store contains **facts**, not history. It answers: *"What is true at this moment?"*

It does not contain history. History belongs to Event History.

---

### 3. Task Registry

**Job:** Track what Ava is currently responsible for.

**What it contains:**
```json
[
  {
    "task_id": "123",
    "task_name": "Research TikTok competitors",
    "status": "running",
    "started_at": "2024-01-01T10:00:00Z"
  },
  {
    "task_id": "456",
    "task_name": "Monitor League match",
    "status": "active",
    "started_at": "2024-01-01T10:05:00Z"
  }
]
```

**Why this matters:** When Task 123 completes, the system can reconstruct *"Research TikTok competitors finished"* rather than *"Task 123 finished"*. It preserves intent across asynchronous work.

**Key rule:** The Task Registry answers: *"What am I currently responsible for?"*

---

### 4. Routing Memory

**Job:** Persist the information that should influence future routing decisions.

This is the most easily missed component. It is **not** conversational memory. It is **not** long-term memory. It is **persistent attention state** — the things the router needs to remember to route correctly.

**Examples:**
```json
{
  "watching_game": true,
  "interrupt_for_boss_spawns": true,
  "interrupt_for_normal_game_events": false,
  "preferred_notification_method": "voice",
  "awaiting_clarification": true
}
```

**Why this matters:** 

User: *"Watch this game and tell me when something important happens."*

Without Routing Memory: When "Boss Spawned" event fires an hour later, the router has no idea this event was requested.

With Routing Memory: The router sees `watching_game: true` and `interrupt_for_boss_spawns: true` and knows exactly what to do.

**Key rule:** Routing Memory answers: *"What should influence how I route future events?"*

---

### 5. Intent Router

**Job:** Decide what happens next. Not generate language. Not reason deeply. Just decide the conversation flow.

This is the most important component for making Ava feel natural.

**Design principle:** The Intent Router should be **deterministic first**. Most routing decisions are logical, not linguistic. The more logic moved out of the LLM, the more predictable and fast the system becomes.

#### Router Inputs

| Input | Description |
|-------|-------------|
| Source | Where did this event come from? (user speech, game event, research result, reminder, notification, screen observation) |
| Priority | P0–P4 (see below) |
| Expected Duration | How long will handling this take? |
| User State | What is the user doing? |
| Assistant State | What is Ava doing? |
| Conversation State | What active tasks exist? |

#### Priority Levels

| Level | Name | Description | Can Interrupt? |
|-------|------|-------------|----------------|
| P0 | Emergency | Battery overheating, system failure, user-requested immediate alert | Always |
| P1 | Important + Time-sensitive | Boss spawned, meeting in 30s | May interrupt |
| P2 | Useful | Research completed, download finished | Usually wait |
| P3 | Background | Email arrived, Discord message | Queue |
| P4 | Noise | Random telemetry, minor state changes | Discard |

#### Expected Duration → Speech Strategy

This is the thing most systems miss. Duration radically changes how Ava should respond.

| Duration | Example | Strategy |
|----------|---------|---------|
| `<500ms` | Weather, time, simple math | **Don't stall. Don't acknowledge. Just answer.** |
| `1–3s` | Quick search, small lookup | Wait silently OR tiny acknowledgment depending on latency |
| `5–30s` | Moderate research | **Always acknowledge immediately** |
| `minutes` | Deep research, analysis | Acknowledge and set expectation |
| `hours` | Long-running monitoring | Acknowledge and confirm what to report back |

**Bad (instant query):**
> "Let me check... [pause] ...It's currently 18 degrees."

**Good (instant query):**
> "It's currently 18 degrees."

**Bad (long task):**
> [silent 30 seconds while researching]

**Good (long task):**
> "Yep, I'll get started on that."

#### Router Output Actions

| Action | When |
|--------|------|
| `ANSWER_NOW` | Simple query, result available immediately |
| `WAIT_FOR_RESULT` | Task likely finishes in <300ms, better to wait silently |
| `ACKNOWLEDGE_AND_WORK` | Task will take 5+ seconds |
| `QUEUE` | Result arrived but user is currently busy |
| `INTERRUPT` | P0/P1 event, user explicitly requested notification |
| `CLARIFY` | Instruction too vague to route correctly |
| `ASSUME` | Clarification timeout, reasonable default exists |

#### The Core Routing Logic (v1 — Deterministic)

The first version of the router should answer only these questions:

1. Is this user-driven or system-driven?
2. Is the user currently busy?
3. How long will this take?
4. Is speech required?
5. Can this wait?
6. Is clarification required?

That covers ~80% of real routing decisions without an LLM.

---

### 6. Queue System

Two queues, not one.

**Immediate Queue:** Things that might need attention now. Waiting for Intent Router evaluation. Examples: boss spawned, meeting starts, user asked question.

**Background Queue:** Things that can wait. The Intent Router decided: not now. Examples: research completed, download finished, website build finished. These are held until the user is available, then evaluated again.

---

## The Separation of Concerns

This is the core architectural rule:

```
State Store    = What is true NOW?
Task Registry  = What am I currently DOING?
Routing Memory = What should influence future ROUTING decisions?
Event History  = What HAPPENED previously?
```

These are four separate things. Keeping them separate prevents the system from becoming a giant state machine that's impossible to debug or extend.

---

## Data Flow Example: "Research our competitors"

```
1. User speaks
   → STT transcribes
   → Voice event fires to Event Bus

2. Event Bus stores event
   → Distributes to Intent Router

3. Intent Router evaluates:
   Source: user_speech (high priority)
   Duration: minutes (research task)
   User State: speaking (wait for them to finish)
   Action: ACKNOWLEDGE_AND_WORK

4. Conversation LLM generates:
   "Yep, I'll get started on that."

5. TTS plays response

6. Brain layer spawns research agent
   → Task Registry updated: { task_id: "789", task_name: "Research competitors", status: "running" }

7. [Time passes — user goes to do other things]

8. Research agent completes
   → Publishes "research_complete" event to Event Bus
   → Event Bus stores event
   → Task Registry updated: { task_id: "789", status: "completed" }
   → Intent Router evaluates:
       Source: research_event
       Priority: P2
       User State: idle
       Action: NOTIFY

9. Conversation LLM generates summary
   → TTS delivers: "The competitor research is done. Want me to go through it?"
```

---

## What Each `src/` Directory Should Contain

| Directory | Responsibility |
|-----------|----------------|
| `src/core/` | Event Bus implementation, State Store, Task Registry, Routing Memory |
| `src/attention/` | Intent Router logic, priority definitions, queue management |
| `src/voice/` | STT input handling, Conversation LLM wrapper, TTS output |
| `src/vision/` | Screen capture, game state detection, document parsing |
| `src/hands/` | App control, browser automation, OS-level actions |
| `src/brain/` | Research agents, planning agents, long-task orchestration |

---

## Technology Decisions (To Be Made)

See `DECISIONS.md` for settled decisions. The following are still open:

- [ ] Language: Python vs TypeScript vs both (Python for AI/ML, TS for system layer?)
- [ ] Event Bus implementation: Redis pub/sub, a custom solution, or a message queue?
- [ ] State Store: Redis, SQLite, or in-memory with persistence?
- [ ] LLM: Which model for the Conversation LLM? Which for routing (if any)?
- [ ] TTS: Which provider?
- [ ] STT: Which provider?
- [ ] Communication between layers: gRPC, REST, direct function calls?
