# Intent Router — Deep Dive

> The most important component for making Ava feel natural rather than robotic.

---

## What the Intent Router Is

The Intent Router decides what happens next.

It does **not** generate language.
It does **not** reason deeply.
It just decides **conversation flow**.

When an event arrives — from a user, from a game, from a completed research task, from a reminder — the router answers: *"What do we do with this?"*

---

## Why the Router Exists

Without a router, every event goes straight to the LLM. That means:

- A game notification interrupts mid-sentence
- A research result fires while the user is talking about something unrelated
- An email notification wakes the user at 3am
- Ava asks clarifying questions about every vague input

The router is what prevents Ava from being annoying.

---

## Router Inputs

The router evaluates each event with this context:

### 1. Source

Where did this event come from?

| Source | Examples | Default Priority |
|--------|----------|-----------------|
| `user_speech` | User said something | High |
| `game_event` | Boss spawned, enemy attack | Depends on Routing Memory |
| `research_event` | Research agent completed | P2 |
| `reminder` | User-set reminder fired | P1 |
| `notification` | Email, Discord message | P3 |
| `screen_observation` | Screen changed | Low unless triggered |
| `system` | Battery, system alert | P0 if critical |

**Key rule:** User speech almost always beats background events. The user is actively engaged.

### 2. Priority

| Level | Name | Behavior |
|-------|------|----------|
| P0 | Emergency | Always interrupts. No exceptions. |
| P1 | Important + time-sensitive | May interrupt if user allows. |
| P2 | Useful | Wait unless user is idle. |
| P3 | Background | Queue. Deliver when convenient. |
| P4 | Noise | Discard. Don't clutter the queue. |

### 3. Expected Duration

This is the thing most systems miss.

| Duration | Strategy |
|----------|----------|
| `<500ms` | Don't acknowledge. Just answer when ready. |
| `1-3s` | Can wait silently OR give tiny acknowledgment. |
| `5-30s` | Always acknowledge immediately before starting. |
| `minutes` | Acknowledge, set expectation, confirm what to report. |
| `hours` | Acknowledge, confirm check-in behavior. |

Ava saying "Let me check..." then pausing for 400ms before answering a weather question sounds broken. Ava saying "Yep, I'll get started on that" before beginning a 10-minute research task sounds natural. Duration determines which pattern applies.

### 4. User State

| State | Description | Router Effect |
|-------|-------------|---------------|
| `speaking` | User is currently talking | Never interrupt |
| `silent` | User is not talking | May speak |
| `afk` | User away from keyboard | May notify; don't expect response |
| `focused` | Gaming, meeting, presentation | Higher interrupt threshold |

**User State comes from the State Store**, which is continuously updated by the Vision layer.

### 5. Assistant State

| State | Description | Router Effect |
|-------|-------------|---------------|
| `speaking` | Ava is currently talking | May or may not interrupt herself |
| `waiting` | Ava is idle, ready to respond | Free to respond |
| `clarifying` | Ava asked a clarification question | Handle timeout logic |

### 6. Conversation State

This is the most overlooked input.

Example:
- User said: *"Watch this game."*
- Time passes.
- Game: Boss spawned.

Without Conversation State, the router sees: game event, medium priority, route to queue.

With Conversation State (from Routing Memory), the router sees: game event, medium priority, **but user requested monitoring**, → interrupt.

Conversation State is derived from the **Routing Memory** and the **Task Registry**.

---

## Router Output Actions

The router outputs exactly one action for each event.

### `ANSWER_NOW`

**When:** Simple query, answer is available immediately.
**Example:** "What's 2+2?" "What time is it?"
**Behavior:** Don't stall. Don't acknowledge. Generate response and speak it.

### `WAIT_FOR_RESULT`

**When:** Task likely finishes in <300ms. Better to wait silently than to say "let me check" and then immediately answer.
**Example:** "What's the weather?" (fast API call)
**Behavior:** Start task silently. Speak when result arrives.

### `ACKNOWLEDGE_AND_WORK`

**When:** Task will take 5+ seconds.
**Example:** "Research our competitors."
**Behavior:** Acknowledge immediately ("Yep, I'll get started."), then begin task. Don't speak again until task completes.

