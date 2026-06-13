"""
src/ui/server.py — Ava Testing UI Backend

FastAPI + WebSocket server that wires all Ava components into a real-time
web-based testing interface.

Architecture:
  - One session per WebSocket connection (isolated state per browser tab)
  - All Ava components instantiated fresh per session
  - EventBus subscriber pushes events to WS in real-time
  - REST endpoints for memory inspection, event history, task list

Run via:  python run_ui.py
          (or: uvicorn src.ui.server:app --reload --port 8765)
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import threading
import uuid
from datetime import datetime
from typing import Any, Optional

# ── make project root importable ──────────────────────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.core.event_bus      import EventBus
from src.core.state_store    import StateStore
from src.core.task_registry  import TaskRegistry
from src.core.routing_memory import RoutingMemory
from src.core.types          import (
    Event, EventPriority, EventSource,
    UserState, AssistantState,
    RouterInput, ExpectedDuration, RouterAction,
)
from src.core.llm            import GeminiClient, QuotaExhaustedError
from src.core.mock_llm       import MockLLMClient
from src.attention.router    import IntentRouter
from src.brain.agent         import ResearchAgent
from src.memory.store            import MemoryStore
from src.memory.writer           import MemoryWriter
from src.memory.conversation_store import ConversationStore
from src.voice.prompts           import AVA_SYSTEM, ACK_SYSTEM, CLARIFY_SYSTEM
from src.voice.tts           import EdgeTTSEngine, TTS_AVAILABLE, VOICES, DEFAULT_VOICE

# Vision + Hands (optional deps — degrade gracefully if not installed)
try:
    from src.vision.capture  import ScreenCapture
    from src.vision.analyzer import VisionAnalyzer
    from src.vision.watcher  import VisionWatcher
    _VISION_AVAILABLE = True
except Exception:
    _VISION_AVAILABLE = False

try:
    from src.hands.planner  import HandsPlanner
    from src.hands.executor import HandsExecutor
    _HANDS_AVAILABLE = True
except Exception:
    _HANDS_AVAILABLE = False

# ── app ───────────────────────────────────────────────────────────────────────
app = FastAPI(title="Ava Dev UI", version="0.1.0")

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(STATIC_DIR, exist_ok=True)

# ── Quota error message shown in the UI ──────────────────────────────────────

# -- Shared history (persists across reconnects) --
_shared_history: list[dict] = []

_QUOTA_MSG = (
    "⚠️ **All Gemini API keys are quota-exhausted** on both the primary model "
    "(`gemini-3.1-flash-lite`) and the Live API fallback "
    "(`gemini-3.1-flash-live-preview`).\n\n"
    "Chat is temporarily unavailable. Your keys will automatically reset "
    "tomorrow (free-tier daily limit).\n"
    "You can add more keys to `.env` under `GEMINI_KEYS` to restore service sooner."
)


# ─────────────────────────────────────────────────────────────────────────────
# Session — one per WebSocket connection
# ─────────────────────────────────────────────────────────────────────────────

class AvaSession:
    """
    Full Ava stack for one browser tab.
    Isolated temp DB files so sessions don't collide.
    """

    def __init__(self, session_id: str, ws: WebSocket, use_mock: bool = False):
        self.session_id = session_id
        self.ws         = ws
        self.loop       = asyncio.get_event_loop()

        # Temp dir for isolated SQLite DBs
        self._tmpdir = tempfile.mkdtemp(prefix=f"ava_ui_{session_id[:8]}_")

        # Core components
        self.bus      = EventBus(db_path=os.path.join(self._tmpdir, "events.db"))
        self.state    = StateStore(persist_path=os.path.join(self._tmpdir, "state.json"))
        self.tasks    = TaskRegistry(persist_path=os.path.join(self._tmpdir, "tasks.json"))
        self.routing  = RoutingMemory(persist_path=os.path.join(self._tmpdir, "routing.json"))
        self.mem      = MemoryStore(mock=use_mock)  # persistent: data/memory.db
        self.router   = IntentRouter(self.state, self.tasks, self.routing)

        # LLM — use mock if flag is set, otherwise try real
        if use_mock:
            self.llm = MockLLMClient()
        else:
            try:
                self.llm = GeminiClient()
            except RuntimeError:
                self.llm = MockLLMClient()

        # Memory writer
        self.writer = MemoryWriter(
            store=self.mem,
            llm=self.llm,
            event_bus=self.bus,
            session_id=session_id,
        )
        self.writer.start()

        # ── Vision (optional — needs mss + Pillow) ────────────────────────────
        self._vision_watcher: Optional[Any] = None
        if _VISION_AVAILABLE:
            try:
                _capture  = ScreenCapture(scale=0.5)
                _analyzer = VisionAnalyzer(self.llm)
                self._vision_watcher = VisionWatcher(
                    capture=_capture,
                    analyzer=_analyzer,
                    event_bus=self.bus,
                    routing_memory=self.routing,
                )
            except Exception as exc:
                print(f"[AvaSession] Vision init failed: {exc}")

        # ── Hands (optional — needs pyautogui + pygetwindow) ──────────────────
        self._hands_executor: Optional[Any] = None
        self._hands_planner:  Optional[Any] = None
        if _HANDS_AVAILABLE:
            try:
                self._hands_executor = HandsExecutor()
                self._hands_planner  = HandsPlanner(self.llm)
            except Exception as exc:
                print(f"[AvaSession] Hands init failed: {exc}")

        # ── TTS (optional — needs pip install edge-tts) ───────────────────────
        self._tts: Optional[Any] = None
        if TTS_AVAILABLE:
            try:
                self._tts = EdgeTTSEngine(voice=DEFAULT_VOICE)
            except Exception as exc:
                print(f"[AvaSession] TTS init failed: {exc}")

        # Conversation history shared across reconnects
        self.history: list[dict] = _shared_history

        # Phase 5.3 — queue drain
        self._pending_results: list[Event] = []  # TASK_RESULT events queued while user is active
        self._in_chat: bool = False               # True only during handle_chat execution

        # Subscribe to ALL events — push them to WS in real-time
        self.bus.subscribe(None, self._on_event)

        # Initial state
        self.state.set("user_state",      UserState.SILENT.value)
        self.state.set("assistant_state", AssistantState.WAITING.value)

    # ── EventBus → WebSocket bridge ──────────────────────────────────────────

    def _on_event(self, event: Event) -> None:
        """Called from EventBus thread. Schedule WS send on the event loop."""
        msg = {
            "type":      "event",
            "id":        event.id,
            "source":    event.source.value,
            "priority":  event.priority.value,
            "state":     event.state.value,
            "payload":   event.payload,
            "created_at": event.created_at.isoformat(),
        }
        asyncio.run_coroutine_threadsafe(self._send(msg), self.loop)
        if event.source == EventSource.TASK_RESULT:
            asyncio.run_coroutine_threadsafe(self._enqueue_or_surface_result(event), self.loop)
        if event.source == EventSource.VISION:
            asyncio.run_coroutine_threadsafe(self._handle_vision_obs(event), self.loop)

    # ── Phase 5.3 — queue drain ──────────────────────────────────────────────

    async def _enqueue_or_surface_result(self, event: Event) -> None:
        """Queue task result if user is mid-conversation; surface immediately if idle."""
        if self._in_chat:
            self._pending_results.append(event)
        else:
            await self._surface_result(event)

    async def _surface_result(self, event: Event) -> None:
        """Push one TASK_RESULT event to the chat window and extract memory."""
        p         = event.payload
        task_name = p.get("task_name", "Task")
        if "result" in p:
            await self.push(
                "chat_reply",
                text=p["result"],
                event_id=event.id,
                action="task_result",
                quota_hit=False,
                task_name=task_name,
            )
            self.writer.process_turn(
                user_text=f"Research task: {task_name}",
                assistant_reply=p["result"],
                session_id=self.session_id,
            )
        elif "error" in p:
            await self.push(
                "chat_reply",
                text=f"\u26a0\ufe0f Task '{task_name}' failed: {p['error']}",
                event_id=event.id,
                action="task_error",
                quota_hit=False,
            )

    async def _drain_queue(self) -> None:
        """
        Drain pending TASK_RESULTs queued while the user was active.

        - 0 results  : no-op
        - 1 result   : surface it normally (full text)
        - 2+ results : ask LLM for a "while you were away" summary, then
                       extract memories for each result in the background
        """
        if not self._pending_results:
            return

        results, self._pending_results = self._pending_results, []

        if len(results) == 1:
            await self._surface_result(results[0])
            return

        # Multiple results — build a "while you were away" summary
        parts = []
        for ev in results:
            p    = ev.payload
            name = p.get("task_name", "Task")
            body = p.get("result") or p.get("error") or "(no output)"
            parts.append(f"TASK: {name}\nOUTPUT: {body[:400]}")

        prompt = (
            f"{len(results)} background tasks finished while you were in a conversation.\n"
            "Write a concise summary (3-5 sentences) covering what was accomplished, "
            "then list each task in one bullet line with a status emoji (✅/❌).\n\n"
            + "\n\n---\n\n".join(parts)
        )
        summary, quota_hit = self._safe_generate(prompt, system=AVA_SYSTEM)

        await self.push(
            "chat_reply",
            text=summary,
            action="task_result",
            quota_hit=quota_hit,
            task_name=f"{len(results)} tasks complete",
        )

        # Background memory extraction for each completed task
        if not quota_hit:
            for ev in results:
                p = ev.payload
                if "result" in p:
                    self.writer.process_turn(
                        user_text=f"Research task: {p.get('task_name', '')}",
                        assistant_reply=p["result"],
                        session_id=self.session_id,
                    )

    async def _send(self, msg: dict) -> None:
        try:
            await self.ws.send_text(json.dumps(msg))
        except Exception:
            pass  # WS already closed

    # ── Helpers ──────────────────────────────────────────────────────────────

    async def push(self, msg_type: str, **kwargs) -> None:
        """Push a structured message to the browser."""
        await self._send({"type": msg_type, **kwargs})

    async def _push_quota_banner(self) -> None:
        """Send a dedicated quota-exhausted notice to the UI."""
        await self.push("quota_exhausted",
                        message="All Gemini API keys are quota-exhausted on both "
                                "gemini-3.1-flash-lite and the Live API fallback. "
                                "Keys reset daily. Add more keys to .env to restore sooner.")

    def teardown(self) -> None:
        self.writer.stop()
        if self._vision_watcher and self._vision_watcher.is_running:
            self._vision_watcher.stop()

    # ── LLM call wrapper ─────────────────────────────────────────────────────

    def _safe_generate(self, prompt: str, system: str = "") -> tuple[str, bool]:
        """
        Call llm.generate(); catch QuotaExhaustedError gracefully.
        Returns (reply_text, quota_hit).
        """
        try:
            return self.llm.generate(prompt, system=system), False
        except QuotaExhaustedError:
            return _QUOTA_MSG, True
        except Exception as exc:
            return f"[LLM error: {exc}]", False

    def _safe_chat(self, message: str, history: list[dict],
                   system: str = "") -> tuple[str, list[dict], bool]:
        """
        Call llm.chat(); catch QuotaExhaustedError gracefully.
        Returns (reply_text, updated_history, quota_hit).
        """
        try:
            reply, updated = self.llm.chat(message=message, history=history, system=system)
            return reply, updated, False
        except QuotaExhaustedError:
            return _QUOTA_MSG, history, True  # keep history unchanged on quota
        except Exception as exc:
            return f"[LLM error: {exc}]", history, False

    # ── Message handlers ─────────────────────────────────────────────────────

    async def handle_chat(self, text: str) -> None:
        """User sends a chat message → IntentRouter decides action → LLM responds."""
        self._in_chat = True  # block queue drain until we finish replying
        # Publish USER_TEXT event
        event = Event(
            source=EventSource.USER_TEXT,
            priority=EventPriority.P1,
            payload={"text": text, "session_id": self.session_id},
        )
        self.bus.publish(event)

        # Classify duration and run through the router
        duration = IntentRouter.classify_duration(text)
        router_input = RouterInput(
            source=EventSource.USER_TEXT,
            priority=EventPriority.P1,
            expected_duration=duration,
            user_state=UserState(self.state.get("user_state", UserState.SILENT.value)),
            assistant_state=AssistantState(self.state.get("assistant_state", AssistantState.WAITING.value)),
            active_task_count=len(self.tasks.get_active()),
            awaiting_clarification=self.routing.get("awaiting_clarification", False),
        )
        action = self.router.route(router_input)
        await self.push("router_action", action=action.value, duration=duration.value)

        # Update state
        self.state.set("user_state", UserState.SPEAKING.value)
        self.state.set("assistant_state", AssistantState.WAITING.value)
        await self.push("state_update", user_state="speaking", assistant_state="waiting")

        # Memory context for LLM
        # Phase 8.3 — session_context: recency + semantic retrieval merged
        memories = self.mem.session_context(text, top_k=5)
        # Phase 8.4 — supplement with keyword hits for any named entities in the message
        topic_hits = self.mem.mid_session_context(text, top_k=3)
        seen_mem_ids = {r["id"] for r in memories}
        for r in topic_hits:
            if r["id"] not in seen_mem_ids:
                memories.append(r)
                seen_mem_ids.add(r["id"])
        memory_block = self.mem.format_context_block(memories) if memories else ""

        system = AVA_SYSTEM
        if memory_block:
            system += f"\n[MEMORY CONTEXT]\n{memory_block}\n"

        # ── Act on router decision ──────────────────────────────────────

        quota_hit = False

        if action == RouterAction.CLARIFY:
            # Ask a clarifying question instead of answering
            self.routing.set("awaiting_clarification", True)
            self.state.set("assistant_state", AssistantState.CLARIFYING.value)
            await self.push("assistant_typing", value=True)
            reply, quota_hit = self._safe_generate(
                f'The user said: "{text}"', system=CLARIFY_SYSTEM
            )
            await self.push("assistant_typing", value=False)

        elif action == RouterAction.ACKNOWLEDGE_AND_WORK:
            # Acknowledge immediately, then spawn a ResearchAgent
            await self.push("assistant_typing", value=True)
            reply, quota_hit = self._safe_generate(
                f'The user said: "{text}"', system=ACK_SYSTEM
            )
            await self.push("assistant_typing", value=False)

            if not quota_hit:
                # Only spawn background research when LLM is live
                agent = ResearchAgent(
                    task_name=text[:60],
                    query=text,
                    task_registry=self.tasks,
                    event_bus=self.bus,
                    llm=self.llm,
                    user_context=memory_block,  # Phase 8.5
                )
                agent.start()
                await self.push("task_started",
                                task_id=agent.task.task_id,
                                task_name=agent.task.task_name)

        else:
            # ANSWER_NOW, WAIT_FOR_RESULT, INTERRUPT — respond directly
            if self.routing.get("awaiting_clarification"):
                self.routing.clear("awaiting_clarification")

            await self.push("assistant_typing", value=True)
            reply, self.history, quota_hit = self._safe_chat(
                message=text,
                history=self.history,
                system=system,
            )
            await self.push("assistant_typing", value=False)

        # Surface quota banner in the UI if keys are spent
        if quota_hit:
            await self._push_quota_banner()

        # Publish assistant reply to event log
        reply_event = Event(
            source=EventSource.SYSTEM,
            priority=EventPriority.P2,
            payload={"text": reply, "role": "assistant"},
        )
        self.bus.publish(reply_event)
        self.bus.mark_consumed(event.id)

        # Fire memory extraction in background (skip on quota — no LLM available)
        if not quota_hit:
            self.writer.process_turn(
                user_text=text,
                assistant_reply=reply,
                session_id=self.session_id,
            )

        await self.push("chat_reply", text=reply, event_id=reply_event.id,
                        action=action.value, quota_hit=quota_hit, speak=not quota_hit)

        # Auto-trigger server-side TTS if configured
        if (not quota_hit
                and self.routing.get("tts_enabled")
                and self.routing.get("tts_backend") == "server"):
            voice = self.routing.get("tts_voice", DEFAULT_VOICE)
            await self.handle_tts(reply, voice=voice)

        # Restore state
        self.state.set("user_state", UserState.SILENT.value)
        self.state.set("assistant_state", AssistantState.WAITING.value)
        await self.push("state_update", user_state="silent", assistant_state="waiting")

        # Phase 5.3 — drain any task results that queued while we were replying
        self._in_chat = False
        await self._drain_queue()

    async def handle_research(self, query: str) -> None:
        """Spawn a ResearchAgent background task."""
        # Phase 8.5 — pull memory context scoped to the query
        ctx  = self.mem.session_context(query, top_k=3)
        ctx += [r for r in self.mem.mid_session_context(query, top_k=2)
                if r['id'] not in {x['id'] for x in ctx}]
        user_context = self.mem.format_context_block(ctx) if ctx else ''
        agent = ResearchAgent(
            task_name=f"research: {query[:40]}",
            query=query,
            task_registry=self.tasks,
            event_bus=self.bus,
            llm=self.llm,
            user_context=user_context,  # Phase 8.5
        )
        agent.start()
        await self.push("task_started",
                        task_id=agent.task.task_id,
                        task_name=agent.task.task_name)

    async def handle_publish_event(self, source: str, priority: int, payload: dict) -> None:
        """Manually publish an arbitrary event (for testing)."""
        try:
            event = Event(
                source=EventSource(source),
                priority=EventPriority(priority),
                payload=payload,
            )
            eid = self.bus.publish(event)
            await self.push("event_published", event_id=eid)
        except Exception as exc:
            await self.push("error", message=str(exc))

    async def handle_get_memories(self, query: str = "", top_k: int = 10) -> None:
        if query:
            records = self.mem.retrieve(query, top_k=top_k, threshold=0.0)
        else:
            records = self.mem.get_all()[:top_k]
        await self.push("memories", records=records)

    async def handle_get_conversations(self, limit: int = 50) -> None:
        """Retrieve conversation history."""
        conversations = self.conv_store.get_all(limit=limit)
        await self.push("conversations", conversations=conversations)

    async def handle_export_memories(self) -> None:
        """Export memories as JSON."""
        records = self.mem.get_all()
        await self.push("export_memories", data=records)

    async def handle_export_conversations(self) -> None:
        """Export conversations as JSON."""
        conversations = self.conv_store.get_all()
        await self.push("export_conversations", data=conversations)

    async def handle_get_tasks(self) -> None:
        tasks = [
            {
                "task_id":   t.task_id,
                "task_name": t.task_name,
                "status":    t.status.value,
                "started_at": t.started_at.isoformat(),
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
                "error":     t.error,
            }
            for t in self.tasks.get_all()
        ]
        await self.push("tasks", tasks=tasks)

    async def handle_get_events(self) -> None:
        events = self.bus.get_history()
        serialized = [
            {
                "id":       e.id,
                "source":   e.source.value,
                "priority": e.priority.value,
                "state":    e.state.value,
                "payload":  e.payload,
                "created_at": e.created_at.isoformat(),
            }
            for e in events[:50]  # cap at 50
        ]
        await self.push("event_history", events=serialized)

    async def handle_get_state(self) -> None:
        snap = self.state.snapshot()
        mem_stats = self.mem.stats()
        key_count = len(self.llm.keys) if hasattr(self.llm, "keys") else 0
        await self.push("system_state",
                        state=snap.data,
                        memory_stats=mem_stats,
                        active_tasks=len(self.tasks.get_active()),
                        key_count=key_count)

    async def handle_clear_history(self) -> None:
        _shared_history.clear()
        self.history = _shared_history
        await self.push("history_cleared")

    async def handle_add_key(self, key: str) -> None:
        key = key.strip()
        if not key:
            await self.push("error", message="Key cannot be empty")
            return
        if hasattr(self.llm, "keys"):
            if key not in self.llm.keys:
                self.llm.keys.append(key)
            count = len(self.llm.keys)
            await self.push("key_added", key_count=count,
                            masked=f"…{key[-4:]}" if len(key) >= 4 else "****")
        else:
            await self.push("error", message="Key management only available in Gemini mode")

    async def handle_pin_memory(self, record_id: str) -> None:
        self.mem.pin(record_id)
        await self.push("memory_pinned", record_id=record_id)

    async def handle_delete_memory(self, record_id: str) -> None:
        self.mem.delete(record_id)
        await self.push("memory_deleted", record_id=record_id)

    # ── Vision handlers ──────────────────────────────────────────────────────

    async def _handle_vision_obs(self, event: Event) -> None:
        """Push a VISION event to the Vision panel in the UI."""
        p = event.payload
        await self.push(
            "vision_observation",
            priority    = p.get("priority",    "P3"),
            event_type  = p.get("event_type",  "screen_change"),
            description = p.get("description", ""),
            captured_at = p.get("captured_at", ""),
        )
        # Mirror P0/P1 alerts directly into the chat window as well
        if p.get("priority") in ("P0", "P1"):
            await self.push(
                "chat_reply",
                text      = f"[Vision alert] {p.get('description', '')}",
                event_id  = event.id,
                action    = "vision_alert",
                quota_hit = False,
            )

    async def handle_vision_toggle(
        self, enabled: bool, context: str = "", interval: float = 5.0
    ) -> None:
        """Enable or disable the screen watcher and update RoutingMemory."""
        self.routing.set("vision_enabled", enabled)
        if context:
            self.routing.set("watch_context", context)
        self.routing.set("vision_interval", interval)

        if self._vision_watcher is None:
            await self.push(
                "vision_status",
                available = False,
                enabled   = False,
                error     = "Vision unavailable — install: pip install mss Pillow",
            )
            return

        if enabled and not self._vision_watcher.is_running:
            self._vision_watcher.start()
        elif not enabled and self._vision_watcher.is_running:
            # Don't hard-stop the thread — just disable via RoutingMemory (it checks)
            pass  # watcher will pause on next loop iteration

        await self.push(
            "vision_status",
            available = True,
            enabled   = enabled,
            context   = context or self.routing.get("watch_context", "general monitoring"),
            interval  = interval,
        )

    # ── Hands handlers ───────────────────────────────────────────────────────

    async def handle_hands_command(self, text: str, confirmed: bool = False) -> None:
        """Plan and execute a natural-language computer-control command."""
        if self._hands_planner is None or self._hands_executor is None:
            await self.push(
                "hands_result",
                success = False,
                error   = "Hands unavailable — install: pip install pyautogui pygetwindow",
                summary = "",
                results = [],
            )
            return

        await self.push("hands_planning", text=text)
        plan = self._hands_planner.plan(text)
        await self.push("hands_plan", actions=plan.actions, summary=plan.summary)

        if not plan.actions:
            await self.push(
                "hands_result",
                success = False,
                error   = "No actions generated — try a more specific command.",
                summary = plan.summary,
                results = [],
            )
            return

        results    = self._hands_executor.execute_plan(plan.actions, confirmed=confirmed)
        serialized = [r.to_dict() for r in results]
        success    = all(r.success for r in results)

        evt = Event(
            source   = EventSource.SYSTEM,
            priority = EventPriority.P2,
            payload  = {
                "action":  "hands_executed",
                "summary": plan.summary,
                "success": success,
                "results": serialized,
            },
        )
        self.bus.publish(evt)

        await self.push(
            "hands_result",
            success = success,
            summary = plan.summary,
            results = serialized,
            error   = "",
        )

    async def handle_ttl_review(self) -> None:
        """Phase 8.6 — Return stale memory candidates for user review."""
        candidates = self.mem.ttl_candidates()
        await self.ws.send_json({
            "type": "ttl_candidates",
            "items": [
                {
                    "id":        r["id"],
                    "content":   r["content"],
                    "source":    r["source"],
                    "timestamp": r["timestamp"],
                    "tags":      r["tags"],
                }
                for r in candidates
            ],
        })

    async def handle_memory_action(self, action: str, record_id: str,
                                   new_content: str = "") -> None:
        """Phase 8.6 — pin / unpin / delete / edit a memory record."""
        if action == "pin":
            self.mem.pin(record_id)
        elif action == "unpin":
            self.mem.unpin(record_id)
        elif action == "delete":
            self.mem.delete(record_id)
        elif action == "edit" and new_content:
            self.mem.edit(record_id, new_content)
        else:
            return
        await self.ws.send_json({"type": "memory_action_ok", "action": action,
                                 "id": record_id})

    async def handle_conversation_end(self, session_id: str, title: str, summary: str) -> None:
        """Mark a conversation as ended and store its summary."""
        self.conv_store.update(
            conversation_id=self._get_active_conversation_id(session_id),
            title=title,
            summary=summary,
            end_time=datetime.now().isoformat()
        )
        await self.push("conversation_ended")

    def _get_active_conversation_id(self, session_id: str) -> int:
        """Helper to get the active conversation ID for a session."""
        conversations = self.conv_store.get_by_session(session_id)
        if conversations:
            return conversations[0]["id"]
        return self.conv_store.create(session_id, "Untitled", "")

    async def handle_tts(self, text: str, voice: str = DEFAULT_VOICE) -> None:
        """Convert text to MP3 audio and stream to browser as base64."""
        if self._tts is None:
            await self.push("tts_unavailable",
                            message="Install edge-tts for server-side TTS: pip install edge-tts")
            return
        if not text.strip():
            return
        try:
            import base64
            if voice != self._tts.voice:
                self._tts.set_voice(voice)
            audio = await self._tts.synthesize(text)
            await self.push("audio",
                            data=base64.b64encode(audio).decode(),
                            fmt="mp3")
        except Exception as exc:
            await self.push("tts_error", message=str(exc))

    async def handle_voice_config(self, enabled: bool, voice: str, backend: str) -> None:
        """Persist voice preferences in RoutingMemory so they survive drain/reconnect."""
        self.routing.set("tts_enabled", enabled)
        self.routing.set("tts_voice", voice)
        self.routing.set("tts_backend", backend)
        if self._tts and voice:
            self._tts.set_voice(voice)
        await self.push("voice_config_ok",
                        enabled=enabled,
                        voice=voice,
                        backend=backend,
                        tts_available=TTS_AVAILABLE,
                        voices=VOICES)

    async def handle_get_windows(self) -> None:
        """List all open windows and push to UI."""
        if self._hands_executor is None:
            await self.push("windows_list", windows=[])
            return
        windows = self._hands_executor.list_windows()
        await self.push("windows_list", windows=windows)


# ─────────────────────────────────────────────────────────────────────────────
# Active sessions registry
# ─────────────────────────────────────────────────────────────────────────────

_sessions: dict[str, AvaSession] = {}


# ─────────────────────────────────────────────────────────────────────────────
# WebSocket endpoint
# ─────────────────────────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    session_id = str(uuid.uuid4())
    use_mock   = os.environ.get("AVA_MOCK_LLM") == "1"
    session    = AvaSession(session_id=session_id, ws=ws, use_mock=use_mock)
    _sessions[session_id] = session

    # Greet
    key_count = len(session.llm.keys) if hasattr(session.llm, "keys") else 0
    await session.push("connected",
                       session_id=session_id,
                       llm_mode="mock" if isinstance(session.llm, MockLLMClient) else "gemini",
                       tts_available=TTS_AVAILABLE,
                       tts_voices=VOICES,
                       key_count=key_count)

    try:
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await session.push("error", message="Invalid JSON")
                continue

            action = msg.get("action", "")

            if action == "chat":
                await session.handle_chat(msg.get("text", ""))

            elif action == "research":
                await session.handle_research(msg.get("query", ""))

            elif action == "publish_event":
                await session.handle_publish_event(
                    source=msg.get("source", "system"),
                    priority=int(msg.get("priority", 2)),
                    payload=msg.get("payload", {}),
                )

            elif action == "get_memories":
                await session.handle_get_memories(
                    query=msg.get("query", ""),
                    top_k=msg.get("top_k", 10),
                )

            elif action == "get_tasks":
                await session.handle_get_tasks()

            elif action == "get_events":
                await session.handle_get_events()

            elif action == "get_state":
                await session.handle_get_state()

            elif action == "clear_history":
                await session.handle_clear_history()

            elif action == "add_key":
                await session.handle_add_key(msg.get("key", ""))

            elif action == "pin_memory":
                await session.handle_pin_memory(msg.get("record_id", ""))

            elif action == "delete_memory":
                await session.handle_delete_memory(msg.get("record_id", ""))

            elif action == "ttl_review":
                await session.handle_ttl_review()

            elif action == "memory_action":
                await session.handle_memory_action(
                    action      = msg.get("memory_action", ""),
                    record_id   = msg.get("record_id", ""),
                    new_content = msg.get("new_content", ""),
                )

            elif action == "get_conversations":
                await session.handle_get_conversations(limit=msg.get("limit", 50))

            elif action == "export_memories":
                await session.handle_export_memories()

            elif action == "export_conversations":
                await session.handle_export_conversations()

            elif action == "conversation_end":
                await session.handle_conversation_end(
                    session_id=msg.get("session_id", ""),
                    title=msg.get("title", ""),
                    summary=msg.get("summary", ""),
                )

            elif action == "voice_config":
                await session.handle_voice_config(
                    enabled = bool(msg.get("enabled", False)),
                    voice   = msg.get("voice", DEFAULT_VOICE),
                    backend = msg.get("backend", "browser"),
                )

            elif action == "vision_toggle":
                await session.handle_vision_toggle(
                    enabled  = bool(msg.get("enabled", False)),
                    context  = str(msg.get("context", "")),
                    interval = float(msg.get("interval", 5.0)),
                )

            elif action == "hands_command":
                await session.handle_hands_command(
                    text      = str(msg.get("text", "")),
                    confirmed = bool(msg.get("confirmed", False)),
                )

            elif action == "get_windows":
                await session.handle_get_windows()

            else:
                await session.push("error", message=f"Unknown action: {action!r}")

    except WebSocketDisconnect:
        pass
    finally:
        session.teardown()
        _sessions.pop(session_id, None)


# ─────────────────────────────────────────────────────────────────────────────
# HTTP — serve the single-page UI
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if not os.path.exists(index_path):
        return HTMLResponse("<h1>index.html not found in src/ui/static/</h1>", status_code=404)
    with open(index_path, encoding="utf-8") as f:
        return HTMLResponse(f.read())


@app.get("/health")
async def health():
    return {"status": "ok", "sessions": len(_sessions)}
