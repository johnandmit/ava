# Project Plan

> The roadmap. This is a living document — update it as work completes and priorities shift.
> Last updated: Session 8, 2026-06-05.

---

## Phases Overview

| Phase | Name | Goal | Status |
|-------|------|------|--------|
| 1 | Foundation | Architecture, data structures, core interfaces | ✅ Complete |
| 2 | Core Infrastructure | Event Bus, State Store, Task Registry, Routing Memory, LLM client | ✅ Complete |
| 3 | Intent Router | Deterministic routing logic, all actions, smoke tested | ✅ Complete |
| 4 | Voice Layer | STT → LLM → TTS pipeline working end-to-end | ⬜ Blocked (provider decisions pending) |
| 5 | Brain Layer | Research agent, task delegation, async results | 🔵 In Progress |
| 6 | Vision Layer | Screen awareness, game state detection | ✅ Complete |
| 7 | Hands Layer | App control, browser automation | ✅ Complete |
| 8 | Memory Layer | Persistent episodic memory, session injection | 🔵 In Progress |
| 9 | Integration | All layers connected through Event Bus | ✅ Complete |
| 10 | UI | Desktop interface — AVA, Tasks, Cron, Connections, History, Settings, Notifications | ⬜ Not Started |
| 11 | Polish | Personality, latency tuning, edge cases | ⬜ Not Started |

---

## Phase 1 — Foundation ✅ Complete

**Milestone 1.1 — Project Setup** ✅
- [x] Full documentation structure (README, PRODUCT_VISION, ARCHITECTURE, PROJECT_PLAN, DECISIONS, CONTRIBUTING)
- [x] docs/ deep-dives: intent-router, event-bus, state-management, queue-system
- [x] tasks/ structure: backlog, in-progress, completed

**Milestone 1.2 — Data Structure Definitions** ✅
- [x] `Event` type — id, source, priority, payload, state, timestamps
- [x] `RouterInput` type — source, priority, expected_duration, user_state, assistant_state
- [x] `RouterAction` enum — ANSWER_NOW, WAIT_FOR_RESULT, ACKNOWLEDGE_AND_WORK, QUEUE, INTERRUPT, CLARIFY, ASSUME, DISCARD
- [x] `UserState` enum — speaking, silent, afk, focused
- [x] `AssistantState` enum — speaking, waiting, clarifying
- [x] `ExpectedDuration` enum — instant, quick, short, moderate, long
- [x] `Task`, `TaskStatus`, `RoutingMemoryEntry`, `StateStoreSnapshot` types
- [x] All types in `src/core/types.py`

**Milestone 1.3 — Interface Contracts** ✅
- [x] `IEventBus` — publish, subscribe, mark_consumed, archive, get_pending, get_history
- [x] `IStateStore` — get, set, snapshot
- [x] `ITaskRegistry` — register, update, complete, fail, get_active, get_all, get
- [x] `IRoutingMemory` — get, set, clear, all
- [x] `IIntentRouter` — route: RouterInput → RouterAction
- [x] All interfaces in `src/core/interfaces.py`

---

## Phase 2 — Core Infrastructure ✅ Complete

**Milestone 2.1 — Event Bus** ✅
- [x] In-memory pub/sub with SQLite persistence
- [x] Event lifecycle: pending → consumed → archived
- [x] Events never deleted from SQLite (replayability, DECISION-4)
- [x] Reload non-archived events on startup
- [x] `get_history()` with filtering by source, priority, state
- [x] Verified by smoke_test.py

**Milestone 2.2 — State Store** ✅
- [x] get/set for current-state values
- [x] snapshot() — full state dump
- [x] JSON file persistence (write-on-change)
- [x] Verified by smoke_test.py

**Milestone 2.3 — Task Registry** ✅
- [x] register() → creates RUNNING Task, returns it
- [x] complete() → links to result_event_id
- [x] fail() → records error
- [x] get_active() → all RUNNING tasks
- [x] JSON file persistence
- [x] Verified by smoke_test.py

