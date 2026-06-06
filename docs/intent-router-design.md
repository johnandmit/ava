# Ava — Intent Router (Design Spec)

> Design specification. For implementation deep-dive see `docs/intent-router.md`.
> Last updated: Session 6, 2026-06-04.

---

## Role

The Intent Router is the single gateway between the Event Bus and the Voice layer. Nothing reaches the LLM unless the Intent Router allows it.

Its job is to decide the conversation flow — not generate language, not reason deeply, just decide what happens next and when.

**What the Intent Router owns:**
- Reading events from the Event Bus
- Calculating effective priority for each event
- Deciding whether, when, and how each event reaches the Voice layer
- Controlling injection timing
- Routing ACKNOWLEDGE_AND_WORK tasks to the Orchestrator
- Stale Routing Memory validation on startup and reconnect

**What the Intent Router does not own:**
- Storing or archiving events (Event Bus)
- Generating responses (Voice layer)
- Executing tasks (Hands, Orchestrator, Brain)

---

## Priority Ownership

Senses publishes events with an empty priority field. The Intent Router calculates effective priority from scratch on every event it reads, using:

- Confidence score from Senses
- Routing Memory state (what has the user asked Ava to care about?)
- Task Registry (does this event belong to an active task?)
- Current user and assistant state

Effective priority is written to the in-memory event object as `_effective_priority` so the Event Bus TTL loop can read it for queue management without re-running the full routing calculation. It is stripped before the event is archived.

---

## Inputs

| Input | Description |
|-------|-------------|
| Source | Where did this event come from? |
| Confidence | Signal strength from Senses (0–100) |
| Expected duration | How long will responding to this take? |
| User state | Speaking, silent, AFK, focused |
| Assistant state | Speaking, waiting, mid-task |
| Task Registry | Is there an active task this event belongs to? |
| Routing Memory | What has the user asked Ava to care about? |

---

## Priority Levels

| Level | Label | Examples | Behaviour |
|-------|-------|---------|-----------|
| P0 | Emergency | Battery critical, system failure | Interrupt anything |
| P1 | Important + time-sensitive | Boss spawned (user asked), meeting in 30s | AI-determined interrupt |
| P2 | Useful | Orchestrator task complete, download done | Wait for gap |
| P3 | Background | Email arrived, Discord message | Queue |
| P4 | Noise | Telemetry, minor state changes | Discard |

---

## P1 Interrupt Logic

P1 interrupt decisions are fully AI-determined. The Intent Router passes the routing decision to the LLM when a P1 event arrives, along with: user state, current task, active Routing Memory context, and any user-stated interrupt preferences.

**No hard-coded interrupt rules.** Ava reads the room, as a human assistant would.

Users can adjust interrupt behaviour conversationally:
- "Interrupt me whenever something important happens."
- "Only interrupt me for emergencies."
- "Don't interrupt me for the next hour."

These preferences are written to Routing Memory and persist for the session.

---

## Decision Outputs

| Output | When | Example |
|--------|------|---------|
| ANSWER_NOW | Fast task, user asked directly | "What time is it?" |
| WAIT_FOR_RESULT | Short async task < 500ms | Quick shell command |
| ACKNOWLEDGE_AND_WORK | Long task > 5s | Research, workflow |
| QUEUE | Event arrived, user busy | Completion event while user is speaking |
| INTERRUPT | P0, or user explicitly requested | Boss spawned |
| CLARIFY | Ambiguous task before execution | "What counts as important?" |
| ASSUME | CLARIFY timed out | "I'll assume you mean major events" |

---

## CLARIFY and ASSUME Behaviour

**When to CLARIFY:**
- Backend or build tasks: always clarify before execution begins. Never start building until confirmed.
- All other cases: attempt best-effort. Clarify at the earliest natural moment if needed.

**ASSUME trigger:** 10 seconds of idle after a CLARIFY injection. If no user response, ASSUME fires and execution proceeds with the stated assumption.

---

## Injection Timing

The Intent Router controls exactly when events reach the Voice layer.

| Window | When | Use for |
|--------|------|---------|
| During user speech | While audio is streaming in | P1–P2 — context ready for next response |
| Interrupt | Mid-response via interrupt signal | P0 only |
| Silence gap | After Ava stops, before user speaks | P3 — low priority |

Primary window is during user speech. Context injected while the user is talking is absorbed into the model's state before generation starts. By the time the user finishes, the model already knows about the event.

---

## Implementation Principle

Most routing decisions are deterministic. The LLM is not consulted.

```
task duration < 500ms         → WAIT_FOR_RESULT
task duration > 5s            → ACKNOWLEDGE_AND_WORK → route to Orchestrator
event arrived + user speaking → QUEUE
event arrived + user idle     → surface based on effective priority
P0 event                      → INTERRUPT regardless of state
P1 event                      → pass to LLM for interrupt decision
effective priority P4         → DISCARD
```

On confidence filtering: Senses hard-discards events below confidence 40 before they reach the Event Bus — they never arrive here. The Intent Router does not re-check confidence as a routing condition. Senses is the primary filter; the Intent Router trusts what it receives.

The LLM's budget is for deciding what to say, not whether to talk. Edge cases that genuinely require judgment — ambiguous priority, novel event types, conflicting signals — escalate to LLM reasoning. That is the exception, not the default.

---

## Simultaneous Events

Two events arriving at the same time are processed in arrival timestamp order. No merging, no deduplication. The queue handles it naturally.

---

## Stale Routing Memory Validation

On startup and on session reconnect, the Intent Router validates Routing Memory flags against current system state.

```
For each active flag:
watching_game: true
    → check if target game process is running (psutil)
    → check if target window is active (win32gui)

interrupt_for_boss_spawns: true
    → valid only if watching_game is also true and game is running
```

**If source is still present:** retain flag, resume normally.

**If source is gone:**

```json
{
  "type": "routing_memory_stale",
  "summary": "The game you were watching is no longer running.",
  "flags_affected": ["watching_game", "interrupt_for_boss_spawns"],
  "priority": ""
}
```

This publishes to the Event Bus and is routed as P0 — Ava asks the user to confirm or clear. If no response within 30 seconds: auto-clear and log.

---

## Full Flow

```
Event arrives on Event Bus
        ↓
Intent Router reads: event + State Store + Task Registry + Routing Memory
        ↓
Calculates effective priority
        ↓
        ├── P4 or confidence < 40  →  DISCARD
        │
        ├── QUEUE  →  held until next injection window
        │
        ├── WAIT_FOR_RESULT  →  Voice layer holds briefly, responds when done
        │
        ├── ACKNOWLEDGE_AND_WORK  →  Voice layer responds immediately ("on it")
        │                            task delegated to Orchestrator async
        │
        ├── INTERRUPT  →  interrupt signal sent to Voice layer (P0 only)
        │
        └── ANSWER_NOW / CLARIFY / ASSUME  →  injected at next available window
```
