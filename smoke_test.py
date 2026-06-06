"""
Automated smoke test for the Ava infrastructure loop.
Runs without any interactive input. Exits 0 on pass, 1 on fail.

Tests:
  1.  All imports clean
  2.  All stores boot without error
  3.  Router returns correct actions for known inputs
  4.  MockLLM chat + generate work
  5.  EventBus publish → consumed → archived lifecycle
  6.  Full synthetic turn: classify → route → publish → respond → archive
  7.  TaskRegistry register / complete / get_active
  8.  RoutingMemory set / get / clear / all
  9.  ResearchAgent: register → background thread → TASK_RESULT event → complete()
  10. TASK_RESULT routing: user idle → ANSWER_NOW, user speaking → QUEUE
"""

import sys
import os
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout.reconfigure(line_buffering=True)

PASS = []
FAIL = []

def ok(label: str) -> None:
    PASS.append(label)
    print(f"  PASS  {label}")

def fail(label: str, reason: str) -> None:
    FAIL.append(label)
    print(f"  FAIL  {label} — {reason}")

print("\n" + "="*50)
print("  AVA SMOKE TEST")
print("="*50 + "\n")

# Isolated temp directory — no writes to real data/
tmp = tempfile.mkdtemp(prefix="ava_smoke_")

# ------------------------------------------------------------------
# 1. Imports
# ------------------------------------------------------------------
print("[ IMPORTS ]")
try:
    from src.core.types          import (Event, EventSource, EventPriority, EventState,
                                         RouterInput, RouterAction, UserState, AssistantState,
                                         ExpectedDuration, Task, TaskStatus)
    from src.core.interfaces     import IEventBus, IStateStore, ITaskRegistry, IRoutingMemory
    from src.core.event_bus      import EventBus
    from src.core.state_store    import StateStore
    from src.core.task_registry  import TaskRegistry
    from src.core.routing_memory import RoutingMemory
    from src.core.mock_llm       import MockLLMClient
    from src.attention.router    import IntentRouter
    from src.brain.agent         import ResearchAgent
    ok("all core imports (incl. ResearchAgent)")
except Exception as e:
    fail("all core imports", str(e))
    print("\nFATAL — cannot continue without imports")
    sys.exit(1)

# ------------------------------------------------------------------
# 2. Store instantiation  (all in tmp dir, no real data/ writes)
# ------------------------------------------------------------------
print("\n[ STORES ]")
try:
    bus    = EventBus(db_path=os.path.join(tmp, "events.db"))
    state  = StateStore(persist_path=os.path.join(tmp, "state.json"))
    tasks  = TaskRegistry(persist_path=os.path.join(tmp, "tasks.json"))
    memory = RoutingMemory(persist_path=os.path.join(tmp, "routing.json"))
    ok("EventBus, StateStore, TaskRegistry, RoutingMemory all boot")
except Exception as e:
    fail("store instantiation", str(e))
    sys.exit(1)

# ------------------------------------------------------------------
# 3. Router
# ------------------------------------------------------------------
print("\n[ ROUTER ]")
try:
    router = IntentRouter(state, tasks, memory)
    ok("IntentRouter constructed")
except Exception as e:
    fail("IntentRouter construction", str(e))
    sys.exit(1)

state.set("user_state",      UserState.SILENT.value)
state.set("assistant_state", AssistantState.WAITING.value)

def make_input(src, prio, dur, user=UserState.SILENT, asst=AssistantState.WAITING, clarify=False):
    return RouterInput(
        source=src, priority=prio, expected_duration=dur,
        user_state=user, assistant_state=asst,
        active_task_count=0, awaiting_clarification=clarify,
    )

routing_cases = [
    ("P0 → INTERRUPT",
     make_input(EventSource.SYSTEM, EventPriority.P0, ExpectedDuration.INSTANT),
     RouterAction.INTERRUPT),

    ("P4 → DISCARD",
     make_input(EventSource.SYSTEM, EventPriority.P4, ExpectedDuration.INSTANT),
     RouterAction.DISCARD),

    ("USER_TEXT + INSTANT → ANSWER_NOW",
     make_input(EventSource.USER_TEXT, EventPriority.P1, ExpectedDuration.INSTANT),
     RouterAction.ANSWER_NOW),

    ("USER_TEXT + QUICK → WAIT_FOR_RESULT",
     make_input(EventSource.USER_TEXT, EventPriority.P1, ExpectedDuration.QUICK),
     RouterAction.WAIT_FOR_RESULT),

    ("USER_TEXT + MODERATE → ACKNOWLEDGE_AND_WORK",
     make_input(EventSource.USER_TEXT, EventPriority.P1, ExpectedDuration.MODERATE),
     RouterAction.ACKNOWLEDGE_AND_WORK),

    ("SYSTEM P1, user idle → INTERRUPT",
     make_input(EventSource.SYSTEM, EventPriority.P1, ExpectedDuration.INSTANT,
                user=UserState.SILENT, asst=AssistantState.WAITING),
     RouterAction.INTERRUPT),

    ("SYSTEM P2, user idle → QUEUE",
     make_input(EventSource.SYSTEM, EventPriority.P2, ExpectedDuration.INSTANT),
     RouterAction.QUEUE),
]

