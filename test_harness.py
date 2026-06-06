"""
Ava — Text Test Harness

The first working loop. No voice, no UI. Just the architecture running.

    You type  →  Event created  →  Router decides  →  LLM responds

Router actions you'll see:
    [answer_now]           Simple question, answered immediately.
    [wait_for_result]      Quick lookup, waited silently then answered.
    [acknowledge_and_work] Long task — acknowledged, ResearchAgent spawned in background.
    [clarify]              Input too vague, Ava asks a question.
    [queue]                System event arrived while user was busy.
    [discard]              P4 noise, dropped.

Background task results surface as:
    [task_result → answer_now]   Research finished while you were idle.
    [task_result → queued]       Research finished while you were typing — will
                                 surface on your next idle turn.

Run (live Gemini API):
    python test_harness.py

Run (no API — canned responses, for infrastructure testing):
    python test_harness.py --mock
"""

import sys
import os
import threading

# Make sure src/ is importable from the project root
sys.path.insert(0, os.path.dirname(__file__))

from src.voice.prompts import SYSTEM, ACK_SYSTEM, CLARIFY_SYSTEM  # Phase speech
from src.core.event_bus      import EventBus
from src.core.state_store    import StateStore
from src.core.task_registry  import TaskRegistry
from src.core.routing_memory import RoutingMemory
from src.core.types          import (
    AssistantState, Event, EventPriority, EventSource,
    ExpectedDuration, RouterAction, RouterInput, UserState,
)
from src.attention.router    import IntentRouter
from src.brain.agent         import ResearchAgent

# ---------------------------------------------------------------------------
# Ava's system prompts
# ---------------------------------------------------------------------------

# SYSTEM prompt imported from src.voice.prompts

# ACK_SYSTEM imported from src.voice.prompts

# CLARIFY_SYSTEM imported from src.voice.prompts


# ---------------------------------------------------------------------------
# LLM selection
# ---------------------------------------------------------------------------

def _build_llm(mock: bool):
    if mock:
        from src.core.mock_llm import MockLLMClient
        return MockLLMClient()
    from src.core.llm import GeminiClient
    return GeminiClient()


# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------

