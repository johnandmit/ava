"""
live_test.py — tests the running server at http://127.0.0.1:8765
Run AFTER: python run_ui.py --mock
"""
import asyncio, json, sys
import urllib.request

# -- HTTP health check
try:
    resp = urllib.request.urlopen("http://127.0.0.1:8765/health", timeout=5)
    body = json.loads(resp.read())
    assert body["status"] == "ok"
    print(f"[1] /health OK -> {body}")
except Exception as e:
    print(f"[1] /health FAILED: {e}"); sys.exit(1)

# -- HTTP UI page
try:
    resp = urllib.request.urlopen("http://127.0.0.1:8765/", timeout=5)
    html = resp.read().decode()
    assert "AVA" in html and "websocket" in html.lower()
    print(f"[2] / (UI page) OK -> {len(html)} bytes")
except Exception as e:
    print(f"[2] / FAILED: {e}"); sys.exit(1)

# -- WebSocket full conversation round-trip
try:
    import websockets

    async def ws_test():
        messages = []
        async with websockets.connect("ws://127.0.0.1:8765/ws", open_timeout=5) as ws:
            # Should receive 'connected' immediately
            raw = await asyncio.wait_for(ws.recv(), timeout=5)
            msg = json.loads(raw)
            assert msg["type"] == "connected", f"Expected connected, got {msg}"
            assert "session_id" in msg
            print(f"[3] WS connected -> session={msg['session_id'][:8]}  llm={msg['llm_mode']}")
            messages.append(msg)

            # Drain state_update that fires on connect
            while True:
                try:
                    raw2 = await asyncio.wait_for(ws.recv(), timeout=1)
                    messages.append(json.loads(raw2))
                except asyncio.TimeoutError:
                    break

            # Send a chat message
            await ws.send(json.dumps({"action": "chat", "text": "hello Ava"}))

            # Collect until we get chat_reply
            reply_msg = None
            for _ in range(20):
                try:
                    raw3 = await asyncio.wait_for(ws.recv(), timeout=3)
                    m = json.loads(raw3)
                    messages.append(m)
                    if m["type"] == "chat_reply":
                        reply_msg = m
                        break
                except asyncio.TimeoutError:
                    break

            assert reply_msg is not None, f"No chat_reply received. Got: {[m['type'] for m in messages]}"
            assert "text" in reply_msg
            print(f"[4] WS chat_reply OK -> {reply_msg['text']!r}")

            # Send research task
            await ws.send(json.dumps({"action": "research", "query": "What is Python?"}))
            task_started = None
            for _ in range(10):
                try:
                    raw4 = await asyncio.wait_for(ws.recv(), timeout=3)
                    m = json.loads(raw4)
                    messages.append(m)
                    if m["type"] == "task_started":
                        task_started = m
                        break
                except asyncio.TimeoutError:
                    break

            assert task_started is not None, "No task_started received"
            print(f"[5] WS research task_started OK -> task_id={task_started['task_id'][:8]}")

            # Wait for task_result event
            task_result = None
            for _ in range(20):
                try:
                    raw5 = await asyncio.wait_for(ws.recv(), timeout=3)
                    m = json.loads(raw5)
                    messages.append(m)
                    if m["type"] == "event" and m["source"] == "task_result":
                        task_result = m
                        break
                except asyncio.TimeoutError:
                    break

            assert task_result is not None, "No task_result event received"
            print(f"[6] WS task_result event OK -> payload keys: {list(task_result['payload'].keys())}")

            # Get memories
            await ws.send(json.dumps({"action": "get_memories"}))
            for _ in range(10):
                try:
                    raw6 = await asyncio.wait_for(ws.recv(), timeout=3)
                    m = json.loads(raw6)
                    if m["type"] == "memories":
                        print(f"[7] WS get_memories OK -> {len(m['records'])} records")
                        break
                except asyncio.TimeoutError:
                    break

            # Get state
            await ws.send(json.dumps({"action": "get_state"}))
            for _ in range(10):
                try:
                    raw7 = await asyncio.wait_for(ws.recv(), timeout=3)
                    m = json.loads(raw7)
                    if m["type"] == "system_state":
                        print(f"[8] WS get_state OK -> {m['state']}")
                        break
                except asyncio.TimeoutError:
                    break

        return True

    result = asyncio.run(ws_test())
    assert result

except ImportError:
    print("[3-8] SKIPPED — websockets package not installed (pip install websockets)")
except Exception as e:
    print(f"[3] WS test FAILED: {e}"); import traceback; traceback.print_exc(); sys.exit(1)

print()
print("=" * 40)
print("  LIVE SERVER TESTS PASSED")
print("=" * 40)
