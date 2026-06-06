"""
audit.py — Full integration audit for Ava.

Checks every component exists, imports cleanly, wires correctly,
and that the UI server uses every component it should.

Run: python audit.py
"""
import sys, os, importlib, inspect, ast, textwrap
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PASS = []
FAIL = []
WARN = []

def ok(msg):   PASS.append(msg); print(f"  [PASS] {msg}")
def fail(msg): FAIL.append(msg); print(f"  [FAIL] {msg}")
def warn(msg): WARN.append(msg); print(f"  [WARN] {msg}")

# ─────────────────────────────────────────────────────────────────────────────
print("\n[1] MODULE IMPORTS")
# ─────────────────────────────────────────────────────────────────────────────
modules = {
    "src.core.types":          ["Event","EventSource","EventPriority","EventState",
                                 "RouterInput","RouterAction","ExpectedDuration",
                                 "UserState","AssistantState","TaskStatus","Task"],
    "src.core.event_bus":      ["EventBus"],
    "src.core.state_store":    ["StateStore"],
    "src.core.task_registry":  ["TaskRegistry"],
    "src.core.routing_memory": ["RoutingMemory"],
    "src.core.llm":            ["GeminiClient"],
    "src.core.mock_llm":       ["MockLLMClient"],
    "src.core.interfaces":     ["IEventBus","IStateStore","ITaskRegistry",
                                 "IRoutingMemory","IIntentRouter","IMemoryStore"],
    "src.attention.router":    ["IntentRouter"],
    "src.brain.agent":         ["ResearchAgent"],
    "src.memory.store":        ["MemoryStore"],
    "src.memory.writer":       ["MemoryWriter"],
    "src.ui.server":           ["app","AvaSession"],
}
for mod_name, expected_names in modules.items():
    try:
        mod = importlib.import_module(mod_name)
        missing = [n for n in expected_names if not hasattr(mod, n)]
        if missing:
            fail(f"{mod_name} missing: {missing}")
        else:
            ok(f"{mod_name} ({', '.join(expected_names[:3])}{'...' if len(expected_names)>3 else ''})")
    except Exception as e:
        fail(f"{mod_name}: {e}")

# ─────────────────────────────────────────────────────────────────────────────
print("\n[2] INTERFACE COMPLIANCE")
# ─────────────────────────────────────────────────────────────────────────────
checks = [
    ("src.core.event_bus",      "EventBus",      "src.core.interfaces", "IEventBus"),
    ("src.core.state_store",    "StateStore",    "src.core.interfaces", "IStateStore"),
    ("src.core.task_registry",  "TaskRegistry",  "src.core.interfaces", "ITaskRegistry"),
    ("src.core.routing_memory", "RoutingMemory", "src.core.interfaces", "IRoutingMemory"),
    ("src.attention.router",    "IntentRouter",  "src.core.interfaces", "IIntentRouter"),
    ("src.memory.store",        "MemoryStore",   "src.core.interfaces", "IMemoryStore"),
]
for impl_mod, impl_cls, iface_mod, iface_cls in checks:
    try:
        impl  = getattr(importlib.import_module(impl_mod),  impl_cls)
        iface = getattr(importlib.import_module(iface_mod), iface_cls)
        if issubclass(impl, iface):
            ok(f"{impl_cls} implements {iface_cls}")
        else:
            fail(f"{impl_cls} does NOT implement {iface_cls}")
    except Exception as e:
        fail(f"{impl_cls}/{iface_cls}: {e}")