for desc, inp, expected in routing_cases:
    try:
        got = router.route(inp)
        if got == expected:
            ok(desc)
        else:
            fail(desc, f"expected {expected.value}, got {got.value}")
    except Exception as e:
        fail(desc, str(e))

dur_cases = [
    ("'research competitors' → MODERATE", "research competitors", ExpectedDuration.MODERATE),
    ("'find a restaurant' → QUICK",       "find a restaurant",    ExpectedDuration.QUICK),
    ("'hello' → INSTANT",                 "hello",                ExpectedDuration.INSTANT),
]
for desc, text, expected in dur_cases:
    got = IntentRouter.classify_duration(text)
    if got == expected:
        ok(f"classify_duration: {desc}")
    else:
        fail(f"classify_duration: {desc}", f"expected {expected.value}, got {got.value}")

# ------------------------------------------------------------------
# 4. MockLLM
# ------------------------------------------------------------------
print("\n[ MOCK LLM ]")
llm = MockLLMClient()
try:
    reply = llm.generate("hello", system="")
    assert isinstance(reply, str) and len(reply) > 0
    ok("generate() returns non-empty string")
except Exception as e:
    fail("generate()", str(e))

try:
    history = []
    reply, history = llm.chat("Hello Ava", history, system="You are Ava.")
    assert isinstance(reply, str)
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[1]["role"] == "model"
    ok("chat() returns reply + 2-turn history")

    reply2, history = llm.chat("Tell me more", history)
    assert len(history) == 4
    ok("chat() second turn appends correctly (history len=4)")
except Exception as e:
    fail("chat() history management", str(e))

# ------------------------------------------------------------------
# 5. EventBus lifecycle
# ------------------------------------------------------------------
print("\n[ EVENT BUS ]")
try:
    evt = Event(
        source=EventSource.USER_TEXT,
        priority=EventPriority.P1,
        payload={"text": "test message"},
    )
    eid = bus.publish(evt)
    assert eid == evt.id
    ok("publish() returns event id")

    pending = bus.get_pending()
    assert any(e.id == eid for e in pending)
    ok("published event appears in get_pending()")

    bus.mark_consumed(eid)
    pending = bus.get_pending()
    assert not any(e.id == eid for e in pending)
    history = bus.get_history(state=EventState.CONSUMED)
    assert any(e.id == eid for e in history)
    ok("mark_consumed(): removed from pending, visible in history as CONSUMED")

    bus.archive(eid)
    history_archived = bus.get_history(state=EventState.ARCHIVED)
    assert any(e.id == eid for e in history_archived)
    ok("archive(): visible in history as ARCHIVED")
except Exception as e:
    fail("EventBus lifecycle", str(e))

# ------------------------------------------------------------------
# 6. Full synthetic turn
# ------------------------------------------------------------------
print("\n[ FULL TURN — 'what time is it' ]")
try:
    raw = "what time is it"
    duration = IntentRouter.classify_duration(raw)
    assert duration == ExpectedDuration.INSTANT, f"expected INSTANT, got {duration}"

    router_input = RouterInput(
        source=EventSource.USER_TEXT,
        priority=EventPriority.P1,
        expected_duration=duration,
        user_state=UserState.SPEAKING,
        assistant_state=AssistantState.WAITING,
        active_task_count=0,
        awaiting_clarification=False,
    )
    action = router.route(router_input)
    assert action == RouterAction.ANSWER_NOW, f"expected ANSWER_NOW, got {action}"

    event = Event(source=EventSource.USER_TEXT, priority=EventPriority.P1, payload={"text": raw})
    bus.publish(event)
    bus.mark_consumed(event.id)

    conv_history = []
    reply, conv_history = llm.chat(raw, conv_history, system="You are Ava.")
    assert isinstance(reply, str)

    bus.archive(event.id)
    ok("classify→route(ANSWER_NOW)→publish→chat→archive: complete")
except Exception as e:
    fail("full turn", str(e))

# ------------------------------------------------------------------
# 7. TaskRegistry
# ------------------------------------------------------------------
print("\n[ TASK REGISTRY ]")
try:
    task = tasks.register("research competitors")
    assert task.status == TaskStatus.RUNNING
    ok("register() creates RUNNING task")

    active = tasks.get_active()
    assert any(t.task_id == task.task_id for t in active)
    ok("get_active() returns registered task")

    tasks.complete(task.task_id, result_event_id="fake-event-id")
    active = tasks.get_active()
    assert not any(t.task_id == task.task_id for t in active)
    ok("complete() removes from active")
