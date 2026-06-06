"""
memory_test.py — Phase 8 Memory Layer smoke test.
Runs without interactive input. Exits 0 on pass, 1 on fail.

Tests:
  1.  Imports clean
  2.  IMemoryStore interface satisfied by MemoryStore
  3.  MemoryStore boots with temp DB
  4.  write() + get()  — record persisted correctly
  5.  retrieve() — semantic similarity returns the written fact
  6.  pin() / unpin() — pinned flag toggled, pinned records always returned
  7.  delete() — record gone from DB
  8.  edit() — content + embedding updated
  9.  search() — substring search across content field
  10. ttl_candidates() — flags stale records correctly
  11. stats() — correct totals reported
  12. format_context_block() — produces expected string
  13. session_context() — dual-query deduplicates correctly
  14. Explicit trigger detection — _extract_explicit_fact helper
  15. MemoryWriter._parse_facts() — parses FACT: lines correctly
  16. MemoryWriter.process_turn() — fires background thread, fact lands in store
  17. MemoryWriter explicit trigger → EventBus → fact written in background
"""

import os
import sys
import tempfile
import time
import threading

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

print("\n" + "=" * 55)
print("  AVA MEMORY TEST  (Phase 8)")
print("=" * 55 + "\n")

# Isolated temp dir — no writes to real data/
TMP = tempfile.mkdtemp(prefix="ava_memory_")
DB_PATH = os.path.join(TMP, "memory_test.db")

# ------------------------------------------------------------------
# 1. Imports
# ------------------------------------------------------------------
print("[ 1. IMPORTS ]")
try:
    from src.memory.store  import MemoryStore
    from src.memory.writer import MemoryWriter, _extract_explicit_fact
    from src.core.interfaces import IMemoryStore
    from src.core.event_bus  import EventBus
    from src.core.mock_llm   import MockLLMClient
    ok("all memory imports clean")
except Exception as exc:
    fail("imports", str(exc))
    print("\nFATAL — cannot continue without imports")
    sys.exit(1)

# ------------------------------------------------------------------
# 2. IMemoryStore interface satisfied
# ------------------------------------------------------------------
print("\n[ 2. INTERFACE ]")
try:
    assert issubclass(MemoryStore, IMemoryStore), "MemoryStore must implement IMemoryStore"
    ok("MemoryStore satisfies IMemoryStore")
except Exception as exc:
    fail("IMemoryStore", str(exc))

# ------------------------------------------------------------------
# 3. Boot
# ------------------------------------------------------------------
print("\n[ 3. BOOT ]")
try:
    store = MemoryStore(db_path=DB_PATH)
    ok("MemoryStore boots with temp DB")
except Exception as exc:
    fail("MemoryStore boot", str(exc))
    sys.exit(1)

SESSION = "test_session_001"

# ------------------------------------------------------------------
# 4. write() + get()
# ------------------------------------------------------------------
print("\n[ 4. WRITE + GET ]")
try:
    rid = store.write(
        content="User's name is Alex",
        source="explicit",
        session_id=SESSION,
        tags=["personal"],
    )
    assert isinstance(rid, str) and len(rid) == 36, f"expected uuid, got {rid!r}"
    ok("write() returns a UUID string")

    record = store.get(rid)
    assert record is not None,           "get() returned None"
    assert record["content"] == "User's name is Alex"
    assert record["source"]  == "explicit"
    assert record["session_id"] == SESSION
    assert "personal" in record["tags"]
    assert record["pinned"] is False
    ok("get() returns correct record fields")
except Exception as exc:
    fail("write + get", str(exc))

# Write a couple more facts for later tests
rid2 = store.write(
    content="User prefers dark mode in all apps",
    source="conversation",
    session_id=SESSION,
    tags=["preference"],
)
rid3 = store.write(
    content="User works as a backend engineer",
    source="observation",
    session_id=SESSION,
)

