# Ava — Voice Layer

> Last updated: Session 6, 2026-06-04.

---

## Role

The Voice layer is the only thing the user interacts with directly. It has one job: speak text that arrives at it. It does not decide what to say. It does not reason about events. It converts upstream output into Ava's voice.

**Intelligence lives upstream. The Voice layer is deliberately dumb.**

**What the Voice layer owns:**
- Receiving and processing user audio
- Streaming text responses to TTS
- Writing `user_speaking` state to the State Store
- Managing the Gemini Live session lifecycle
- Session drop detection and recovery
- Interrupt handling and TTS buffer management

---

## What Feeds Into It

Everything becomes text before reaching the Voice layer. All sources converge on a single text stream. The TTS speaks it. The Voice layer never sees the pipeline behind it.

```
Conversation LLM output        ─┐
Intent Router injections       ─┼──→ text stream ──→ TTS ──→ Ava speaks
Active Mode video session text ─┘
```

---

## User Voice — Special Handling

User voice is the only input that bypasses the Event Bus entirely. It goes directly to Gemini 2.5 Flash Live as a streaming audio input.

**Why:** The Event Bus is for external events that need filtering and prioritisation. User speech should be immediately reactive — the user expects Ava to respond like a person, not after a routing delay.

**Tradeoff:** This means user voice is always processed. The Intent Router does not gate it. The Voice layer is always listening.

---

## Injection Mechanism

The Intent Router injects context into the Voice layer using `send_realtime_input(text=...)`. This is an official, documented Gemini Live API method. It works simultaneously with a running audio stream and does not interrupt model generation.

```python
# While user audio is streaming:
await session.send_realtime_input(
    audio=types.Blob(data=chunk, mime_type='audio/pcm;rate=16000')
)

# Concurrently, Intent Router injects context:
await session.send_realtime_input(
    text="[Context: boss spawn detected bottom lane]"
)
# Both arrive before the model generates its response.
```

**Critical distinctions:**
- `send_realtime_input` — correct method for all real-time injection during an active session.
- `send_client_content` — only for seeding conversation history before a session begins. Never used for mid-session injection.

Ordering across modalities is not guaranteed. Audio and text sent simultaneously are optimised for responsiveness, not strict order. For the injection use case — context ready before model generation — this is acceptable.

---

## user_speaking State

The Voice layer owns `user_speaking` in the State Store. It is not written by Senses.

- **Set to true:** when audio chunks begin streaming in (VAD onset).
- **Set to false:** after 1 second of silence, OR when Ava begins generating a response — whichever comes first.

---

## Turn Structure

```
User speaks (streaming)
        ↓
[User stops — 1s silence]
        ↓
user_speaking → false
        ↓
Ava generates response (streaming)
        ↓
[Ava stops]
        ↓
Silence gap
        ↓
User speaks again
```

Generation starts immediately when the user stops. TTS starts outputting as soon as the first tokens arrive — it does not wait for the full response. Each layer starts before the previous one finishes.

---

## Event Injection Windows

External events from the Intent Router can only be injected at specific moments.

| Window | Timing | Priority |
|--------|--------|----------|
| During user speech | While audio is streaming in | P1–P2 — ready for next response |
| Interrupt | Mid-response, via interrupt signal | P0 only — emergency |
| Silence gap | After Ava stops, before user speaks | P3 — low priority, non-urgent |

Primary injection window is during user speech. While the user is talking, the model receives both the audio stream and text context updates simultaneously. By the time the user finishes, the model has both the utterance and the injected context and responds with full awareness.

---

## User Interrupts Ava Mid-Response

Gemini Live natively emits `server_content.interrupted: true` when it detects the user speaking during Ava's output. A duck-and-replay layer sits on top of this signal.

### Phase 1 — VAD onset (duck)
When the audio pipeline detects audio activity above ambient threshold:
- Reduce TTS playback volume to 30% immediately.
- Record current playback position as `last_interrupted_at` in State Store.
- Continue playing at reduced volume — do not stop yet, this may be noise.