except Exception as e:
    fail("TaskRegistry", str(e))

# ------------------------------------------------------------------
# 8. RoutingMemory
# ------------------------------------------------------------------
print("\n[ ROUTING MEMORY ]")
try:
    memory.set("awaiting_clarification", True)
    assert memory.get("awaiting_clarification") is True
    ok("set/get works")

    memory.clear("awaiting_clarification")
    assert memory.get("awaiting_clarification") is None
    ok("clear() removes key")

    memory.set("k1", "v1")
    memory.set("k2", 42)
    snapshot = memory.all()
    assert snapshot["k1"] == "v1" and snapshot["k2"] == 42
    ok("all() returns all entries")
except Exception as e:
    fail("RoutingMemory", str(e))

# ------------------------------------------------------------------
# 9. ResearchAgent — full async lifecycle
#
# Uses isolated stores (separate tmp files) so this section has no
# dependency on the state left by sections 7/8.
# ------------------------------------------------------------------
print("\n[ RESEARCH AGENT ]")

# Fresh isolated stores for the agent test
_agent_bus   = EventBus(db_path=os.path.join(tmp, "agent_events.db"))
_agent_tasks = TaskRegistry(persist_path=os.path.join(tmp, "agent_tasks.json"))
_agent_llm   = MockLLMClient()

_result_received: dict = {}        # filled by subscriber callback
_result_barrier  = threading.Event()  # set() when TASK_RESULT fires

def _on_result(evt: Event) -> None:
    """Subscriber callback — runs in the ResearchAgent daemon thread."""
    _result_received["event"] = evt
    _result_barrier.set()

_sub_id = _agent_bus.subscribe(EventSource.TASK_RESULT, _on_result)

try:
    # 9a. Agent registers task immediately on construction
    agent = ResearchAgent(
        task_name="summarise AI trends",
        query="Summarise the top trends in AI for 2026",
        task_registry=_agent_tasks,
        event_bus=_agent_bus,
        llm=_agent_llm,
    )
    assert agent.task.status == TaskStatus.RUNNING, \
        f"expected RUNNING, got {agent.task.status}"
    ok("ResearchAgent.__init__ registers task as RUNNING immediately")

    # 9b. start() returns immediately; work runs in background
    agent.start()
    assert agent._thread is not None and agent._thread.is_alive(), \
        "daemon thread should be alive right after start()"
    ok("start() spawns a live daemon thread and returns immediately")

    # 9c. Wait for TASK_RESULT event (mock LLM is fast; 3s is generous)
    fired = _result_barrier.wait(timeout=3.0)
    assert fired, "TASK_RESULT event never fired within 3 seconds"
    ok("TASK_RESULT event published to EventBus within timeout")

    # 9d. Validate event structure
    evt = _result_received["event"]
    assert evt.source   == EventSource.TASK_RESULT, \
        f"expected TASK_RESULT source, got {evt.source}"
    assert evt.priority == EventPriority.P1, \
        f"expected P1 priority, got {evt.priority}"
    assert "task_id"   in evt.payload, "payload missing task_id"
    assert "task_name" in evt.payload, "payload missing task_name"
    assert "result"    in evt.payload, "payload missing result"
    assert isinstance(evt.payload["result"], str) and evt.payload["result"], \
        "result should be a non-empty string"
    ok("TASK_RESULT payload has correct source, priority, and fields (task_id, task_name, result)")

    # 9e. Let the thread finish and call complete() (give it 0.5s)
    agent.join(timeout=0.5)
    completed = _agent_tasks.get(agent.task.task_id)
    assert completed is not None, "task not found in registry"
    assert completed.status == TaskStatus.COMPLETED, \
        f"expected COMPLETED, got {completed.status}"
    assert completed.result_event_id == evt.id, \
        "result_event_id should point to the TASK_RESULT event"
    ok("TaskRegistry.complete() called — status=COMPLETED, result_event_id linked")

    _agent_bus.unsubscribe(_sub_id)

except AssertionError as e:
    fail("ResearchAgent", str(e))
    _agent_bus.unsubscribe(_sub_id)
except Exception as e:
    fail("ResearchAgent (unexpected error)", str(e))
    _agent_bus.unsubscribe(_sub_id)

# 9f. Error path — agent handles LLM exceptions cleanly
print("\n[ RESEARCH AGENT — error path ]")

class _BrokenLLM:
    """LLM that always throws, for testing the failure branch."""
    def generate(self, prompt, system="", **kw):
        raise RuntimeError("quota exhausted (simulated)")
    def chat(self, message, history, system="", **kw):
        raise RuntimeError("quota exhausted (simulated)")

