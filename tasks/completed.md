# Completed

> Done items. Keep this for context — future Claude instances can see what was done and how.

---

## [DONE] Phase 5 Milestone 5.1 — ResearchAgent + TASK_RESULT Routing (Session 4, 2026-06-03)

**Tasks closed:** TASK-017, TASK-018

**What was done:**

**TASK-017 — ResearchAgent (`src/brain/agent.py`)**
- Created `src/brain/__init__.py` (package init)
- Implemented `ResearchAgent` class:
  - Constructor registers a Task in TaskRegistry immediately (status RUNNING) — caller has `agent.task` before any async work starts, no race condition
  - `start()` spawns a daemon thread named `research-<task_id[:8]>` and returns immediately to caller
  - `join(timeout)` available for tests and shutdown
  - Background `_run()` calls `llm.generate(query, system=RESEARCH_SYSTEM)`
  - On success: publishes `Event(source=TASK_RESULT, priority=P1, payload={task_id, task_name, result})` to EventBus, then calls `task_registry.complete(task_id, result_event_id=event_id)` linking task → event
  - On failure: calls `task_registry.fail(task_id, error)`, publishes `Event(source=TASK_RESULT, priority=P2, payload={task_id, task_name, error})`
  - Includes `RESEARCH_SYSTEM` prompt: directive for the LLM to be direct, structured, and stop when done
- `test_harness.py` updated:
  - Imports ResearchAgent and threading
  - Subscribes to `EventSource.TASK_RESULT` on boot via `_on_task_result` callback (thread-safe list + lock)
  - `ACKNOWLEDGE_AND_WORK` branch now creates + starts a ResearchAgent instead of doing synchronous work
  - `_drain_results()` called before each REPL prompt — routes each pending result through the router (ANSWER_NOW → print, QUEUE → re-queue)

**TASK-018 — TASK_RESULT routing (`src/attention/router.py`)**
- Added step 5 to the decision tree (between user-event handling and system-P1 handling):
  ```
  5. TASK_RESULT event:
       User SILENT / AFK  → ANSWER_NOW  (surface result immediately)
       User SPEAKING / FOCUSED → QUEUE  (drain when they stop)
  ```
- Updated docstring to reflect 7-step decision tree
- Renumbered old steps 5–6 to 6–7

**`smoke_test.py` additions:**
- Section 9: ResearchAgent full async lifecycle (5 assertions)
  - `__init__` registers task as RUNNING
  - `start()` spawns live daemon thread and returns
  - TASK_RESULT fires within 3s
  - Payload validated (source, priority, task_id, task_name, result fields)
  - `complete()` called with correct `result_event_id`
- Section 9 (error path): 3 assertions
  - `_BrokenLLM` helper (always raises)
  - Error TASK_RESULT event published with `error` key
  - `fail()` called, status=FAILED
- Section 10: TASK_RESULT routing — 4 assertions
  - SILENT → ANSWER_NOW
  - AFK → ANSWER_NOW
  - SPEAKING → QUEUE
  - FOCUSED → QUEUE

**Result: 39/39 PASS** (was 27/27 before this session; +12 new assertions)

**Git commit:** `96b0e8c` — `ava: TASK-017+018 — ResearchAgent + TASK_RESULT routing (39/39 pass)`

---

## [DONE] Phase 3 — Intent Router (Session 2 + Session 3, 2026-06-03)

**Tasks closed:** TASK-009, TASK-010, TASK-011

**What was done:**
- Implemented `src/attention/router.py` — deterministic IntentRouter, full P0–P4 priority enforcement, all 7 RouterActions
- Implemented `classify_duration(text)` class method — heuristic keyword classifier (ASYNC_KEYWORDS → MODERATE, LOOKUP_KEYWORDS → QUICK, else INSTANT)
- Router reads live context from StateStore and RoutingMemory on every call — no stale state
- Clarification flow: sets `awaiting_clarification` in RoutingMemory, non-user events queued until resolved, next user input clears it and returns ANSWER_NOW

**Verified by smoke_test.py:** 7/7 routing scenarios pass.

---

## [DONE] Phase 2 — Core Infrastructure (Session 2, 2026-06-03)

**Tasks closed:** TASK-004, TASK-005, TASK-006, TASK-007, TASK-008

**What was done:**
- `src/core/event_bus.py` — In-memory pub/sub with SQLite persistence. Events never deleted; pending → consumed → archived lifecycle. Reloads non-archived events on startup (replayability per DECISION-4).
- `src/core/state_store.py` — JSON file persistence, get/set/snapshot. Stores ephemeral facts.
- `src/core/task_registry.py` — JSON file persistence, register/complete/fail/get_active. Links completed tasks back to result event IDs.
- `src/core/routing_memory.py` — JSON file persistence, get/set/clear/all. Stores routing-influencing attention state.
- `src/core/llm.py` — GeminiClient using `google-genai` v1.x SDK (NOT the old `google-generativeai`). 7-key pool, rotates on 429/quota errors. Two modes: `generate()` one-shot, `chat()` multi-turn with history management.
- `test_harness.py` — Interactive REPL. Runs the full classify → route → publish → LLM → archive loop. Supports `--mock` flag (added Session 3).

**Key SDK note:** Machine has `google-genai>=1.0.0` (currently 1.65.0). The old `google-generativeai` SDK is NOT installed. All LLM code uses `from google import genai`.

---

## [DONE] Phase 1 — Foundation (Session 2, 2026-06-03)

**Tasks closed:** TASK-001, TASK-002, TASK-003

**What was done:**
- TASK-001: Language decision settled → Python (DECISION-5)
- TASK-002: All core types in `src/core/types.py` — Event, RouterInput, RouterAction, UserState, AssistantState, ExpectedDuration, Task, TaskStatus, RoutingMemoryEntry, StateStoreSnapshot
- TASK-003: All interfaces in `src/core/interfaces.py` — IEventBus, IStateStore, ITaskRegistry, IRoutingMemory, IIntentRouter
- TASK-006: LLM provider decision → Gemini via free API tier, key rotation (DECISION-6)

---

## [DONE] Project Initialization — Session 1 (2025-06-03)

**What was done:**
Created the full Ava project structure from scratch, compiling product vision and technical architecture documents into a Claude-continuable project.

**Files created:**
- `README.md` — Session entry point, orientation for Claude instances
- `PRODUCT_VISION.md` — Full product vision document
- `ARCHITECTURE.md` — Complete technical architecture
- `PROJECT_PLAN.md` — Phased roadmap with milestones
- `DECISIONS.md` — Settled and open architecture decisions
- `CONTRIBUTING.md` — Session protocol for Claude instances
- `docs/intent-router.md` — Deep dive: routing logic, actions, decision tree
- `docs/event-bus.md` — Deep dive: event lifecycle, pub/sub, history
- `docs/state-management.md` — Deep dive: four-way state separation
- `docs/queue-system.md` — Deep dive: immediate and background queues
- `tasks/backlog.md` — 19 tasks defined across all phases
- `tasks/in-progress.md` — Session log established
- `tasks/completed.md` — This file
- `src/` — Placeholder structure for all six layers

**Project state after this:** Phase 1, Milestone 1.1 complete. No code written. Architecture fully documented. Ready for TASK-001.