### Phase 2 — Confirmed speech (stop)
When Gemini Live emits `interrupted: true`:
- Stop TTS playback immediately.
- Clear TTS audio queue.
- Retain audio buffer up to `last_interrupted_at` for 60 seconds.
- Set `user_speaking: true` in State Store.
- Normal turn cycle resumes.

### Replay
If the user says "what were you saying," "repeat that," or similar:
- Resume TTS playback from `last_interrupted_at`.
- If the buffer has expired (> 60 seconds): Voice layer reconstructs from session context — "I was saying [summary]."

### Noise discrimination
The duck phase responds to any audio activity. The stop phase waits for Gemini's VAD confirmation. A door slam ducks the audio briefly, then returns to full volume when no speech is confirmed. The user never hears a hard stop from ambient noise.

---

## Standard Mode Flow

```
User voice (streaming)
        ↓
Gemini 2.5 Flash Live
  [receives: audio input + injected context from Intent Router]
        ↓
Streaming text response
        ↓
TTS — Ava's voice
        ↓
Audio output
```

---

## Memory Injection at Session Start

Before the first user utterance is processed, the Memory system injects a condensed user context block into the Voice session:

```python
send_realtime_input(text="""
What you know about this user:
- Their name is John.
- They prefer dark mode.
- They are working on the Ava project.
""")
```

This gives Ava awareness of the user from the first word. See `docs/memory.md` for retrieval logic.

---

## Active Mode (Live Mode)

**Triggered by:** "coach me", "watch this game", "commentate on this video", or any request requiring continuous real-time visual analysis.

### What this means technically

The Voice session does not terminate. There is no second conversation session. No conversation state is lost.

A separate Gemini Live session opens exclusively to process the screen video feed. This video session has no TTS, no personality, no conversation state — it is a perception source, not a second voice. It outputs structured text observations which are published to the Event Bus. The Intent Router handles them identically to any other Senses event, injecting them into the Voice session via `send_realtime_input(text=...)` at the appropriate window.

The user always hears one voice. The Voice session runs uninterrupted throughout.

```
[Active Mode triggered]
        ↓
Video session opens (Gemini 2.5 Flash Live)
  [receives: DXcam screen frames + task system prompt]
  [no TTS, no conversation — perception only]
        ↓
Video session detects relevant event
  e.g. "Player health below 20%"
        ↓
Raw observation → Event Bus
        ↓
Intent Router — assigns priority, picks injection window
        ↓
Intent Router applies persona framing before injection:
  "Ava notices player health is critical"
        ↓
send_realtime_input(text=...) into Voice session
        ↓
Voice layer generates Ava's response — same session, same voice

[Active Mode ends]
        ↓
Video session closes
        ↓
Voice session continues uninterrupted
        ↓
Standard Mode resumes
```

### Session summary

| Session | Purpose | TTS | Conversation state | Lifetime |
|---------|---------|-----|--------------------|---------|
| Voice session | Conversation + speech | Yes | Maintained throughout | Always running |
| Video session | Screen perception only | No | None | Active Mode only |

---

## Session Drop and Recovery

**On drop detection:**
- Snapshot full session state (session_id, last utterance, active tasks, Routing Memory state).
- Do not surface to user yet.

**Reconnection loop:**
- Attempt 1: after 1 second
- Attempt 2: after 3 seconds
- Attempt 3: after 9 seconds

**On successful reconnect:**
- Reinject: system prompt, current Routing Memory state, active task list, condensed conversation summary (last N turns), memory context.
- Resume from last known State Store state.
- Log internally. Not surfaced to user unless they ask or it recurs.

**On failed reconnect:**
- Surface to user: "I lost my connection and couldn't restore it."
- File bug report.
- Publish failed completion events for any in-flight Orchestrator tasks.

Self-recovering drops: log only. Drops requiring user notification: log + bug report.

---

## TTS

Gemini 2.5 Flash native TTS. One voice. One pipeline. No external TTS service.

---

## Model

Gemini 2.5 Flash Live.