# ─────────────────────────────────────────────────────────────────────────────
print("\n[3] MOCK MODE — full stack, no API")
# ─────────────────────────────────────────────────────────────────────────────
import tempfile, time, threading
tmp = tempfile.mkdtemp()
try:
    from src.core.event_bus     import EventBus
    from src.core.state_store   import StateStore
    from src.core.task_registry import TaskRegistry
    from src.core.routing_memory import RoutingMemory
    from src.core.mock_llm      import MockLLMClient
    from src.core.types         import Event, EventSource, EventPriority, UserState, AssistantState
    from src.core.types         import RouterInput, ExpectedDuration
    from src.attention.router   import IntentRouter
    from src.brain.agent        import ResearchAgent
    from src.memory.store       import MemoryStore
    from src.memory.writer      import MemoryWriter

    bus    = EventBus(db_path=os.path.join(tmp,"e.db"))
    state  = StateStore(persist_path=os.path.join(tmp,"s.json"))
    tasks  = TaskRegistry(persist_path=os.path.join(tmp,"t.json"))
    mem    = RoutingMemory(persist_path=os.path.join(tmp,"r.json"))
    mstore = MemoryStore(db_path=os.path.join(tmp,"m.db"), mock=True)
    llm    = MockLLMClient()
    router = IntentRouter(state, tasks, mem)
    writer = MemoryWriter(store=mstore, llm=llm, event_bus=bus, session_id="audit")
    writer.start()
    ok("All components instantiated")

    # EventBus → subscriber callback
    got = []
    bus.subscribe(EventSource.USER_TEXT, lambda e: got.append(e))
    eid = bus.publish(Event(source=EventSource.USER_TEXT, priority=EventPriority.P1, payload={"text":"hi"}))
    time.sleep(0.1)
    assert len(got) == 1
    ok(f"EventBus publish→subscribe (event_id={eid[:8]})")

    # Router decision
    ri = RouterInput(source=EventSource.USER_TEXT, priority=EventPriority.P1,
                     expected_duration=ExpectedDuration.INSTANT,
                     user_state=UserState.SILENT, assistant_state=AssistantState.WAITING)
    action = router.route(ri)
    ok(f"IntentRouter.route → {action.value}")

    # LLM chat
    reply, hist = llm.chat("hello", [], system="You are Ava.")
    assert "[mock]" in reply
    ok(f"MockLLM.chat → {reply!r}")

    # MemoryStore write/retrieve
    mid = mstore.write("user is from Auckland", source="explicit", session_id="audit", tags=["explicit"])
    rows = mstore.get_all()
    assert any(r["content"] == "user is from Auckland" for r in rows)
    ok(f"MemoryStore write+read ({len(rows)} record(s))")

    # MemoryWriter explicit trigger
    bus.publish(Event(source=EventSource.USER_TEXT, priority=EventPriority.P1,
                      payload={"text": "remember that I prefer dark mode"}))
    time.sleep(0.5)
    all_mem = mstore.get_all()
    assert len(all_mem) >= 2
    ok(f"MemoryWriter explicit trigger ({len(all_mem)} memories)")

    # MemoryStore session_context
    ctx = mstore.session_context("dark mode preferences", top_k=3)
    ok(f"MemoryStore.session_context → {len(ctx)} result(s)")

    # ResearchAgent full cycle
    agent = ResearchAgent(task_name="audit-task", query="What is Python?",
                          task_registry=tasks, event_bus=bus, llm=llm)
    agent.start()
    agent.join(timeout=5)
    t = tasks.get(agent.task.task_id)
    assert t.status.value == "completed"
    ok(f"ResearchAgent → {t.status.value} (event={t.result_event_id[:8]})")

    # MemoryWriter.process_turn
    writer.process_turn("I work in DevOps", "Interesting!", session_id="audit")
    time.sleep(1.0)
    ok(f"MemoryWriter.process_turn (total memories: {len(mstore.get_all())})")

    writer.stop()
except Exception as e:
    import traceback; traceback.print_exc()
    fail(f"Mock stack: {e}")

# ─────────────────────────────────────────────────────────────────────────────
print("\n[4] TEST_HARNESS ↔ COMPONENTS")
# ─────────────────────────────────────────────────────────────────────────────
harness_src = open("test_harness.py", encoding="utf-8").read()
for component in ["EventBus","StateStore","TaskRegistry","RoutingMemory",
                  "IntentRouter","ResearchAgent","GeminiClient","MockLLMClient"]:
    if component in harness_src:
        ok(f"test_harness uses {component}")
    else:
        fail(f"test_harness missing {component}")