# ------------------------------------------------------------------
# 5. retrieve() — semantic similarity
# ------------------------------------------------------------------
print("\n[ 5. RETRIEVE ]")
try:
    results = store.retrieve("what is the user's name?", top_k=3, threshold=0.70)
    contents = [r["content"] for r in results]
    assert any("Alex" in c for c in contents), \
        f"Expected name fact in results, got: {contents}"
    ok("retrieve() returns semantically relevant fact")

    # recall_count should have incremented
    updated = store.get(rid)
    assert updated["recall_count"] >= 1, \
        f"recall_count should be >= 1, got {updated['recall_count']}"
    ok("retrieve() increments recall_count")
except Exception as exc:
    fail("retrieve", str(exc))

# ------------------------------------------------------------------
# 6. pin() / unpin()
# ------------------------------------------------------------------
print("\n[ 6. PIN / UNPIN ]")
try:
    store.pin(rid2)
    r = store.get(rid2)
    assert r["pinned"] is True, "pin() should set pinned=True"
    ok("pin() sets pinned=True")

    # Pinned records should come back even with threshold=0.99
    results = store.retrieve("something completely unrelated xyz", top_k=1, threshold=0.99)
    ids = [r["id"] for r in results]
    assert rid2 in ids, f"Pinned record {rid2[:8]} missing from high-threshold retrieve"
    ok("pinned record always returned by retrieve()")

    store.unpin(rid2)
    r = store.get(rid2)
    assert r["pinned"] is False, "unpin() should set pinned=False"
    ok("unpin() sets pinned=False")
except Exception as exc:
    fail("pin/unpin", str(exc))

# ------------------------------------------------------------------
# 7. delete()
# ------------------------------------------------------------------
print("\n[ 7. DELETE ]")
try:
    temp_id = store.write(
        content="Temporary fact to delete",
        source="conversation",
        session_id=SESSION,
    )
    assert store.get(temp_id) is not None, "record should exist before delete"
    store.delete(temp_id)
    assert store.get(temp_id) is None, "record should be None after delete"
    ok("delete() removes record from DB")
except Exception as exc:
    fail("delete", str(exc))

# ------------------------------------------------------------------
# 8. edit()
# ------------------------------------------------------------------
print("\n[ 8. EDIT ]")
try:
    store.edit(rid, "User's name is Alexander")
    updated = store.get(rid)
    assert updated["content"] == "User's name is Alexander", \
        f"edit() should update content, got {updated['content']!r}"
    ok("edit() updates content field")

    # Verify embedding was updated — re-retrieve should still surface it
    results = store.retrieve("what is the user's name?", top_k=3, threshold=0.70)
    contents = [r["content"] for r in results]
    assert any("Alexander" in c for c in contents), \
        f"Re-embedded record should be retrievable, got: {contents}"
    ok("edit() re-embeds — record still retrievable after edit")
except Exception as exc:
    fail("edit", str(exc))

# ------------------------------------------------------------------
# 9. search()
# ------------------------------------------------------------------
print("\n[ 9. SEARCH ]")
try:
    results = store.search("engineer")
    assert len(results) >= 1, f"Expected >=1 result for 'engineer', got {len(results)}"
    assert all("engineer" in r["content"].lower() for r in results), \
        "search() returned record without 'engineer' in content"
    ok("search() finds substring match")

    results_none = store.search("zzznomatchzzz")
    assert results_none == [], f"Expected empty list for no match, got {results_none}"
    ok("search() returns [] for no match")
except Exception as exc:
    fail("search", str(exc))

# ------------------------------------------------------------------
# 10. ttl_candidates()
# ------------------------------------------------------------------
print("\n[ 10. TTL CANDIDATES ]")
try:
    # Write a record and manually set its timestamp to 100 days ago via sqlite
    import sqlite3, time as _time
    old_rid = store.write(
        content="Very old fact nobody recalls",
        source="conversation",
        session_id=SESSION,
    )
    cutoff = int(_time.time()) - (95 * 86400)   # 95 days ago
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "UPDATE memories SET timestamp = ?, recall_count = 0 WHERE id = ?",
            (cutoff, old_rid),
        )
        conn.commit()

    candidates = store.ttl_candidates()
    candidate_ids = [r["id"] for r in candidates]
    assert old_rid in candidate_ids, \
        f"Old un-recalled record {old_rid[:8]} should be a TTL candidate"
    ok("ttl_candidates() flags stale un-recalled records")

    # Normal records (recently written, recall_count > 0) should NOT appear
    assert rid not in candidate_ids, \
        "Recalled record should NOT be a TTL candidate"
    ok("ttl_candidates() excludes recently recalled records")
