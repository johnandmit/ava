"""
test_ui.py — smoke test for the full Ava UI stack
Run: python test_ui.py
"""
import sys, os, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

tmp = tempfile.mkdtemp()
print(f"Temp dir: {tmp}\n")

# -- Imports
from src.core.event_bus     import EventBus
from src.core.state_store   import StateStore
from src.core.task_registry import TaskRegistry
from src.core.types         import Event, EventSource, EventPriority
from src.core.mock_llm      import MockLLMClient
from src.brain.agent        import ResearchAgent
from src.memory.store       import MemoryStore
from src.memory.writer      import MemoryWriter
print("[1] All imports OK")

# -- Components
llm   = MockLLMClient()
bus   = EventBus(db_path=os.path.join(tmp, "events.db"))
state = StateStore(persist_path=os.path.join(tmp, "state.json"))
tasks = TaskRegistry(persist_path=os.path.join(tmp, "tasks.json"))
mem   = MemoryStore(db_path=os.path.join(tmp, "memory.db"), mock=True)
print("[2] Components instantiated")

# -- MockLLM chat
reply, hist = llm.chat("hello", [], system="You are Ava.")
assert "[mock]" in reply
print(f"[3] MockLLM.chat OK -> {reply!r}")

reply2, hist2 = llm.chat("what is 2+2?", hist, system="You are Ava.")
assert len(hist2) == 4
print(f"[4] MockLLM multi-turn OK -> history len={len(hist2)}")

# -- EventBus
received = []
sub_id = bus.subscribe(EventSource.USER_TEXT, lambda e: received.append(e))
eid = bus.publish(Event(source=EventSource.USER_TEXT, priority=EventPriority.P1, payload={"text": "test"}))
time.sleep(0.1)
assert len(received) == 1
print(f"[5] EventBus OK -> event_id={eid[:8]}")
bus.unsubscribe(sub_id)

# -- StateStore
state.set("user_state", "silent")
snap = state.snapshot()
assert snap.data["user_state"] == "silent"
print(f"[6] StateStore OK -> {snap.data}")

# -- MemoryStore
mid = mem.write("user prefers Python", source="explicit", session_id="s1", tags=["explicit"])
rows = mem.get_all()
assert len(rows) == 1 and rows[0]["content"] == "user prefers Python"
print(f"[7] MemoryStore OK -> {rows[0]['content']}")

# -- MemoryWriter explicit trigger
writer = MemoryWriter(store=mem, llm=llm, event_bus=bus, session_id="s1")
writer.start()
bus.publish(Event(source=EventSource.USER_TEXT, priority=EventPriority.P1,
                  payload={"text": "remember that I live in Auckland"}))
time.sleep(0.6)
all_mem = mem.get_all()
assert len(all_mem) >= 2
print(f"[8] MemoryWriter explicit trigger OK -> {len(all_mem)} memories")

# -- MemoryWriter process_turn
writer.process_turn(user_text="I work as a software engineer",
                    assistant_reply="That's great!", session_id="s1")
time.sleep(1.0)
print(f"[9] MemoryWriter.process_turn OK -> {len(mem.get_all())} memories")

# -- TaskRegistry
from src.core.types import TaskStatus
task = tasks.register("test-task")
tasks.complete(task.task_id, result_event_id=eid)
assert tasks.get(task.task_id).status == TaskStatus.COMPLETED
print("[10] TaskRegistry OK")

# -- ResearchAgent
agent = ResearchAgent(task_name="research: test", query="Benefits of Python",
                      task_registry=tasks, event_bus=bus, llm=llm)
agent.start()
agent.join(timeout=5)
t = tasks.get(agent.task.task_id)
assert t.status.value == "completed"
print(f"[11] ResearchAgent OK -> status={t.status.value}  event={t.result_event_id[:8]}")

# -- FastAPI routes
from src.ui.server import app
routes = [r.path for r in app.routes]
assert "/ws" in routes and "/" in routes and "/health" in routes
print(f"[12] FastAPI routes OK -> {routes}")

writer.stop()
print()
print("=" * 40)
print("  ALL TESTS PASSED")
print("=" * 40)