**Milestone 2.4 — Routing Memory** ✅
- [x] get/set/clear/all
- [x] JSON file persistence (survives restarts)
- [x] Verified by smoke_test.py

**Milestone 2.5 — LLM Client** ✅
- [x] GeminiClient using `google-genai` v1.x SDK (NOT `google-generativeai`)
- [x] 7-key pool, auto-rotates on 429/quota errors
- [x] generate() — one-shot
- [x] chat() — multi-turn with history management
- [x] MockLLMClient (`src/core/mock_llm.py`) — identical interface, no API calls

---

## Phase 3 — Intent Router ✅ Complete

**Milestone 3.1 — Router Core** ✅
- [x] Deterministic routing — all 7 actions implemented
- [x] Reads live context from StateStore and RoutingMemory on every call
- [x] classify_duration() heuristic for user text
- [x] Clarification flow — sets RoutingMemory, clears on next user input

**Milestone 3.2 — Priority System** ✅
- [x] P0 → always INTERRUPT
- [x] P4 → always DISCARD
- [x] P1 system event: QUEUE if user/assistant speaking, INTERRUPT if idle
- [x] P2/P3 system events → QUEUE

**Milestone 3.3 — Test Harness** ✅
- [x] Interactive REPL: type → classify → route → LLM → archive
- [x] `--mock` flag for API-free testing
- [x] smoke_test.py: 27/27 assertions pass

---

## Phase 4 — Voice Layer ⬜ Blocked

**Blocked on:** Provider decisions for STT ([OPEN-5]) and TTS ([OPEN-4]).

**What's ready when unblocked:**
- GeminiClient exists for the conversation LLM step
- System prompts exist in test_harness.py (need extracting to src/voice/prompts.py)
- StateStore already has user_state / assistant_state fields
- EventBus ready to receive USER_SPEECH events

**Next action:** Settle [OPEN-4] and [OPEN-5] in DECISIONS.md, then start TASK-013.

---

## Phase 5 — Brain Layer 🔵 In Progress

**Goal:** Ava can delegate long-running work and be notified when it's complete.

**Milestone 5.1 — Research Agent** ✅ Complete
- [x] `src/brain/agent.py` — ResearchAgent class
- [x] Registers in TaskRegistry on start
- [x] Publishes TASK_RESULT event to EventBus on complete
- [x] Runs in thread (async from test harness)

**Milestone 5.2 — TASK_RESULT Routing** ✅ Complete
- [x] Router handles EventSource.TASK_RESULT
- [x] Surfaces to user when idle, queues when busy

**Milestone 5.3 — Queue Drain** ✅ Complete
- [x] `_in_chat` flag blocks queue drain during active reply
- [x] `_enqueue_or_surface_result()` — queues when busy, surfaces when idle
- [x] `_surface_result()` — surfaces a single TASK_RESULT to chat + extracts memory
- [x] `_drain_queue()` — 1 result: surface directly; 2+: LLM "while you were away" summary
- [x] Memory extracted for each result in background after drain
- [x] See TASK-012

---

## Phase 6 — Vision Layer ✅ Complete

- [x] `src/vision/capture.py` — ScreenCapture (mss + Pillow, configurable scale)
- [x] `src/vision/analyzer.py` — VisionAnalyzer (Gemini vision, structured JSON output)
- [x] `src/vision/watcher.py` — VisionWatcher (background thread, RoutingMemory-driven enable/disable)
- [x] `src/ui/server.py` — `_handle_vision_obs()`, `handle_vision_toggle()`, Vision panel wired
- [x] `src/ui/static/index.html` — Vision panel (toggle, context, interval, obs log)

---

## Phase 7 — Hands Layer ✅ Complete

