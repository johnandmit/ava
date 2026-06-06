# Decisions

> Settled architectural decisions. These should not be re-litigated without a very good reason. New decisions go at the top.

---

## Format

```
## [DECISION-N] Title
**Date:** YYYY-MM-DD
**Status:** Settled | Revisiting | Superseded
**Decision:** What was decided.
**Rationale:** Why.
**Alternatives considered:** What else was weighed.
**Consequences:** What this means going forward.
```

---

## [DECISION-9] UI Technology — FastAPI + WebSocket + Plain HTML/CSS/JS

**Date:** 2026-06-05
**Status:** Settled
**Decision:** The Ava UI is built as a single-page HTML/CSS/JS app served by the existing FastAPI server. Real-time state updates use a WebSocket (`/ws`). Configuration writes use WebSocket messages. No Electron, no PyQt6, no React build step.
**Rationale:** FastAPI was already running as the backend. Adding a static HTML file to serve is zero-overhead — no new process, no IPC, no npm build pipeline. WebSocket gives full bidirectional streaming for TTS audio, live task updates, and event feeds. Plain JS with marked.js + highlight.js covers all rendering needs (markdown, syntax highlighting). The stack handles every rich animation requirement from the spec (waveform, orb states, streaming text).
**Alternatives considered:** Electron + React (two processes, npm dependency, more powerful but overkill); PyQt6 (same language, but limited animation support and complex async integration). Both rejected: the FastAPI+WS+HTML approach delivers the spec with zero additional tooling.
**Consequences:** All UI code lives in `src/ui/static/index.html`. The backend serves it via `GET /`. WebSocket transport is the API contract. TASK-028 (scaffold) is implicitly complete. OPEN-6 is closed.

---

## [DECISION-8] MockLLMClient Is a First-Class Testing Tool

**Date:** 2026-06-03
**Status:** Settled
**Decision:** `src/core/mock_llm.py` (MockLLMClient) is a permanent part of the codebase, not a temporary hack. It has an identical public interface to GeminiClient and is used whenever: (a) Gemini quotas are exhausted, (b) automated infrastructure tests need to run without API calls, or (c) CI/testing environments have no API access.
**Rationale:** Gemini free tier quotas (15 RPM, daily caps) are a real constraint. Without a mock, every infrastructure-level bug requires burning quota to diagnose. The mock also makes the architecture more testable — any layer that takes a GeminiClient can take a MockLLMClient instead.
**Alternatives considered:** Just wait for quota to reset. Rejected: kills iteration speed. Use a local model (Ollama). Rejected: setup overhead, overkill for infrastructure tests.
**Consequences:** smoke_test.py and all automated tests use MockLLMClient. Real GeminiClient is used only for personality/quality testing and production. If a new LLM provider is added, a matching mock should also be added.

---

## [DECISION-7] Event Bus Implementation — Custom In-Memory + SQLite

**Date:** 2026-06-03
**Status:** Settled
**Decision:** The Event Bus is implemented as a custom in-memory pub/sub with SQLite persistence for the full event history. No external message broker (Redis, RabbitMQ, etc.) is used.
**Rationale:** Implemented and smoke-tested — it works. The design is simple, has zero external dependencies, and handles the full event lifecycle correctly (pending → consumed → archived). SQLite gives us durable history with filtering. The in-memory cache gives the router a fast path to pending events. Upgrading to Redis later is possible without changing the interface (IEventBus).
**Alternatives considered:** Redis pub/sub (external dependency, more powerful), in-memory only (loses replayability), SQLite only (no fast pending-event access). The hybrid approach was correct.
**Consequences:** No external broker to install or run. SQLite database lives at `data/events.db`. If throughput becomes a problem (very unlikely for a personal assistant), replace the implementation behind IEventBus without touching any consumer code.

---

## [DECISION-6] LLM Provider — Gemini (Testing Phase)

**Date:** 2026-06-03
**Status:** Settled (testing phase only)
**Decision:** Use Google Gemini Flash via the free API tier for all LLM calls during the testing phase. 7 API keys are pooled and rotated on 429 errors. The LLM is abstracted behind an interface so the provider can be swapped without touching business logic.
**Rationale:** Free tier removes cost friction during architecture validation. Key rotation across 7 keys provides enough headroom for extended testing sessions. Abstraction ensures this decision doesn't lock in the architecture.
**Alternatives considered:** Anthropic API (cost during testing), local Ollama (setup overhead, lower quality). Both remain viable long-term options.
**Consequences:** All LLM calls go through `src/core/llm.py`. No layer imports a Gemini SDK directly — they call the abstracted client. When switching providers, only `llm.py` changes. **SDK note:** Machine uses `google-genai` (v1.65.0), NOT the old `google-generativeai`. These are different packages with different APIs.

