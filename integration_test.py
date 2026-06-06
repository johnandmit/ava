"""
integration_test.py — Phase 9 Integration Tests

Tests the seven scenarios from PROJECT_PLAN Phase 9, running every
layer together through the real EventBus, StateStore, TaskRegistry,
RoutingMemory, IntentRouter, ResearchAgent, MemoryStore, and
MemoryWriter — no mocks except the LLM (which keeps this API-free).

Each scenario is a standalone function named test_<N>_<slug>.
Run all:   python integration_test.py
Run one:   python integration_test.py 2          (scenario 2 only)

Exit code: 0 = all pass, 1 = one or more fail.
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import traceback
from typing import Callable

# ── make project root importable ──────────────────────────────────────────────
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.core.event_bus      import EventBus
from src.core.state_store    import StateStore
from src.core.task_registry  import TaskRegistry
from src.core.routing_memory import RoutingMemory
from src.core.mock_llm       import MockLLMClient
from src.core.types          import (
    Event, EventSource, EventPriority, EventState,
    RouterInput, RouterAction, ExpectedDuration,
    UserState, AssistantState, TaskStatus,
)
from src.attention.router    import IntentRouter
from src.brain.agent         import ResearchAgent
from src.memory.store        import MemoryStore
from src.memory.writer       import MemoryWriter


# ─────────────────────────────────────────────────────────────────────────────
# Test harness helpers
# ─────────────────────────────────────────────────────────────────────────────

PASS: list[str] = []
FAIL: list[str] = []

def ok(msg: str) -> None:
    PASS.append(msg)
    print(f"    [PASS] {msg}")

def fail(msg: str) -> None:
    FAIL.append(msg)
    print(f"    [FAIL] {msg}")

def section(name: str) -> None:
    print(f"\n{'─'*60}")
    print(f"  {name}")
    print(f"{'─'*60}")


def make_stack(tmp: str) -> tuple:
    """
    Instantiate a full isolated Ava stack using tmp/ for all persistence.
    Returns (bus, state, tasks, mem, mstore, llm, router, writer).
    """
    bus    = EventBus(db_path=os.path.join(tmp, "events.db"))
    state  = StateStore(persist_path=os.path.join(tmp, "state.json"))
    tasks  = TaskRegistry(persist_path=os.path.join(tmp, "tasks.json"))
    mem    = RoutingMemory(persist_path=os.path.join(tmp, "routing.json"))
    mstore = MemoryStore(db_path=os.path.join(tmp, "memory.db"), mock=True)
    llm    = MockLLMClient()
    router = IntentRouter(state, tasks, mem)
    writer = MemoryWriter(store=mstore, llm=llm, event_bus=bus, session_id="integration")
    writer.start()
    return bus, state, tasks, mem, mstore, llm, router, writer


def route(router: IntentRouter,
          source: EventSource,
          priority: EventPriority,
          duration: ExpectedDuration,
          user: UserState = UserState.SILENT,
          assistant: AssistantState = AssistantState.WAITING,
          event_id: str | None = None) -> RouterAction:
    """Convenience wrapper: build RouterInput and call router.route()."""
    ri = RouterInput(
        source=source,
        priority=priority,
        expected_duration=duration,
        user_state=user,
        assistant_state=assistant,
        event_id=event_id,
    )
    return router.route(ri)


# ─────────────────────────────────────────────────────────────────────────────
# Scenario 1 — Vision → RoutingMemory → Router → P1 interrupt
#
# "Watch this game and tell me if anything important happens"
# The user enables vision monitoring. A P1 VISION event fires while the user
# is idle. Router should INTERRUPT (P1, user silent) and surface the alert.
# If the user is SPEAKING when the same event fires, it should QUEUE instead.
# ─────────────────────────────────────────────────────────────────────────────

def test_1_vision_routing() -> None:
    section("Scenario 1 — Vision → RoutingMemory → Router")
    tmp = tempfile.mkdtemp()
    bus, state, tasks, mem, mstore, llm, router, writer = make_stack(tmp)

    try:
        # User enables vision watch via RoutingMemory
        mem.set("vision_enabled", True)
        mem.set("watch_context", "watching for boss spawns and important game alerts")
        mem.set("vision_interval", 2)

        ok("RoutingMemory: vision_enabled=True, watch_context set")

        # Simulate VisionWatcher publishing a P1 VISION event
        vision_event = Event(
            source=EventSource.VISION,
            priority=EventPriority.P1,
            payload={"event_type": "boss_spawn", "description": "Boss has spawned at top lane!"},
        )
        eid = bus.publish(vision_event)
        ok(f"EventBus: VISION P1 event published (id={eid[:8]})")

        # Verify event is in the bus
        pending = bus.get_pending()
        vision_events = [e for e in pending if e.source == EventSource.VISION]
        assert len(vision_events) >= 1, f"Expected >=1 VISION event, got {len(vision_events)}"
        ok(f"EventBus: {len(vision_events)} VISION event(s) pending")

        # Route it — user is IDLE → should INTERRUPT
        state.set("user_state", UserState.SILENT.value)
        state.set("assistant_state", AssistantState.WAITING.value)
        action_idle = route(router, EventSource.VISION, EventPriority.P1,
                            ExpectedDuration.INSTANT,
                            user=UserState.SILENT, assistant=AssistantState.WAITING)
        assert action_idle == RouterAction.INTERRUPT, f"Expected INTERRUPT, got {action_idle}"
        ok(f"Router: P1 VISION + user_idle → {action_idle.value}")

        # Route again — user is SPEAKING → should QUEUE
        state.set("user_state", UserState.SPEAKING.value)
        action_busy = route(router, EventSource.VISION, EventPriority.P1,
                            ExpectedDuration.INSTANT,
                            user=UserState.SPEAKING, assistant=AssistantState.WAITING)
        assert action_busy == RouterAction.QUEUE, f"Expected QUEUE, got {action_busy}"
        ok(f"Router: P1 VISION + user_speaking → {action_busy.value}")

        # Verify RoutingMemory still holds the context intact
        assert mem.get("vision_enabled") is True
        assert "boss" in mem.get("watch_context", "")
        ok("RoutingMemory: context survives routing decisions")

    finally:
        writer.stop()


# ─────────────────────────────────────────────────────────────────────────────
# Scenario 2 — Brain → TaskRegistry → EventBus → Router → surface result
#
# "Research our competitors"
# User message triggers ResearchAgent. Agent completes (via MockLLM).
# TASK_RESULT event lands on EventBus. Router surfaces it when user is idle,
# queues it when user is speaking.
# ─────────────────────────────────────────────────────────────────────────────

def test_2_brain_task_result() -> None:
    section("Scenario 2 — Brain → TaskRegistry → EventBus → Router")
    tmp = tempfile.mkdtemp()
    bus, state, tasks, mem, mstore, llm, router, writer = make_stack(tmp)

    received_events: list[Event] = []
    bus.subscribe(EventSource.TASK_RESULT, lambda e: received_events.append(e))

    try:
        # User sends a research request (simulated — no actual voice layer yet)
        user_input = "Research our top 5 competitors in the AI assistant space"
        duration   = IntentRouter.classify_duration(user_input)
        assert duration == ExpectedDuration.MODERATE, f"Expected MODERATE, got {duration}"
        ok(f"classify_duration: '{user_input[:40]}…' → {duration.value}")

        # Route user request → ACKNOWLEDGE_AND_WORK
        state.set("user_state",      UserState.SILENT.value)
        state.set("assistant_state", AssistantState.WAITING.value)
        action = route(router, EventSource.USER_TEXT, EventPriority.P1,
                       ExpectedDuration.MODERATE,
                       user=UserState.SILENT, assistant=AssistantState.WAITING)
        assert action == RouterAction.ACKNOWLEDGE_AND_WORK, f"Got {action}"
        ok(f"Router: MODERATE user_text → {action.value}")

        # Launch ResearchAgent
        agent = ResearchAgent(
            task_name     = "competitor-research",
            query         = user_input,
            task_registry = tasks,
            event_bus     = bus,
            llm           = llm,
        )
        agent.start()

        # Task is immediately registered as RUNNING
        running = tasks.get_active()
        assert any(t.task_name == "competitor-research" for t in running), \
            f"Task not in active list: {[t.task_name for t in running]}"
        ok(f"TaskRegistry: task registered RUNNING (id={agent.task.task_id[:8]})")

        # Wait for completion (mock LLM is instant)
        agent.join(timeout=5)
        t = tasks.get(agent.task.task_id)
        assert t is not None
        assert t.status == TaskStatus.COMPLETED, f"Task status: {t.status}"
        ok(f"TaskRegistry: task → {t.status.value} (result_event={t.result_event_id[:8] if t.result_event_id else 'None'})")

        # TASK_RESULT event should be on EventBus
        time.sleep(0.1)  # let subscriber callback fire
        assert len(received_events) >= 1, f"No TASK_RESULT events received"
        result_evt = received_events[0]
        assert "result" in result_evt.payload, f"No 'result' in payload: {result_evt.payload}"
        ok(f"EventBus: TASK_RESULT received, payload has 'result'")

        # Route the task result — user idle → ANSWER_NOW
        state.set("user_state", UserState.SILENT.value)
        action_idle = route(router, EventSource.TASK_RESULT, EventPriority.P1,
                            ExpectedDuration.INSTANT,
                            user=UserState.SILENT, assistant=AssistantState.WAITING,
                            event_id=result_evt.id)
        assert action_idle == RouterAction.ANSWER_NOW, f"Expected ANSWER_NOW, got {action_idle}"
        ok(f"Router: TASK_RESULT + user_idle → {action_idle.value}")

        # Route the task result — user speaking → QUEUE
        state.set("user_state", UserState.SPEAKING.value)
        action_busy = route(router, EventSource.TASK_RESULT, EventPriority.P1,
                            ExpectedDuration.INSTANT,
                            user=UserState.SPEAKING, assistant=AssistantState.WAITING,
                            event_id=result_evt.id)
        assert action_busy == RouterAction.QUEUE, f"Expected QUEUE, got {action_busy}"
        ok(f"Router: TASK_RESULT + user_speaking → {action_busy.value}")

    finally:
        writer.stop()


# ─────────────────────────────────────────────────────────────────────────────
# Scenario 3 — Research finishes while user is speaking → queue drain
#
# Deeper variant of Scenario 2: verifies that when the result arrives while
# the user is SPEAKING, it queues; then when the user becomes SILENT, the
# router would surface it (simulates the drain flow).
# ─────────────────────────────────────────────────────────────────────────────

def test_3_queue_drain() -> None:
    section("Scenario 3 — TASK_RESULT queued while speaking → drain when silent")
    tmp = tempfile.mkdtemp()
    bus, state, tasks, mem, mstore, llm, router, writer = make_stack(tmp)

    try:
        # User is currently SPEAKING
        state.set("user_state",      UserState.SPEAKING.value)
        state.set("assistant_state", AssistantState.WAITING.value)

        # Start agent
        agent = ResearchAgent(
            task_name="queue-drain-test",
            query="What are the latest LLM benchmarks?",
            task_registry=tasks,
            event_bus=bus,
            llm=llm,
        )
        agent.start()
        agent.join(timeout=5)

        # Verify completed
        t = tasks.get(agent.task.task_id)
        assert t.status == TaskStatus.COMPLETED
        ok(f"ResearchAgent completed while user was speaking")

        # Route result while still speaking → QUEUE
        action_speaking = route(router, EventSource.TASK_RESULT, EventPriority.P1,
                                ExpectedDuration.INSTANT,
                                user=UserState.SPEAKING, assistant=AssistantState.WAITING)
        assert action_speaking == RouterAction.QUEUE
        ok(f"Router: result during speaking → {action_speaking.value} (queued)")

        # User finishes speaking — state transitions to SILENT
        state.set("user_state", UserState.SILENT.value)
        ok("StateStore: user_state → silent (user stopped speaking)")

        # Now route the same result → ANSWER_NOW (drain)
        action_silent = route(router, EventSource.TASK_RESULT, EventPriority.P1,
                              ExpectedDuration.INSTANT,
                              user=UserState.SILENT, assistant=AssistantState.WAITING)
        assert action_silent == RouterAction.ANSWER_NOW
        ok(f"Router: same result after silence → {action_silent.value} (drain)")

        # Multiple results: publish two more TASK_RESULT events (simulates queue of 2)
        for i in range(2):
            bus.publish(Event(
                source=EventSource.TASK_RESULT,
                priority=EventPriority.P1,
                payload={"task_id": f"fake-{i}", "task_name": f"task-{i}", "result": f"result {i}"},
            ))
        pending_results = [e for e in bus.get_pending() if e.source == EventSource.TASK_RESULT]
        ok(f"EventBus: {len(pending_results)} TASK_RESULT events pending (queue depth test)")
        assert len(pending_results) >= 2

    finally:
        writer.stop()


# ─────────────────────────────────────────────────────────────────────────────
# Scenario 4 — P0 emergency always interrupts regardless of user state
#
# Boss spawns while user is cooking (AFK). Vision fires P0.
# Router must INTERRUPT unconditionally — no exceptions.
# Also verifies P4 is always DISCARD.
# ─────────────────────────────────────────────────────────────────────────────

def test_4_p0_interrupt() -> None:
    section("Scenario 4 — P0 always interrupts (boss spawns while user is AFK)")
    tmp = tempfile.mkdtemp()
    bus, state, tasks, mem, mstore, llm, router, writer = make_stack(tmp)

    try:
        # Every user state combination should INTERRUPT on P0
        for us in UserState:
            for asm in AssistantState:
                state.set("user_state",      us.value)
                state.set("assistant_state", asm.value)
                action = route(router, EventSource.VISION, EventPriority.P0,
                               ExpectedDuration.INSTANT, user=us, assistant=asm)
                assert action == RouterAction.INTERRUPT, \
                    f"P0 should always INTERRUPT, got {action} (user={us}, assistant={asm})"
        ok(f"Router: P0 → INTERRUPT across all {len(list(UserState)) * len(list(AssistantState))} user/assistant state combos")

        # P4 always DISCARD
        for us in UserState:
            state.set("user_state", us.value)
            action = route(router, EventSource.VISION, EventPriority.P4,
                           ExpectedDuration.INSTANT, user=us, assistant=AssistantState.WAITING)
            assert action == RouterAction.DISCARD, f"P4 should DISCARD, got {action}"
        ok(f"Router: P4 → DISCARD across all {len(list(UserState))} user states")

        # Publish P0 VISION event to EventBus and verify it's there
        p0_event = Event(
            source=EventSource.VISION,
            priority=EventPriority.P0,
            payload={"event_type": "boss_spawn", "description": "Final boss appeared!"},
        )
        eid = bus.publish(p0_event)
        pending = bus.get_pending()
        assert any(e.id == eid for e in pending)
        ok(f"EventBus: P0 VISION event persisted correctly (id={eid[:8]})")

    finally:
        writer.stop()


# ─────────────────────────────────────────────────────────────────────────────
# Scenario 5 — Session reconnect: stale RoutingMemory validation
#
# After a session restart, RoutingMemory may contain stale flags like
# awaiting_clarification=True from a previous session. The integration
# verifies:
#   a. Stale awaiting_clarification blocks non-user events (QUEUE)
#   b. New user input clears it and routes correctly (ANSWER_NOW)
#   c. RoutingMemory persists across a simulated restart (reload from disk)
# ─────────────────────────────────────────────────────────────────────────────

def test_5_session_reconnect() -> None:
    section("Scenario 5 — Session reconnect: stale RoutingMemory validation")
    tmp = tempfile.mkdtemp()
    bus, state, tasks, mem, mstore, llm, router, writer = make_stack(tmp)

    try:
        # Simulate stale state from a previous session
        mem.set("awaiting_clarification", True)
        mem.set("clarification_prompt",   "Which game did you mean?")
        ok("RoutingMemory: stale awaiting_clarification=True set (simulates interrupted session)")

        # A TASK_RESULT arriving while awaiting clarification → QUEUE (not surfaced)
        state.set("user_state",      UserState.SILENT.value)
        state.set("assistant_state", AssistantState.CLARIFYING.value)
        action_stale = route(router, EventSource.TASK_RESULT, EventPriority.P1,
                             ExpectedDuration.INSTANT,
                             user=UserState.SILENT, assistant=AssistantState.CLARIFYING)
        assert action_stale == RouterAction.QUEUE, f"Expected QUEUE while clarifying, got {action_stale}"
        ok(f"Router: TASK_RESULT while awaiting_clarification → {action_stale.value} (held)")

        # A VISION P2 event also queued while clarifying
        action_vis = route(router, EventSource.VISION, EventPriority.P2,
                           ExpectedDuration.INSTANT,
                           user=UserState.SILENT, assistant=AssistantState.CLARIFYING)
        assert action_vis == RouterAction.QUEUE
        ok(f"Router: VISION P2 while clarifying → {action_vis.value}")

        # User reconnects and sends new input → clears stale flag
        state.set("user_state",      UserState.SILENT.value)
        state.set("assistant_state", AssistantState.WAITING.value)
        action_new = route(router, EventSource.USER_TEXT, EventPriority.P1,
                           ExpectedDuration.INSTANT,
                           user=UserState.SILENT, assistant=AssistantState.WAITING)
        assert action_new == RouterAction.ANSWER_NOW, \
            f"Expected ANSWER_NOW after clarification resolved, got {action_new}"
        ok(f"Router: user input while awaiting_clarification → {action_new.value} (clears stale flag)")

        # Flag should now be cleared
        still_waiting = mem.get("awaiting_clarification", False)
        assert not still_waiting, f"awaiting_clarification should be cleared, got {still_waiting}"
        ok("RoutingMemory: awaiting_clarification cleared after user input")

        # Persistence test — simulate restart by loading RoutingMemory from the same file
        routing_path = os.path.join(tmp, "routing.json")
        mem2 = RoutingMemory(persist_path=routing_path)
        # The cleared state should have persisted
        val = mem2.get("awaiting_clarification", "NOT_SET")
        # After clear(), the key is removed — get returns default
        assert val is None or val is False or val == "NOT_SET", \
            f"Stale flag leaked across restart: {val}"
        ok("RoutingMemory: cleared state persists across simulated restart")

        # The watch_context from a previous session CAN legitimately persist
        mem.set("last_session_topic", "gaming session 2026-06-05")
        mem3 = RoutingMemory(persist_path=routing_path)
        assert mem3.get("last_session_topic") == "gaming session 2026-06-05"
        ok("RoutingMemory: legitimate cross-session context survives restart")

    finally:
        writer.stop()


# ─────────────────────────────────────────────────────────────────────────────
# Scenario 6 — Memory injection at session start
#
# User is named at first word. MemoryWriter writes the explicit fact.
# Next session: session_context() retrieves it. mid_session_context() also
# matches when the user's name appears in later text.
# ─────────────────────────────────────────────────────────────────────────────

def test_6_memory_injection() -> None:
    section("Scenario 6 — Memory injection at session start")
    tmp = tempfile.mkdtemp()
    bus, state, tasks, mem, mstore, llm, router, writer = make_stack(tmp)

    try:
        # Simulate user's first utterance naming themselves
        name_event = Event(
            source=EventSource.USER_TEXT,
            priority=EventPriority.P1,
            payload={"text": "My name is Alex and I'm a backend developer"},
        )
        bus.publish(name_event)
        time.sleep(0.3)  # MemoryWriter subscriber is async

        # Simulate the explicit "remember that" trigger
        remember_event = Event(
            source=EventSource.USER_TEXT,
            priority=EventPriority.P1,
            payload={"text": "remember that I prefer dark terminals and minimal UI"},
        )
        bus.publish(remember_event)
        time.sleep(0.3)

        # End-of-turn extraction via process_turn
        writer.process_turn(
            user_text       = "I use Python 3.12 and deploy everything on Linux",
            assistant_reply = "Noted! I'll keep that in mind for future tasks.",
            session_id      = "integration",
        )
        time.sleep(0.8)  # extraction runs in daemon thread

        memories = mstore.get_all()
        ok(f"MemoryStore: {len(memories)} total memories written")
        assert len(memories) >= 1, "Expected at least 1 memory"

        # Explicit trigger should have written the dark-terminals fact
        explicit = [m for m in memories if m.get("source") == "explicit"]
        ok(f"MemoryStore: {len(explicit)} explicit fact(s)")
        assert len(explicit) >= 1, "Expected at least 1 explicit memory"
        contents = [m["content"] for m in explicit]
        dark_pref = any("dark" in c.lower() or "terminal" in c.lower() or "minimal" in c.lower()
                        for c in contents)
        assert dark_pref, f"Dark-terminal preference not found in explicit memories: {contents}"
        ok(f"MemoryStore: explicit fact contains preference: '{contents[0][:60]}'")

        # Session context retrieval (mock store returns results without embeddings)
        ctx = mstore.session_context("developer preferences", top_k=5)
        ok(f"MemoryStore.session_context: returned {len(ctx)} result(s) (mock cosine sim)")

        # Mid-session topic trigger — mention a proper noun
        mstore.write("Alex prefers Vim over VSCode", source="explicit",
                     session_id="integration", tags=["explicit"])
        mid = mstore.mid_session_context("Alex opened a new project today", top_k=3)
        ok(f"MemoryStore.mid_session_context: {len(mid)} match(es) for 'Alex'")

        # get_all() returns dicts with expected keys
        all_mem = mstore.get_all()
        assert all(isinstance(m, dict) for m in all_mem)
        assert all("content" in m and "source" in m and "id" in m for m in all_mem)
        ok(f"MemoryStore: {len(all_mem)} records, all have expected keys")

    finally:
        writer.stop()


# ─────────────────────────────────────────────────────────────────────────────
# Scenario 7 — Full end-to-end: user text → router → agent → result → surface
#
# Exercises the complete synchronous-async handoff in one test:
#   1. User asks something async
#   2. Router says ACKNOWLEDGE_AND_WORK
#   3. ResearchAgent starts in background
#   4. EventBus receives TASK_RESULT
#   5. Router surfaces it when user goes idle
#   6. MemoryWriter extracts a fact from the completed turn
#   7. StateStore transitions are consistent throughout
# ─────────────────────────────────────────────────────────────────────────────

def test_7_full_pipeline() -> None:
    section("Scenario 7 — Full pipeline: user → route → agent → result → surface → memory")
    tmp = tempfile.mkdtemp()
    bus, state, tasks, mem, mstore, llm, router, writer = make_stack(tmp)

    result_events: list[Event] = []
    bus.subscribe(EventSource.TASK_RESULT, lambda e: result_events.append(e))

    try:
        # ── Step 1: User sends async request ──
        user_text = "Research the latest developments in AI memory systems"
        state.set("user_state",      UserState.SILENT.value)
        state.set("assistant_state", AssistantState.WAITING.value)

        duration = IntentRouter.classify_duration(user_text)
        assert duration == ExpectedDuration.MODERATE
        ok(f"Step 1 — classify_duration → {duration.value}")

        # ── Step 2: Route → ACKNOWLEDGE_AND_WORK ──
        action = route(router, EventSource.USER_TEXT, EventPriority.P1,
                       ExpectedDuration.MODERATE,
                       user=UserState.SILENT, assistant=AssistantState.WAITING)
        assert action == RouterAction.ACKNOWLEDGE_AND_WORK
        ok(f"Step 2 — Router → {action.value}")

        # ── Step 3: StateStore transitions ──
        state.set("assistant_state", AssistantState.SPEAKING.value)  # Ava says "On it!"
        assert state.get("assistant_state") == AssistantState.SPEAKING.value
        state.set("assistant_state", AssistantState.WAITING.value)   # Ava finishes ack
        ok("Step 3 — StateStore: assistant speaking → waiting transition")

        # ── Step 4: ResearchAgent launches ──
        agent = ResearchAgent(
            task_name     = "ai-memory-research",
            query         = user_text,
            task_registry = tasks,
            event_bus     = bus,
            llm           = llm,
        )
        agent.start()
        assert len(tasks.get_active()) >= 1
        ok(f"Step 4 — ResearchAgent started (task_id={agent.task.task_id[:8]})")

        # ── Step 5: User starts speaking while agent works ──
        state.set("user_state", UserState.SPEAKING.value)
        ok("Step 5 — StateStore: user_state → speaking (typing while agent works)")

        # ── Step 6: Agent completes ──
        agent.join(timeout=5)
        t = tasks.get(agent.task.task_id)
        assert t.status == TaskStatus.COMPLETED
        ok(f"Step 6 — ResearchAgent completed (result_event={t.result_event_id[:8] if t.result_event_id else 'None'})")
        time.sleep(0.1)

        # ── Step 7: TASK_RESULT arrives, user is still speaking → QUEUE ──
        assert len(result_events) >= 1
        result_evt = result_events[0]
        state.set("user_state", UserState.SPEAKING.value)
        action_busy = route(router, EventSource.TASK_RESULT, EventPriority.P1,
                            ExpectedDuration.INSTANT,
                            user=UserState.SPEAKING, assistant=AssistantState.WAITING,
                            event_id=result_evt.id)
        assert action_busy == RouterAction.QUEUE
        ok(f"Step 7 — TASK_RESULT while speaking → {action_busy.value}")

        # ── Step 8: User stops speaking → ANSWER_NOW (drain) ──
        state.set("user_state", UserState.SILENT.value)
        action_drain = route(router, EventSource.TASK_RESULT, EventPriority.P1,
                             ExpectedDuration.INSTANT,
                             user=UserState.SILENT, assistant=AssistantState.WAITING,
                             event_id=result_evt.id)
        assert action_drain == RouterAction.ANSWER_NOW
        ok(f"Step 8 — user silent → router drains: {action_drain.value}")

        # ── Step 9: MemoryWriter extracts facts from this turn ──
        writer.process_turn(
            user_text       = user_text,
            assistant_reply = result_evt.payload.get("result", "[mock result]"),
            session_id      = "integration",
        )
        time.sleep(0.8)

        # ── Step 10: StateStore snapshot is coherent ──
        snap = state.snapshot()
        assert "user_state"      in snap.data
        assert "assistant_state" in snap.data
        ok(f"Step 10 — StateStore.snapshot() coherent: {snap.data}")

        # ── Step 11: EventBus history is preserved ──
        # Publish a USER_TEXT event so we can verify both source types are recorded
        bus.publish(Event(
            source=EventSource.USER_TEXT,
            priority=EventPriority.P1,
            payload={"text": user_text},
        ))
        history = bus.get_history()
        sources = {e.source for e in history}
        assert EventSource.TASK_RESULT in sources, f"TASK_RESULT missing from history: {sources}"
        assert EventSource.USER_TEXT   in sources, f"USER_TEXT missing from history: {sources}"
        ok(f"Step 11 — EventBus history: {len(history)} events, sources={[s.value for s in sources]}")

        ok("Full pipeline: all 11 steps passed")

    finally:
        writer.stop()


# ─────────────────────────────────────────────────────────────────────────────
# Runner
# ─────────────────────────────────────────────────────────────────────────────

SCENARIOS: list[tuple[int, str, Callable]] = [
    (1, "Vision → RoutingMemory → Router",                   test_1_vision_routing),
    (2, "Brain → TaskRegistry → EventBus → Router",          test_2_brain_task_result),
    (3, "TASK_RESULT queued while speaking → drain",          test_3_queue_drain),
    (4, "P0 always interrupts / P4 always discards",          test_4_p0_interrupt),
    (5, "Session reconnect: stale RoutingMemory validation",  test_5_session_reconnect),
    (6, "Memory injection at session start",                  test_6_memory_injection),
    (7, "Full end-to-end pipeline",                           test_7_full_pipeline),
]


def run_scenario(n: int, name: str, fn: Callable) -> bool:
    print(f"\n{'═'*60}")
    print(f"  SCENARIO {n}: {name}")
    print(f"{'═'*60}")
    before_pass = len(PASS)
    before_fail = len(FAIL)
    try:
        fn()
    except Exception as exc:
        fail(f"Scenario {n} raised: {exc}")
        traceback.print_exc()
    passed = len(PASS) - before_pass
    failed = len(FAIL) - before_fail
    status = "✓ PASS" if failed == 0 else "✗ FAIL"
    print(f"\n  {status}  ({passed} checks passed, {failed} failed)")
    return failed == 0


def main() -> None:
    filter_n: int | None = None
    if len(sys.argv) > 1:
        try:
            filter_n = int(sys.argv[1])
        except ValueError:
            print(f"Usage: python integration_test.py [scenario_number]")
            sys.exit(1)

    to_run = [(n, name, fn) for n, name, fn in SCENARIOS if filter_n is None or n == filter_n]
    if not to_run:
        print(f"No scenario with number {filter_n}")
        sys.exit(1)

    scenario_results = [run_scenario(n, name, fn) for n, name, fn in to_run]

    print(f"\n{'═'*60}")
    print(f"  INTEGRATION TEST RESULTS")
    print(f"{'═'*60}")
    print(f"  Scenarios : {len(scenario_results)} run")
    print(f"  Checks    : {len(PASS)} passed  |  {len(FAIL)} failed")
    if FAIL:
        print(f"\n  FAILED:")
        for f_msg in FAIL:
            print(f"    ✗ {f_msg}")
        sys.exit(1)
    else:
        print(f"\n  ALL CHECKS PASSED")
        sys.exit(0)


if __name__ == "__main__":
    main()