### `QUEUE`

**When:** An event arrived, but the user is currently busy (speaking, in a meeting, etc.)
**Example:** Research completed while user is in a conversation about something else.
**Behavior:** Hold event in Background Queue. Evaluate again when user returns to idle.

### `INTERRUPT`

**When:** P0/P1 event, OR event matches a user-configured interrupt condition (Routing Memory).
**Example:** Boss spawned (user said to watch the game). Meeting starting now.
**Behavior:** Stop whatever is happening. Deliver this message immediately.

### `CLARIFY`

**When:** Instruction is too vague to route correctly.
**Example:** "Tell me when something happens." (Something? What counts?)
**Behavior:** Ask: "What would you consider important?"

### `ASSUME`

**When:** A CLARIFY was issued, user didn't respond within timeout.
**Example:** Clarification timeout.
**Behavior:** Pick the most reasonable default. State it: "I'll assume you mean major game events."

---

## The Routing Decision Tree (v1)

```
Incoming event
      │
      ▼
Is this P0?
      │
   YES → INTERRUPT immediately
      │
     NO
      │
      ▼
Is the user currently speaking?
      │
   YES → QUEUE (don't interrupt speech)
      │
     NO
      │
      ▼
Is this user_speech source?
      │
   YES → How long will handling take?
      │       < 500ms → WAIT_FOR_RESULT
      │       1-3s    → WAIT_FOR_RESULT (or ANSWER_NOW if instant)
      │       5s+     → ACKNOWLEDGE_AND_WORK
      │
     NO
      │
      ▼
Is this event relevant to an active task? (check Routing Memory + Task Registry)
      │
   YES → Apply task-specific priority (may elevate to INTERRUPT)
      │
     NO
      │
      ▼
Is the user idle?
      │
   YES → Is priority P1 or P2?
      │       YES → deliver (INTERRUPT or direct speech)
      │       NO  → QUEUE or discard
      │
     NO (user is focused/AFK)
      │
      ▼
Is priority P1?
      │
   YES → INTERRUPT
     NO → QUEUE or discard based on P2/P3/P4
```

---

## Routing Memory Interaction

The router must check Routing Memory before making any priority escalation decisions.

Example flow:

```
User: "Watch this game. Tell me if there's a boss."

→ Routing Memory set:
  { watching_game: true, interrupt_for_boss: true }

[1 hour later]
Game event: "BossSpawned"
  Priority: P2 (normally)

Router checks Routing Memory:
  watching_game: true → this event is monitored
  interrupt_for_boss: true → escalate to INTERRUPT

Action: INTERRUPT
```

Without Routing Memory, this event would have been P2 and queued. With it, it becomes an interrupt.

---

## Clarification Timeout

When the router issues `CLARIFY`:

1. Set `awaiting_clarification: true` in Routing Memory
2. Store the clarification question and context
3. Start a timeout timer (suggested: 10-30 seconds for voice)
4. If user answers → process answer, update Routing Memory, clear awaiting_clarification
5. If timeout → `ASSUME` with best default, state assumption aloud, clear awaiting_clarification

---

## What the Router Does NOT Do

- Does not generate text
- Does not decide *what* Ava says, only *whether* and *when*
- Does not manage the conversation history
- Does not understand intent (that's the LLM's job)
- Does not have opinions about content

The router is pure flow control.

---

## Implementation Notes

- Build as a pure function: `route(RouterInput) → RouterAction`
- No side effects inside the router
- Side effects (updating State Store, starting tasks) happen in response to the router's output
- All routing logic must be unit-testable with mock inputs
- Log every routing decision with its input for debugging

---

## Edge Cases to Handle

| Scenario | Expected Behavior |
|----------|------------------|
| Two P1 events arrive simultaneously | Queue the second; deliver the first; deliver second immediately after |
| Ava is speaking when P0 arrives | Stop speaking, deliver P0 immediately |
| Clarification asked, then user goes AFK | Timeout fires, ASSUME with default |
| User says "stop" mid-notification | Interrupt behavior, stop speaking |
| Background queue grows too large | Summarize queue items when user returns ("While you were away, 3 things happened...") |