_err_bus   = EventBus(db_path=os.path.join(tmp, "err_events.db"))
_err_tasks = TaskRegistry(persist_path=os.path.join(tmp, "err_tasks.json"))

_err_received: dict  = {}
_err_barrier = threading.Event()

def _on_err_result(evt: Event) -> None:
    _err_received["event"] = evt
    _err_barrier.set()

_err_sub = _err_bus.subscribe(EventSource.TASK_RESULT, _on_err_result)

try:
    err_agent = ResearchAgent(
        task_name="broken task",
        query="this will fail",
        task_registry=_err_tasks,
        event_bus=_err_bus,
        llm=_BrokenLLM(),
    )
    err_agent.start()
    fired = _err_barrier.wait(timeout=3.0)
    assert fired, "error TASK_RESULT event never fired"
    ok("error path publishes TASK_RESULT event on LLM failure")

    err_evt = _err_received["event"]
    assert "error" in err_evt.payload, "error payload should have 'error' key"
    assert "quota exhausted" in err_evt.payload["error"]
    ok("error event payload contains the exception message")

    err_agent.join(timeout=0.5)
    failed_task = _err_tasks.get(err_agent.task.task_id)
    assert failed_task.status == TaskStatus.FAILED, \
        f"expected FAILED, got {failed_task.status}"
    ok("TaskRegistry.fail() called — status=FAILED")

    _err_bus.unsubscribe(_err_sub)

except AssertionError as e:
    fail("ResearchAgent error path", str(e))
    _err_bus.unsubscribe(_err_sub)
except Exception as e:
    fail("ResearchAgent error path (unexpected)", str(e))
    _err_bus.unsubscribe(_err_sub)

# ------------------------------------------------------------------
# 10. TASK_RESULT routing
#
# Router reads user_state from the StateStore (not from RouterInput),
# so we set state directly and verify the correct action comes back.
# ------------------------------------------------------------------
print("\n[ TASK_RESULT ROUTING ]")

# Reset state to known baseline
state.set("user_state",      UserState.SILENT.value)
state.set("assistant_state", AssistantState.WAITING.value)

def make_task_result_input(prio=EventPriority.P1):
    return RouterInput(
        source=EventSource.TASK_RESULT,
        priority=prio,
        expected_duration=ExpectedDuration.INSTANT,  # result already computed
        user_state=UserState.SILENT,      # RouterInput value (informational)
        assistant_state=AssistantState.WAITING,
        active_task_count=0,
        awaiting_clarification=False,
    )

try:
    # 10a. User idle → result surfaces immediately
    state.set("user_state", UserState.SILENT.value)
    action = router.route(make_task_result_input())
    assert action == RouterAction.ANSWER_NOW, \
        f"expected ANSWER_NOW (user SILENT), got {action.value}"
    ok("TASK_RESULT + user SILENT → ANSWER_NOW")

    # 10b. User AFK → also surfaces immediately
    state.set("user_state", UserState.AFK.value)
    action = router.route(make_task_result_input())
    assert action == RouterAction.ANSWER_NOW, \
        f"expected ANSWER_NOW (user AFK), got {action.value}"
    ok("TASK_RESULT + user AFK → ANSWER_NOW")

    # 10c. User speaking → queue, don't interrupt
    state.set("user_state", UserState.SPEAKING.value)
    action = router.route(make_task_result_input())
    assert action == RouterAction.QUEUE, \
        f"expected QUEUE (user SPEAKING), got {action.value}"
    ok("TASK_RESULT + user SPEAKING → QUEUE")

    # 10d. User focused → queue, don't interrupt
    state.set("user_state", UserState.FOCUSED.value)
    action = router.route(make_task_result_input())
    assert action == RouterAction.QUEUE, \
        f"expected QUEUE (user FOCUSED), got {action.value}"
    ok("TASK_RESULT + user FOCUSED → QUEUE")

    # Restore baseline state
    state.set("user_state", UserState.SILENT.value)

except AssertionError as e:
    fail("TASK_RESULT routing", str(e))
    state.set("user_state", UserState.SILENT.value)
except Exception as e:
    fail("TASK_RESULT routing (unexpected)", str(e))
    state.set("user_state", UserState.SILENT.value)

# ------------------------------------------------------------------
# Summary
# ------------------------------------------------------------------
print("\n" + "="*50)
total = len(PASS) + len(FAIL)
print(f"  {len(PASS)}/{total} passed")
if FAIL:
    print(f"\n  FAILURES:")
    for f_item in FAIL:
        print(f"    - {f_item}")
print("="*50 + "\n")

# Cleanup temp dir
import shutil
shutil.rmtree(tmp, ignore_errors=True)

sys.exit(0 if not FAIL else 1)