- [x] `src/hands/executor.py` — HandsExecutor (type/click/scroll/window/app control via pyautogui + pygetwindow)
- [x] `src/hands/planner.py` — HandsPlanner (LLM intent → JSON action plan)
- [x] `src/hands/__init__.py`
- [x] `src/ui/server.py` — `handle_hands_command()`, `handle_get_windows()`, Hands panel wired
- [x] `src/ui/static/index.html` — Hands panel (command, confirmed, plan preview, result cards, window chips)

---

## Phase 8 — Memory Layer ✅ Complete

**Goal:** Ava remembers facts about the user across sessions. Session start injects relevant context automatically.

**Design doc:** `docs/memory.md`

**Architecture summary:**
- Three distinct memory types: Working (session-only, Gemini native), Episodic (SQLite + embeddings, this phase), Routing (session-only, Intent Router)
- The Event Bus is not memory — Memory Writer subscribes to it as a read-only consumer
- All persistent memory lives in SQLite. One record per discrete fact, not per conversation
- Embeddings via Gemini `text-embedding-004` — write-time only, query embedding at read time
- Memory Writer is fire-and-forget background thread — never in the critical path

---

**Milestone 8.1 ✅ Complete — SQLite Schema and Embedding Store** ✅ Complete
- [ ] Create `src/memory/store.py`
- [ ] Schema: `memories` table — id, content, source, session_id, embedding (BLOB), timestamp, last_recalled, recall_count, tags (JSON), pinned (int)
- [ ] `embed(text) → list[float]` — Gemini `text-embedding-004`, task_type=RETRIEVAL_DOCUMENT
- [ ] `embed_query(text) → list[float]` — task_type=RETRIEVAL_QUERY
- [ ] `write(content, source, session_id, tags) → id` — embeds and inserts record
- [ ] `retrieve(query, top_k=5, threshold=0.75) → list[dict]` — cosine similarity; pinned records always included regardless of score
- [ ] `update_recall(id)` — bumps last_recalled timestamp and recall_count
- [ ] `pin(id)` / `unpin(id)` / `delete(id)` — user control operations
- [ ] See TASK-025

**Milestone 8.2 ✅ Complete — Memory Writer** ✅ Complete
- [ ] Create `src/memory/writer.py` — MemoryWriter class
- [ ] Subscribes to Event Bus as read-only consumer (never publishes)
- [ ] Receives turn-completion signals from Voice layer
- [ ] **Explicit trigger detection:** keyword match for "remember that", "my name is", "I prefer", etc. → immediate write, source=`explicit`
- [ ] **End-of-turn extraction:** lightweight Flash model call with extraction prompt → returns JSON array of discrete fact strings → one record per string, source=`conversation`
- [ ] Extraction prompt guards: only future-relevant facts; no task instructions; no conversation-only context
- [ ] Runs fire-and-forget in background thread — never blocks conversation
- [ ] See TASK-026

**Milestone 8.3 ✅ Complete — Session Start Injection** ✅ Complete (text UI; Voice pending Phase 4)
- [x] `store.session_context(query, top_k=5)` — recency + semantic, deduplicated
- [x] `store.format_context_block(records)` — "What you know about this user: ..."
- [x] Injected into LLM system prompt on every `handle_chat()` call
- [ ] Voice layer injection via `session.send_realtime_input()` — pending Phase 4
- [x] See TASK-027

**Milestone 8.4 ✅ Complete — Mid-Session Topic Triggers** ✅ Complete (text UI; Voice pending Phase 4)
- [x] `store.mid_session_context(text, top_k=3)` — regex extracts capitalized proper nouns, SQL LIKE search per entity
- [x] Merged into `memories` list in `handle_chat()` (dedup by id)
- [x] Combined block injected into system prompt alongside session_context results
- [ ] Voice layer keyword injection — pending Phase 4
- [x] See TASK-027

**Milestone 8.5 ✅ Complete — Orchestrator Context Injection** ✅ Complete
- [ ] When Orchestrator delegates task to Brain agent, include condensed memory summary in task context
- [ ] `user_context` block: name, active project, relevant preferences scoped to the task
- [ ] Orchestrator runs session-start-style query scoped to task description — not full memory set
- [ ] Brain agents never query memory directly; context arrives with each task
- [ ] See TASK-025