---

## [DECISION-5] Implementation Language — Python

**Date:** 2026-06-03
**Status:** Settled
**Decision:** Python throughout all layers for the foreseeable future.
**Rationale:** The workspace already uses Python for the browser agent (the most analogous project). Gemini, and AI/ML libraries generally, have first-class Python support. A single language removes build complexity. The GIL concern is real but irrelevant until we hit actual concurrency bottlenecks — which won't happen during voice MVP testing with text input.
**Alternatives considered:** TypeScript for Core/Attention/Voice + Python for Brain. Rejected: two languages, two build systems, more cognitive overhead, no concrete benefit at this stage.
**Consequences:** All `src/` directories contain `.py` files. If real-time concurrency becomes a problem (unlikely before voice layer), revisit with asyncio first before considering a language split.

---

## [DECISION-4] Events Are Replayable

**Date:** 2025-06-03
**Status:** Settled
**Decision:** Every event has a `pending → consumed → archived` lifecycle. Events are never deleted; only archived. The system must be able to reconstruct what happened while the user was away.
**Rationale:** Companions are fundamentally temporal. Things happen while you're gone. Ava should be able to catch the user up. "While you were away, the research finished" is a feature, not a coincidence.
**Alternatives considered:** Simple fire-and-forget events (discard after consumed). Rejected: loses the temporal awareness that makes Ava feel like a companion.
**Consequences:** Event Bus needs persistent storage. Archival needs a retention policy eventually.

---

## [DECISION-3] Four-Way State Separation

**Date:** 2025-06-03
**Status:** Settled
**Decision:** State is split into exactly four distinct stores, never merged:
- **State Store** — what is true *now* (ephemeral facts)
- **Task Registry** — what Ava is *responsible for* (active work)
- **Routing Memory** — what should *influence routing* (persistent attention)
- **Event History** — what *happened* (immutable record)

**Rationale:** Mixing these creates a state machine that nobody can reason about. Each store answers a different question. Keeping them separate makes each individually simple.
**Alternatives considered:** Single "context" object passed around everywhere. Rejected: becomes unmaintainable; loses the ability to reason about each concern independently.
**Consequences:** Every new piece of state must be explicitly assigned to one of the four stores. If it doesn't fit cleanly, something is wrong with the design.

---

## [DECISION-2] Intent Router Is Deterministic First

**Date:** 2025-06-03
**Status:** Settled
**Decision:** The Intent Router v1 must be implemented as deterministic logic (if/else, rule tables), not an LLM. An LLM may be added later for genuinely ambiguous cases only.
**Rationale:** Routing decisions are mostly logical, not linguistic. Deterministic routing is faster, more predictable, and easier to debug. The LLM's intelligence budget should be spent on *what to say*, not *whether to say anything*. The more logic moved out of the LLM, the more natural and consistent the assistant feels.
**Alternatives considered:** Route everything through the LLM. Rejected: too slow, too unpredictable, too expensive.
**Consequences:** Routing logic must be expressible as explicit rules. When a genuinely ambiguous case is found that can't be expressed as a rule, document it — those become the candidates for LLM-assisted routing in v2.

---

## [DECISION-1] Separate Layers, Not a Monolith

**Date:** 2025-06-03
**Status:** Settled
**Decision:** Ava is built as five separate layers (Voice, Vision, Hands, Brain, Attention) communicating through the Event Bus. No layer calls another layer directly.
**Rationale:** Layers have very different operational characteristics. Brain tasks run for hours; Voice responses run in milliseconds. Mixing them creates a system where a slow Brain task blocks a Voice response. The Event Bus decouples them completely.
**Alternatives considered:** Single process with function calls between components. Rejected: doesn't scale to the async nature of Brain tasks; makes Vision and Hands feel like "features" rather than independent capabilities.
**Consequences:** All inter-layer communication goes through events. Direct function calls between layers are a code smell.

---

## Open Decisions

### [OPEN-4] TTS Provider

**Question:** Which TTS for Ava's voice?
**Options:** ElevenLabs, OpenAI TTS, Google TTS, Kokoro (local), Coqui (local).
**Key consideration:** Streaming support is essential. Ava must start speaking before the full response is generated.
**Recommendation (not yet settled):** ElevenLabs for quality; Kokoro as local fallback. Revisit when voice layer begins.

---

### [OPEN-5] STT Provider

**Question:** Which STT for user input?
**Options:** Whisper (local), Deepgram, AssemblyAI, Google STT.
**Key consideration:** Low latency. The user shouldn't feel the gap between speaking and Ava starting to process.
**Recommendation (not yet settled):** Whisper.cpp locally for privacy + speed; Deepgram as cloud option. Revisit when voice layer begins.