# ─────────────────────────────────────────────────────────────────────────────
print("\n[5] UI SERVER ↔ COMPONENTS")
# ─────────────────────────────────────────────────────────────────────────────
server_src = open(os.path.join("src","ui","server.py"), encoding="utf-8").read()
for component in ["EventBus","StateStore","TaskRegistry","MemoryStore","MemoryWriter",
                  "GeminiClient","MockLLMClient","ResearchAgent","AVA_MOCK_LLM"]:
    if component in server_src:
        ok(f"server.py uses {component}")
    else:
        fail(f"server.py missing {component}")

# ─────────────────────────────────────────────────────────────────────────────
print("\n[6] MISSING FROM UI — IntentRouter + RoutingMemory")
# ─────────────────────────────────────────────────────────────────────────────
for component in ["IntentRouter","RoutingMemory"]:
    if component not in server_src:
        warn(f"server.py does NOT use {component} — routing logic bypassed in UI")
    else:
        ok(f"server.py uses {component}")

# ─────────────────────────────────────────────────────────────────────────────
print("\n[7] FASTAPI ROUTES")
# ─────────────────────────────────────────────────────────────────────────────
try:
    from src.ui.server import app
    routes = {r.path for r in app.routes}
    for expected in ["/", "/ws", "/health"]:
        if expected in routes:
            ok(f"Route {expected} registered")
        else:
            fail(f"Route {expected} MISSING")
except Exception as e:
    fail(f"FastAPI app: {e}")

# ─────────────────────────────────────────────────────────────────────────────
print("\n[8] STATIC FILES")
# ─────────────────────────────────────────────────────────────────────────────
index = os.path.join("src","ui","static","index.html")
if os.path.exists(index):
    size = os.path.getsize(index)
    content = open(index, encoding='utf-8').read()
    checks_html = {
        "WebSocket connect code": "new WebSocket" in content,
        "chat action":            '"action":"chat"' in content or "'action':'chat'" in content or '"action", "chat"' in content or "action:'chat'" in content or 'action: "chat"' in content,
        "research action":        "research" in content,
        "get_memories action":    "get_memories" in content,
        "event log":              "event-log" in content or "event_log" in content,
        "memory panel":           "memory" in content.lower(),
    }
    ok(f"index.html exists ({size} bytes)")
    for check, result in checks_html.items():
        if result: ok(f"  index.html has {check}")
        else: warn(f"  index.html missing {check}")
else:
    fail("src/ui/static/index.html not found")

# ─────────────────────────────────────────────────────────────────────────────
print("\n[9] MOCK FLAG PROPAGATION")
# ─────────────────────────────────────────────────────────────────────────────
run_ui_src  = open("run_ui.py", encoding="utf-8").read()
server_src2 = open(os.path.join("src","ui","server.py"), encoding="utf-8").read()
store_src   = open(os.path.join("src","memory","store.py"), encoding="utf-8").read()
if "AVA_MOCK_LLM" in run_ui_src:
    ok("run_ui.py sets AVA_MOCK_LLM env var for --mock")
else:
    fail("run_ui.py does not set AVA_MOCK_LLM")
if "AVA_MOCK_LLM" in server_src2:
    ok("server.py reads AVA_MOCK_LLM env var")
else:
    fail("server.py does not read AVA_MOCK_LLM")
if "mock=True" in store_src or "self._mock" in store_src:
    ok("MemoryStore supports mock=True (no embedding API)")
else:
    fail("MemoryStore has no mock mode")

# ─────────────────────────────────────────────────────────────────────────────
print("\n" + "="*55)
print(f"  RESULTS: {len(PASS)} passed  |  {len(WARN)} warnings  |  {len(FAIL)} failed")
print("="*55)
if WARN:
    print("\nWarnings (not failures):")
    for w in WARN: print(f"  ! {w}")
if FAIL:
    print("\nFailed:")
    for f in FAIL: print(f"  ✗ {f}")
    sys.exit(1)
else:
    print("\n  ALL CHECKS PASSED")