def main() -> None:
    mock_mode = "--mock" in sys.argv

    print("\n" + "=" * 50)
    print("  AVA — Text Test Harness")
    if mock_mode:
        print("  MODE: Mock LLM (no API calls)")
    print("=" * 50)

    # Boot the system
    bus     = EventBus()
    state   = StateStore()
    tasks   = TaskRegistry()
    memory  = RoutingMemory()
    router  = IntentRouter(state, tasks, memory)
    llm     = _build_llm(mock_mode)

    # Set initial state
    state.set("user_state",      UserState.SILENT.value)
    state.set("assistant_state", AssistantState.WAITING.value)

    conversation_history: list[dict] = []

    # ------------------------------------------------------------------
    # Background task result queue
    # Thread-safe. ResearchAgent threads enqueue here; main loop drains.
    # ------------------------------------------------------------------
    _pending_results: list[Event] = []
    _results_lock = threading.Lock()

    def _on_task_result(event: Event) -> None:
        """
        Subscriber callback — runs in the ResearchAgent daemon thread.
        Hand the event off to the main thread via the lock-protected list.
        """
        bus.mark_consumed(event.id)
        with _results_lock:
            _pending_results.append(event)

    bus.subscribe(EventSource.TASK_RESULT, _on_task_result)

    def _drain_results() -> None:
        """
        Called in the main REPL loop after each turn.
        Routes each pending TASK_RESULT and surfaces or re-queues it.
        """
        with _results_lock:
            results = _pending_results.copy()
            _pending_results.clear()

        still_pending: list[Event] = []

        for evt in results:
            result_input = RouterInput(
                source=EventSource.TASK_RESULT,
                priority=evt.priority,
                expected_duration=ExpectedDuration.INSTANT,
                user_state=UserState(state.get("user_state", UserState.SILENT.value)),
                assistant_state=AssistantState(
                    state.get("assistant_state", AssistantState.WAITING.value)
                ),
                active_task_count=len(tasks.get_active()),
                awaiting_clarification=memory.get("awaiting_clarification", False),
                event_id=evt.id,
            )
            result_action = router.route(result_input)

            if result_action == RouterAction.ANSWER_NOW:
                payload = evt.payload
                print(f"\n  [task_result → answer_now]")
                if "error" in payload:
                    print(f"Ava: That research hit a problem — {payload['error']}")
                else:
                    print(
                        f"Ava: Research done for '{payload['task_name']}':\n"
                        f"     {payload['result']}"
                    )
                bus.archive(evt.id)
                print()
            else:
                # QUEUE — user was busy; try again next drain
                still_pending.append(evt)

        if still_pending:
            with _results_lock:
                _pending_results.extend(still_pending)

    # ------------------------------------------------------------------
    # REPL
    # ------------------------------------------------------------------
    print("\nType a message. Ctrl+C or 'quit' to exit.\n")

    while True:
        # Drain any completed background tasks before prompting
        _drain_results()

        try:
            raw = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n\nAva: See you.")
            break

        if not raw or raw.lower() in ("quit", "exit"):
            print("Ava: See you.")
            break

        # ----------------------------------------------------------------
        # 1. Update state — user is now typing
        # ----------------------------------------------------------------
        state.set("user_state", UserState.SPEAKING.value)

        # ----------------------------------------------------------------
        # 2. Classify duration and build RouterInput
        # ----------------------------------------------------------------
        duration = IntentRouter.classify_duration(raw)

        router_input = RouterInput(
            source=EventSource.USER_TEXT,
            priority=EventPriority.P1,
            expected_duration=duration,
            user_state=UserState.SPEAKING,
            assistant_state=AssistantState(
                state.get("assistant_state", AssistantState.WAITING.value)
            ),
            active_task_count=len(tasks.get_active()),
            awaiting_clarification=memory.get("awaiting_clarification", False),
        )

        # ----------------------------------------------------------------
        # 3. Route
        # ----------------------------------------------------------------
        state.set("user_state", UserState.SILENT.value)
        action = router.route(router_input)
        print(f"  [{action.value}]", end="  ", flush=True)

        # ----------------------------------------------------------------
        # 4. Create and publish event
        # ----------------------------------------------------------------
        event = Event(
            source=EventSource.USER_TEXT,
            priority=EventPriority.P1,
            payload={"text": raw},
        )
        bus.publish(event)
        bus.mark_consumed(event.id)

        # ----------------------------------------------------------------
        # 5. Handle action
        # ----------------------------------------------------------------

        if action == RouterAction.ANSWER_NOW:
            state.set("assistant_state", AssistantState.SPEAKING.value)
            reply, conversation_history = llm.chat(raw, conversation_history, system=SYSTEM)
            print(f"\nAva: {reply.strip()}")
            state.set("assistant_state", AssistantState.WAITING.value)
            bus.archive(event.id)

        elif action == RouterAction.WAIT_FOR_RESULT:
            state.set("assistant_state", AssistantState.SPEAKING.value)
            reply, conversation_history = llm.chat(raw, conversation_history, system=SYSTEM)
            print(f"\nAva: {reply.strip()}")
            state.set("assistant_state", AssistantState.WAITING.value)
            bus.archive(event.id)

        elif action == RouterAction.ACKNOWLEDGE_AND_WORK:
            # 5a. Acknowledge first (fast, synchronous)
            ack = llm.generate(f'The user said: "{raw}"', system=ACK_SYSTEM)
            print(f"\nAva: {ack.strip()}")

            # 5b. Spin up ResearchAgent in background
            #     Agent registers itself in TaskRegistry immediately (RUNNING),
            #     then does the LLM call in a daemon thread.
            agent = ResearchAgent(
                task_name=raw[:60],
                query=raw,
                task_registry=tasks,
                event_bus=bus,
                llm=llm,
            )
            agent.start()
            print(f"  [task {agent.task.task_id[:8]} running in background — result will surface when ready]")

            bus.archive(event.id)

        elif action == RouterAction.CLARIFY:
            memory.set("awaiting_clarification", True)
            state.set("assistant_state", AssistantState.CLARIFYING.value)
            question = llm.generate(f'The user said: "{raw}"', system=CLARIFY_SYSTEM)
            print(f"\nAva: {question.strip()}")
            state.set("assistant_state", AssistantState.WAITING.value)
            bus.archive(event.id)

        elif action == RouterAction.QUEUE:
            print("\n  (queued — would surface when user is idle)")
            bus.archive(event.id)

        elif action == RouterAction.DISCARD:
            print("\n  (discarded — P4 noise)")
            bus.archive(event.id)

        elif action == RouterAction.INTERRUPT:
            state.set("assistant_state", AssistantState.SPEAKING.value)
            reply, conversation_history = llm.chat(raw, conversation_history, system=SYSTEM)
            print(f"\nAva: {reply.strip()}")
            state.set("assistant_state", AssistantState.WAITING.value)
            bus.archive(event.id)

        print()


if __name__ == "__main__":
    main()