**Milestone 8.6 ✅ Complete — TTL and Pinning** ✅ Complete
- [ ] Flag records with `recall_count = 0` after 90 days as TTL candidates
- [ ] Surface candidates in History/Memory tab for user review — no automatic deletion
- [ ] `pinned = 1` records excluded from TTL, always loaded regardless of similarity score
- [ ] Hard delete on user action: remove record and embedding
- [ ] See TASK-034

---

## Phase 9 — Integration ✅ Complete

**Test file:** `integration_test.py` — run with `python integration_test.py`

**Scenarios implemented (7/7 pass, 45 checks):**
- [x] Vision → RoutingMemory → Router: P1 VISION interrupts when idle, queues when speaking
- [x] Brain → TaskRegistry → EventBus → Router: research request routes to ACKNOWLEDGE_AND_WORK, agent completes, result surfaces
- [x] TASK_RESULT queued while speaking → drain: result queues during speech, surfaces on silence; multi-result queue depth verified
- [x] P0 always interrupts across all 12 user/assistant state combos; P4 always discards
- [x] Session reconnect: stale `awaiting_clarification` blocks non-user events; user input clears it; persistence across restart verified
- [x] Memory injection at session start: explicit trigger → MemoryStore write → session_context + mid_session_context retrieval
- [x] Full end-to-end pipeline: user → classify → route → agent → TASK_RESULT → queue → drain → MemoryWriter → StateStore snapshot → EventBus history (11 steps)

---

## Phase 10 — UI ⬜ Not Started

**Blocked on:** [OPEN-6] UI Technology decision. Must be settled before any UI code is written.

**Goal:** A desktop interface the user can glance at, configure from, and monitor Ava's state and history through. Voice is primary; the UI is the window into what's happening.

See `docs/ui.md` for the full specification of all seven pages.

**Milestone 10.0 — Technology Decision** ✅ Complete
- [x] Settled as DECISION-9: FastAPI + WebSocket + plain HTML/CSS/JS
- [x] Transport layer: WebSocket (`/ws`) for real-time push; REST (`GET /`) serves the SPA
- [x] Scaffolded: `src/ui/` directory, `server.py`, `static/index.html`
- [x] [OPEN-6] closed

**Milestone 10.1 — AVA Page (MVP core loop)** ✅ Complete
- [x] Mic button — toggle mode, visual states (idle / recording / processing / speaking)
- [x] Orb presence animation — idle (purple), listening (green pulse), thinking (blue breath), speaking (purple pulse)
- [x] **Thinking/processing state** — `orb.thinking` CSS + `assistant_typing` handler wires it; header dot goes blue
- [x] Streaming text output — markdown rendered (marked.js), syntax highlighting (highlight.js), auto-scroll
- [x] State Store reads: user_speaking, ava_speaking
- [x] STT: browser Web Speech API, toggle via mic button
- [x] TTS: browser SpeechSynthesis + server edge-tts (both wired to orb state)
- [x] See TASK-029

**Milestone 10.2 — Settings Page (API keys)** ✅ Complete
- [x] Gemini key pool: add key (runtime session), view count, masked key list
- [x] Theme toggle: light/dark with localStorage persistence
- [x] Voice selection: TTS backend + voice dropdown + preview button
- [x] See TASK-030

**Milestone 10.3 — Tasks Page** ✅ Complete
- [x] Task list from Task Registry — status badges: running / completed / failed
- [x] Filter bar: All / Running / Done / Failed
- [x] Live elapsed timer for running tasks (1s interval, `data-started`)
- [x] Spinning ⟳ indicator on running rows
- [x] Timestamps and duration for completed tasks
- [x] See TASK-031