except Exception as exc:
    fail("ttl_candidates", str(exc))

# ------------------------------------------------------------------
# 11. stats()
# ------------------------------------------------------------------
print("\n[ 11. STATS ]")
try:
    s = store.stats()
    assert isinstance(s["total"], int) and s["total"] >= 3
    assert isinstance(s["pinned"], int)
    assert isinstance(s["by_source"], dict)
    ok(f"stats() returns valid dict — total={s['total']}, pinned={s['pinned']}")
except Exception as exc:
    fail("stats", str(exc))

# ------------------------------------------------------------------
# 12. format_context_block()
# ------------------------------------------------------------------
print("\n[ 12. FORMAT CONTEXT BLOCK ]")
try:
    records = [
        {"content": "User's name is Alex", "id": "x", "pinned": False},
        {"content": "User prefers dark mode", "id": "y", "pinned": False},
    ]
    block = store.format_context_block(records)
    assert "What you know about this user:" in block
    assert "User's name is Alex" in block
    assert "User prefers dark mode" in block
    ok("format_context_block() produces correct block")

    empty_block = store.format_context_block([])
    assert empty_block == "", f"Empty records should yield empty string, got {empty_block!r}"
    ok("format_context_block([]) returns empty string")
except Exception as exc:
    fail("format_context_block", str(exc))

# ------------------------------------------------------------------
# 13. session_context() — dual-query deduplication
# ------------------------------------------------------------------
print("\n[ 13. SESSION CONTEXT ]")
try:
    results = store.session_context("what do I know about the user?", top_k=5)
    ids = [r["id"] for r in results]
    # No duplicates
    assert len(ids) == len(set(ids)), "session_context() returned duplicate records"
    ok("session_context() deduplicates correctly")
    ok(f"session_context() returned {len(results)} record(s)")
except Exception as exc:
    fail("session_context", str(exc))

# ------------------------------------------------------------------
# 14. Explicit trigger detection
# ------------------------------------------------------------------
print("\n[ 14. EXPLICIT TRIGGER DETECTION ]")
trigger_cases = [
    ("remember that I love jazz music",         "I love jazz music"),
    ("please remember my dog is called Biscuit", "my dog is called Biscuit"),
    ("note that I'm allergic to peanuts",       "I'm allergic to peanuts"),
    ("don't forget I prefer morning meetings",  "I prefer morning meetings"),
    ("make a note that I use Linux",            "I use Linux"),
    ("keep in mind that I'm vegetarian",        "I'm vegetarian"),
]
no_trigger_cases = [
    "what's the weather like?",
    "hello, how are you?",
    "set a timer for 5 minutes",
]

for text, expected_fragment in trigger_cases:
    fact = _extract_explicit_fact(text)
    if fact is None:
        fail(f"trigger: {text[:40]!r}", "returned None, expected a fact")
    elif expected_fragment.lower() not in fact.lower():
        fail(f"trigger: {text[:40]!r}", f"got {fact!r}, expected fragment {expected_fragment!r}")
    else:
        ok(f"trigger detected: {text[:40]!r}")

for text in no_trigger_cases:
    fact = _extract_explicit_fact(text)
    if fact is not None:
        fail(f"no-trigger: {text[:40]!r}", f"should be None, got {fact!r}")
    else:
        ok(f"no trigger (correct): {text[:30]!r}")

