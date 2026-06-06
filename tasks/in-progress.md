# In Progress

> What is actively being worked on. Update this at the start and end of every session.

---

## Session Log

### Session 4 — 2026-06-03

**Goal:** TASK-017 (ResearchAgent) + TASK-018 (TASK_RESULT routing) + harness integration.

**Startup checks:**
- Gemini quota: still 0/7 keys working — continued with `--mock`.
- Debug scripts kept (`ping_test.py`, `api_test.py`, `key_test.py`) — quota not yet reset.

**What happened:**

**TASK-017 — `src/brain/agent.py` (ResearchAgent)**
- Created `src/brain/__init__.py`
- Implemented `ResearchAgent`:
  - Registers its Task in TaskRegistry immediately in `__init__` (RUNNING) — no race condition between caller and thread
  - `start()` spawns a named daemon thread (`research-<task_id[:8]>`) and returns immediately
  - `join(timeout)` for tests/shutdown
  - `_run()` in the background thread: calls `llm.generate(query, system=RESEARCH_SYSTEM)`, publishes `TASK_RESULT` event on success (P1, payload={task_id, task_name, result}), calls `task_registry.complete()` linking task→event; on failure calls `fail()` and publishes a P2 error event
  - `RESEARCH_SYSTEM` prompt baked in — direct, structured, no filler

**TASK-018 — Router update**
- Added step 5 to IntentRouter decision tree:
  `TASK_RESULT + user SILENT/AFK → ANSWER_NOW`
  `TASK_RESULT + user SPEAKING/FOCUSED → QUEUE`
- Sits between user-event handling (step 4) and system-P1 handling (step 6)

**Harness update (`test_harness.py`)**
- Subscribes to `TASK_RESULT` events at boot via thread-safe callback (`_on_task_result`)
- `ACKNOWLEDGE_AND_WORK` now creates a `ResearchAgent` and calls `start()` — fully async, harness stays interactive
- `_drain_results()` called at the top of each REPL loop — routes each pending result (ANSWER_NOW → print, QUEUE → re-queue)

**smoke_test.py additions (+12 assertions)**
- Section 9: ResearchAgent lifecycle — init, start, TASK_RESULT fires, payload structure, complete() linked
- Section 9 (error path): BrokenLLM helper, error event published, fail() called
- Section 10: TASK_RESULT routing — SILENT→ANSWER_NOW, AFK→ANSWER_NOW, SPEAKING→QUEUE, FOCUSED→QUEUE

**Result: 39/39 PASS**
**Git commit:** `96b0e8c`

**Status at end of session:**
- Phases 1–3: Complete and verified ✅
- Phase 5 (Brain): Milestone 5.1 complete ✅ — ResearchAgent + routing done
- Phase 4 (Voice): Blocked on STT/TTS decisions — not started
- Phase 6–9: Not started

---

## Currently Active Tasks

*(None in-flight. Next: TASK-012 Queue Drain on User-Idle.)*

---

## Next Session Should

1. Check Gemini quota first: `python key_test.py`. If ≥1 key works → delete debug scripts (`ping_test.py`, `api_test.py`, `key_test.py` and their `*_out.txt`/`*_err.txt` files).
2. Pull **TASK-012: Queue Drain on User-Idle** from backlog.
   - Current harness drains only when user hits Enter (top of REPL loop). Real drain = detect user going SILENT and surface results without waiting for input.
   - Likely approach: run a background "drain" thread that sleeps 500ms, checks for pending results, and prints to terminal when user is idle.
   - Key challenge: printing from a background thread while `input()` is blocking on the main thread. Options: non-blocking input (select/msvcrt), replace input() with readline on a secondary thread, or restructure the REPL as async.

### Session 3 — 2026-06-03

**Goal:** Smoke test the infrastructure loop end-to-end and start Phase 5 (Brain Layer).

**What happened:**
- Read all existing code. Found two bugs immediately.
- **BUG FIX:** `src/core/state_store.py` — `Optional` was used in `__init__` signature but never imported from `typing`. Fixed.
- **BUG FIX:** `requirements.txt` — listed `google-generativeai` (old SDK, not installed). Updated to `google-genai>=1.0.0` (what's actually on the machine: v1.65.0).
- **Gemini API quota exhausted:** All 7 keys returned HTTP 429. The SDK's internal retry loop caused the 30s+ hangs seen in the previous session. Free tier daily quota was hit by Session 2 testing.
- **Decision:** Don't block on quota. Add a MockLLMClient with identical interface, run smoke test with it, continue building.
- **Added `src/core/mock_llm.py`** — MockLLMClient. Identical interface to GeminiClient (generate + chat). Returns canned responses. No API calls. Used for testing when quotas are exhausted.
- **Updated `test_harness.py`** — Added `--mock` flag. `python test_harness.py --mock` runs with MockLLMClient.
- **Added `smoke_test.py`** — 27-assertion automated test suite. Tests: all imports, 4 store boots, 7 routing scenarios, duration classifier, MockLLM interface, EventBus full lifecycle, full synthetic turn, TaskRegistry, RoutingMemory.
- **Smoke test result: 27/27 PASS.** All infrastructure is wired correctly.
- Added debug scripts (`ping_test.py`, `api_test.py`, `key_test.py`) during quota investigation — these can be deleted when quota resets.
- Updated all task/project docs to reflect true current state.

**Decisions made:**
- MockLLMClient added as a first-class testing tool (not a hack). Will stay in the codebase.
- Real Gemini testing deferred until quotas reset (overnight).

**Status at end of session:**
- Phases 1–3: Complete and verified ✅
- Phase 4 (Voice): Blocked on STT/TTS provider decisions — not started
- Phase 5 (Brain): Not started — this is the next target
- Phase 6–9: Not started

---

### Session 2 — 2026-06-03

**Goal:** Implement everything from types through to a working test harness.

**What happened:**
- Settled all open decisions (language → Python, LLM → Gemini, implementation approach)
- Wrote `src/core/types.py`, `src/core/interfaces.py`
- Wrote `src/core/event_bus.py`, `src/core/state_store.py`, `src/core/task_registry.py`, `src/core/routing_memory.py`
- Wrote `src/core/llm.py` (GeminiClient with 7-key rotation)
- Wrote `src/attention/router.py` (deterministic IntentRouter, all 7 actions)
- Wrote `test_harness.py` (interactive REPL)
- Discovered machine has `google-genai` v1.x (NOT `google-generativeai`) — fixed LLM client accordingly
- Attempted smoke test — hung due to Gemini API quota exhaustion (all 7 keys 429)
- Session ended without confirmed passing test

**Decisions made:** DECISION-5 (Python), DECISION-6 (Gemini), DECISION-7 (EventBus = in-memory + SQLite, settled informally)

---

### Session 1 — 2025-06-03

**What happened:** Project initialized. Full documentation structure created from product vision and architecture design notes.

**Completed this session:**
- Created full project folder structure
- Wrote README.md, PRODUCT_VISION.md, ARCHITECTURE.md, PROJECT_PLAN.md, DECISIONS.md, CONTRIBUTING.md
- Wrote docs/intent-router.md, docs/event-bus.md, docs/state-management.md, docs/queue-system.md
- Wrote tasks/backlog.md, tasks/in-progress.md, tasks/completed.md
- Added src/ placeholder READMEs

**Status:** Phase 1, Milestone 1.1 complete.