**Milestone 10.4 — Notifications Page** ✅ Complete
- [x] Read feed of events from Event Bus
- [x] Priority badge (P0/P1/P2) per notification
- [x] Dismiss, mark as read, filter by source
- [x] Unread count badge in status bar
- [x] See TASK-032

**Milestone 10.5 — AVA Page (full scope)** ⬜ Post-MVP
- [ ] Image rendering inline
- [ ] Document viewer (Markdown, PDF, plain text)
- [ ] Tool-use visibility chips ("searching the web…")
- [ ] Context / memory indicator (what was injected this session)
- [x] Code blocks with syntax highlighting ← already done
- [x] Text input fallback ← already done
- [ ] See TASK-033

**Milestone 10.6 — History / Memory Page** 🔵 Partial
- [x] Recalled facts panel: list, edit, delete, pin/unpin
- [x] TTL candidate review (records flagged after 90 days)
- [ ] Past conversation list with session summaries ← no session store yet
- [ ] Export (SQLite dump or JSON)
- [ ] See TASK-034

**Milestone 10.7 — Cron Page** ⬜ Blocked
- [ ] Requires Scheduler component (TASK-023)
- [ ] See TASK-035

**Milestone 10.8 — Connections Page** ⬜ Blocked
- [ ] Requires Integration Registry (TASK-024)
- [ ] See TASK-036

---

## Phase 11 — Polish ⬜ Not Started

- [ ] Ava's personality — does she sound right? Tune system prompts.
- [ ] Latency profiling — where are the slow points?
- [ ] Clarification timeout → ASSUME flow
- [ ] Multiple simultaneous active tasks
- [ ] Error recovery — what happens when an agent fails silently?
- [ ] Session drop detection and reconnection (Voice layer)
- [ ] Interrupt handling — duck-and-replay (Voice layer)

---

## Key Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Gemini free quota limits testing velocity | Slow iteration | MockLLMClient in place. Quotas reset daily. Use mock for infrastructure, real API for personality/quality testing. |
| Routing logic gets too complex | Router becomes unmaintainable | Keep router deterministic. Document every new case. Add LLM routing only for genuinely ambiguous inputs. |
| State Store becomes the source of truth for everything | State machine instead of companion | Strictly enforce four-way separation: State / Tasks / Routing / History |
| TTS latency makes Ava feel slow | Breaks the "instant" illusion | Stream TTS. Start speaking before full response is ready. |
| Events get lost between layers | Silent failures | Strict event state machine. Events never deleted, only archived. |
| Brain tasks fail silently | User thinks Ava forgot | Task Registry enforces completion. Add timeout monitoring. |
| UI technology mismatch | Rich animations (waveform, streaming) are hard in wrong framework | Settle [OPEN-6] before writing any UI code. |
| Memory extraction adds latency | User notices pause after every turn | Writer runs fire-and-forget in a background thread. Never in the critical path. |
| Misextracted facts pollute memory | Ava "remembers" wrong things | User can edit or delete any record via History/Memory tab. Extraction prompt is conservative by design. |
| Embedding API adds cost at scale | Expensive at high turn count | End-of-turn extraction only; threshold filtering avoids storing low-value facts. Embeddings are small (768 floats). |


---

## Session 12 — 2026-06-05

**Completed: Phase 10 core milestones**

