"""
src/brain/agent.py — ResearchAgent

The first Brain-layer worker. Runs a research query in a background daemon
thread so the test harness (and later, the Voice layer) stays interactive.

Lifecycle
---------
1. __init__:  Registers itself in TaskRegistry immediately (status RUNNING).
              The caller has agent.task straight away — no race condition.

2. start():   Spawns a daemon thread and returns to the caller immediately.

3. _run():    Runs in the background thread.
              a. Calls llm.generate(query, system=RESEARCH_SYSTEM).
              b. On success:
                 - Publishes a TASK_RESULT event to EventBus.
                   payload = {"task_id": ..., "task_name": ..., "result": ...}
                 - Calls task_registry.complete(task_id, result_event_id=event_id)
                   to link the task → the result event.
              c. On failure:
                 - Calls task_registry.fail(task_id, error)
                 - Publishes a TASK_RESULT error event.
                   payload = {"task_id": ..., "task_name": ..., "error": ...}

Usage
-----
    from src.brain.agent import ResearchAgent

    agent = ResearchAgent(
        task_name  = "research competitors",
        query      = "Summarise the top 5 competitors to Ava in the AI assistant space",
        task_registry = tasks,
        event_bus     = bus,
        llm           = llm,   # GeminiClient or MockLLMClient — identical interface
    )
    agent.start()           # returns immediately; work runs in background
    print(agent.task.task_id)  # accessible right away

Event format published on completion
-------------------------------------
    Event(
        source   = EventSource.TASK_RESULT,
        priority = EventPriority.P1,         # surface when user is idle
        payload  = {
            "task_id":   "<uuid>",
            "task_name": "<name>",
            "result":    "<llm output>",
        },
    )

Event format published on failure
-----------------------------------
    Event(
        source   = EventSource.TASK_RESULT,
        priority = EventPriority.P2,         # less urgent — surface when idle
        payload  = {
            "task_id":   "<uuid>",
            "task_name": "<name>",
            "error":     "<error message>",
        },
    )
"""

from __future__ import annotations

import threading
from typing import Any

from src.core.interfaces import IEventBus, ITaskRegistry
from src.core.types import Event, EventPriority, EventSource, Task
from src.voice.prompts import RESEARCH_SYSTEM


# ---------------------------------------------------------------------------
# ResearchAgent
# ---------------------------------------------------------------------------

class ResearchAgent:
    """
    Runs a single research query in a background daemon thread.

    Thread safety notes:
    - task_registry and event_bus must be thread-safe (both are; EventBus
      uses SQLite which handles concurrent writes, TaskRegistry uses a lock
      implicitly via its in-memory dict + file write pattern).
    - self.task is set before start() — callers read it on the main thread
      with no race. The background thread only ever writes to the stores,
      never to self.task directly after __init__.
    """

    def __init__(
        self,
        task_name:     str,
        query:         str,
        task_registry: ITaskRegistry,
        event_bus:     IEventBus,
        llm:           Any,          # GeminiClient | MockLLMClient
        user_context:  str = "",     # Phase 8.5 — scoped memory summary for this task
    ) -> None:
        # Register first — caller gets task_id immediately, no async wait.
        self._task:         Task          = task_registry.register(task_name)
        self._query:        str           = query
        self._user_context: str           = user_context
        self._registry:     ITaskRegistry = task_registry
        self._bus:          IEventBus     = event_bus
        self._llm:          Any           = llm
        self._thread:       threading.Thread | None = None

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    @property
    def task(self) -> Task:
        """The registered Task — available immediately after __init__."""
        return self._task

    def start(self) -> None:
        """
        Spawn a daemon thread and return immediately.
        The caller is never blocked — research happens in background.
        """
        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name=f"research-{self._task.task_id[:8]}",
        )
        self._thread.start()
        print(
            f"[ResearchAgent] Thread started — "
            f"task_id={self._task.task_id[:8]}  name='{self._task.task_name}'"
        )

    def join(self, timeout: float | None = None) -> None:
        """Block until the background thread completes (for tests / shutdown)."""
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    # ------------------------------------------------------------------
    # Background thread
    # ------------------------------------------------------------------

    def _run(self) -> None:
        """Runs in the daemon thread. Calls LLM, publishes result, updates registry."""
        task_id   = self._task.task_id
        task_name = self._task.task_name

        try:
            print(f"[ResearchAgent] Working on '{task_name}' …")
            # Phase 8.5 — inject scoped memory context if provided
            prompt = self._query
            if self._user_context:
                prompt = (
                    f"[Relevant context about the user:\n{self._user_context}]\n\n"
                    f"{self._query}"
                )
            result: str = self._llm.generate(prompt, system=RESEARCH_SYSTEM)

            # Publish success event
            success_event = Event(
                source=EventSource.TASK_RESULT,
                priority=EventPriority.P1,
                payload={
                    "task_id":   task_id,
                    "task_name": task_name,
                    "result":    result,
                },
            )
            event_id = self._bus.publish(success_event)

            # Link task → result event
            self._registry.complete(task_id, result_event_id=event_id)
            print(f"[ResearchAgent] Done — event_id={event_id[:8]}")

        except Exception as exc:
            error_msg = str(exc)
            print(f"[ResearchAgent] Failed — {error_msg}")

            # Mark task as failed
            self._registry.fail(task_id, error_msg)

            # Publish error event so subscribers can still react
            error_event = Event(
                source=EventSource.TASK_RESULT,
                priority=EventPriority.P2,
                payload={
                    "task_id":   task_id,
                    "task_name": task_name,
                    "error":     error_msg,
                },
            )
            self._bus.publish(error_event)