# ------------------------------------------------------------------
# 15. MemoryWriter._parse_facts()
# ------------------------------------------------------------------
print("\n[ 15. PARSE_FACTS ]")
try:
    raw = (
        "FACT: User's favourite language is Python\n"
        "FACT: User works remotely\n"
        "Some other text that should be ignored\n"
        "FACT: User has two cats\n"
        "  fact: lower-case should still work\n"   # lowercase
    )
    facts = MemoryWriter._parse_facts(raw)
    assert len(facts) == 4, f"Expected 4 facts, got {len(facts)}: {facts}"
    assert "User's favourite language is Python" in facts
    assert "User works remotely" in facts
    assert "User has two cats" in facts
    ok("_parse_facts() extracts all FACT: lines (case-insensitive)")

    assert MemoryWriter._parse_facts("nothing here") == [], \
        "Expected empty list for no FACT: lines"
    ok("_parse_facts() returns [] when no FACT: lines")
except Exception as exc:
    fail("_parse_facts", str(exc))

# ------------------------------------------------------------------
# 16. MemoryWriter.process_turn() — background extraction
# ------------------------------------------------------------------
print("\n[ 16. PROCESS_TURN — BACKGROUND EXTRACTION ]")
try:
    # MockLLMClient always returns "Echo: …" — not a valid FACT: line.
    # Patch it to return a proper extraction response.
    class FakeLLM:
        def generate(self, prompt: str, system: str = "") -> str:
            return "FACT: User loves hiking in the mountains\nFACT: User has a border collie named Max"

    bus    = EventBus(db_path=os.path.join(TMP, "events.db"))
    writer = MemoryWriter(store=store, llm=FakeLLM(), event_bus=bus, session_id=SESSION)
    writer.start()

    writer.process_turn(
        user_text="I spent the weekend hiking. My dog Max came along.",
        assistant_reply="That sounds wonderful! Border collies love the outdoors.",
        session_id=SESSION,
    )

    # Give the background thread up to 15s to finish
    deadline = time.time() + 15
    found = False
    while time.time() < deadline:
        time.sleep(0.5)
        results = store.search("hiking")
        if any("hiking" in r["content"].lower() for r in results):
            found = True
            break

    assert found, "Background extraction did not write hiking fact within 15s"
    ok("process_turn() writes extracted facts in background thread")

    max_results = store.search("border collie")
    assert any("Max" in r["content"] for r in max_results), \
        "Expected 'Max' fact in store after extraction"
    ok("process_turn() writes multiple facts per turn")

    writer.stop()
    ok("writer.stop() unsubscribes cleanly")
except Exception as exc:
    fail("process_turn", str(exc))

# ------------------------------------------------------------------
# 17. MemoryWriter explicit trigger via EventBus
# ------------------------------------------------------------------
print("\n[ 17. EXPLICIT TRIGGER VIA EVENTBUS ]")
try:
    from src.core.types import Event, EventSource, EventPriority

    bus2   = EventBus(db_path=os.path.join(TMP, "events2.db"))
    writer2 = MemoryWriter(
        store=store, llm=MockLLMClient(), event_bus=bus2, session_id=SESSION
    )
    writer2.start()

    trigger_event = Event(
        source=EventSource.USER_TEXT,
        priority=EventPriority.P1,
        payload={"text": "remember that I drink my coffee black"},
    )
    bus2.publish(trigger_event)

    # Dispatch the event — EventBus doesn't auto-dispatch in tests; call subscribers manually.
    # Actually EventBus.publish() calls callbacks synchronously if we check how it works.
    # Let's wait a short moment for the background write thread.
    deadline = time.time() + 10
    found = False
    while time.time() < deadline:
        time.sleep(0.3)
        hits = store.search("coffee")
        if hits:
            found = True
            break

    assert found, "Explicit trigger via EventBus did not write fact within 10s"
    ok("explicit trigger via EventBus writes fact to MemoryStore")

    writer2.stop()
except Exception as exc:
    fail("explicit trigger via EventBus", str(exc))

# ------------------------------------------------------------------
# Summary
# ------------------------------------------------------------------
print("\n" + "=" * 55)
total = len(PASS) + len(FAIL)
print(f"  {len(PASS)}/{total} passed   {len(FAIL)} failed")
print("=" * 55)

if FAIL:
    print("\nFailed tests:")
    for f in FAIL:
        print(f"  - {f}")
    sys.exit(1)
else:
    print("\n  All memory tests passed.")
    sys.exit(0)