- DECISION-9 added to DECISIONS.md — [OPEN-6] UI Technology formally closed (FastAPI + WebSocket + plain HTML/CSS/JS)
- **10.0** — Technology decision settled, TASK-028 retroactively complete
- **10.1** — Orb thinking state (the spec's "non-negotiable"): `orb.thinking` CSS added (blue breathing pulse), wired into `assistant_typing` handler. Orb now cycles idle → listening (green) → thinking (blue) → speaking (purple) → idle correctly. `setOrbState()` + `setAvaDot()` + `syncDotFromState()` functions implemented.
- **10.1** — Header Ava status dot added (colour-coded: idle=green, user=amber, thinking=cyan, speaking=purple, error=red). Wired to all state transitions including mic, TTS play/end, disconnect, and state_update events.
- **10.1** — Header running task count badge (yellow pill "N running") — wired to `system_state.active_tasks` and `renderTaskPage`. Clicks navigate to Tasks page.
- **10.2** — Settings: API key add (runtime session add, `add_key` WS action → `handle_add_key` server handler → `key_added` response → masked key list rendered in UI)
- **10.2** — Settings: Light/dark theme toggle with localStorage persistence (`body.light` CSS vars, `applyTheme()` + `restoreTheme()`)
- **10.3** — Tasks page: filter bar (All / Running / Done / Failed) with active pill highlight
- **10.3** — Tasks page: live elapsed timer for running tasks (`data-started` attrs + 1s `setInterval`), ⟳ spinner on running rows
- **10.4** — Notifications: P0/P1/P2 priority badges on each item

**Audit:** 60/60 pass (no regressions)

**Open:**
- Phase 4 — Voice layer (blocked on OPEN-4, OPEN-5)
- Phase 10.5 — Tool-use chips, image rendering, memory context indicator (post-MVP)
- Phase 10.6 — Conversation history list (no session store built yet), export
- Phase 10.7 — Cron page (blocked on TASK-023 Scheduler)
- Phase 10.8 — Connections page (blocked on TASK-024 Integration Registry)
- Phase 11 — Personality, latency, edge cases

---

## Session 11 — 2026-06-05

**Completed:**
- Phase 9 complete: `integration_test.py` — 7 scenarios, 45 checks, all pass
  - Scenario 1: Vision → RoutingMemory → Router (P1 interrupt vs queue)
  - Scenario 2: Brain → TaskRegistry → EventBus → Router (full async task flow)
  - Scenario 3: Queue drain (result queues while speaking, surfaces on silence)
  - Scenario 4: P0/P4 invariants (12 state combos for P0, 4 for P4)
  - Scenario 5: Session reconnect / stale RoutingMemory (persistence verified)
  - Scenario 6: Memory injection at session start (explicit write + retrieval)
  - Scenario 7: Full 11-step end-to-end pipeline
- audit.py still 60/60

**Open:**
- Phase 4 — Voice layer (blocked on OPEN-4, OPEN-5)
- Phase 10 — UI polish
- Phase 11 — Personality, latency, edge cases

---

## Session 10 — 2026-06-05

**Completed:**
- UI fix: `marked.js` + `highlight.js` CDNs added to `<head>` — assistant messages now render full markdown with syntax-highlighted code blocks
- UI fix: `updateKeyCountDisplay()` function defined (was called but missing) — key count badge in header now live
- UI fix: `updateKeyCountDisplay()` called in `connected` handler — key count populates immediately on session start, not only on `system_state` poll
- UI fix: `appendMsg()` uses `marked.parse()` for assistant role, `esc()+<br>` for user — no regression on user messages
- CSS: `.msg-md` prose styles + `.key-status-ok/err` classes added
- All 60 audit checks still passing; server boots and serves correct HTML

**Open:**
- Phase 4 — Voice layer (blocked on STT/TTS provider decisions: OPEN-4, OPEN-5)
- Phase 9 — Integration smoke tests (all layers end-to-end)
- Phase 11 — Personality tuning, latency, edge cases

---

## Session 9 — 2026-06-05

**Completed:**
- Phase 8.5 fully wired: server.py both ResearchAgent spawns now receive user_context
- Speech prompts: server.py and test_harness.py both import from src/voice/prompts.py
- Phase 8.6: TTL review Memory panel in index.html, WebSocket handlers in server.py
- PROJECT_PLAN.md corrected: 8.1, 8.2, 8.5, 8.6 marked complete

**Open:**
- Phase 4 — Voice layer (blocked on STT/TTS provider decisions: OPEN-4, OPEN-5)
- Phase 9 — Integration smoke tests (all layers end-to-end)
- Phase 10 — Desktop UI polish
- Phase 11 — Personality tuning, latency, edge cases
