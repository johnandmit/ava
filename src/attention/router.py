from __future__ import annotations

from src.core.interfaces import IIntentRouter, IRoutingMemory, IStateStore, ITaskRegistry
from src.core.types import (
    AssistantState,
    EventPriority,
    EventSource,
    ExpectedDuration,
    RouterAction,
    RouterInput,
    UserState,
)


class IntentRouter(IIntentRouter):
    """
    Deterministic intent router — v1.

    Covers ~80% of routing decisions with pure logic.
    No LLM involved. Fast, predictable, debuggable.

    Decision tree (evaluated top to bottom, first match wins):

    1. P0 event            → INTERRUPT (always, no exceptions)
    2. P4 event            → DISCARD   (always, no exceptions)
    3. Awaiting clarification + non-user event
                           → QUEUE     (hold until clarification resolved)
    4. User input (text / speech):
         a. Vague/empty    → CLARIFY
         b. INSTANT        → ANSWER_NOW
         c. QUICK          → WAIT_FOR_RESULT
         d. SHORT/MODERATE/LONG → ACKNOWLEDGE_AND_WORK
    5. TASK_RESULT event:
         User idle (SILENT / AFK)  → ANSWER_NOW  (surface result now)
         User speaking / focused   → QUEUE       (drain when they stop)
    6. System event — P1:
         User or assistant speaking → QUEUE
         Otherwise         → INTERRUPT
    7. System event — P2/P3:
         Always            → QUEUE     (drain when user is idle)
    """

    # Keywords that signal async/research work (MODERATE+ duration)
    _ASYNC_KEYWORDS = frozenset({
        "research", "analyse", "analyze", "investigate", "compile",
        "report", "summarise", "summarize", "find all", "gather",
        "monitor", "watch", "track",
    })

    # Keywords that signal a lookup (QUICK duration)
    _LOOKUP_KEYWORDS = frozenset({
        "search", "find", "look up", "lookup", "what is", "what's",
        "who is", "who's", "when did", "where is", "how many", "how much",
    })

    def __init__(
        self,
        state_store:    IStateStore,
        task_registry:  ITaskRegistry,
        routing_memory: IRoutingMemory,
    ) -> None:
        self._state   = state_store
        self._tasks   = task_registry
        self._memory  = routing_memory

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def route(self, router_input: RouterInput) -> RouterAction:
        p    = router_input.priority
        src  = router_input.source

        # Read live context from stores
        user_state      = UserState(self._state.get("user_state",      UserState.SILENT.value))
        assistant_state = AssistantState(self._state.get("assistant_state", AssistantState.WAITING.value))
        awaiting_clarification = self._memory.get("awaiting_clarification", False)

        # ----------------------------------------------------------------
        # 1. Emergency — always interrupt
        # ----------------------------------------------------------------
        if p == EventPriority.P0:
            return RouterAction.INTERRUPT

        # ----------------------------------------------------------------
        # 2. Noise — always discard
        # ----------------------------------------------------------------
        if p == EventPriority.P4:
            return RouterAction.DISCARD

        # ----------------------------------------------------------------
        # 3. Hold non-user events while waiting for clarification
        # ----------------------------------------------------------------
        is_user_event = src in (EventSource.USER_TEXT, EventSource.USER_SPEECH)
        if awaiting_clarification and not is_user_event:
            return RouterAction.QUEUE

        # ----------------------------------------------------------------
        # 4. User-driven input
        # ----------------------------------------------------------------
        if is_user_event:
            dur = router_input.expected_duration

            # If we were waiting for clarification, this resolves it
            if awaiting_clarification:
                self._memory.clear("awaiting_clarification")
                # Treat the clarification answer as an immediate response
                return RouterAction.ANSWER_NOW

            if dur == ExpectedDuration.INSTANT:
                return RouterAction.ANSWER_NOW

            if dur == ExpectedDuration.QUICK:
                return RouterAction.WAIT_FOR_RESULT

            if dur in (ExpectedDuration.SHORT, ExpectedDuration.MODERATE, ExpectedDuration.LONG):
                return RouterAction.ACKNOWLEDGE_AND_WORK

            # Unclassifiable input
            return RouterAction.CLARIFY

        # ----------------------------------------------------------------
        # 5. Task result — surface when user is idle, queue if busy
        # ----------------------------------------------------------------
        if src == EventSource.TASK_RESULT:
            if user_state in (UserState.SILENT, UserState.AFK):
                return RouterAction.ANSWER_NOW
            # User is SPEAKING or FOCUSED — hold until they're free
            return RouterAction.QUEUE

        # ----------------------------------------------------------------
        # 6. System event — P1 (important, time-sensitive)
        # ----------------------------------------------------------------
        if p == EventPriority.P1:
            if user_state == UserState.SPEAKING or assistant_state == AssistantState.SPEAKING:
                return RouterAction.QUEUE
            return RouterAction.INTERRUPT

        # ----------------------------------------------------------------
        # 7. System event — P2 / P3 (queue and drain when idle)
        # ----------------------------------------------------------------
        return RouterAction.QUEUE

    # ------------------------------------------------------------------
    # Duration classifier (called by the harness before building RouterInput)
    # ------------------------------------------------------------------

    @classmethod
    def classify_duration(cls, text: str) -> ExpectedDuration:
        """
        Heuristic duration estimate from raw user text.

        Called before the router so the right ExpectedDuration can be
        passed in RouterInput. This is intentionally simple — it covers
        the common cases. Edge cases that fall through get INSTANT, which
        means Gemini answers immediately (worst case: slightly over-eager).
        """
        lower = text.lower()

        if any(kw in lower for kw in cls._ASYNC_KEYWORDS):
            return ExpectedDuration.MODERATE

        if any(kw in lower for kw in cls._LOOKUP_KEYWORDS):
            return ExpectedDuration.QUICK

        return ExpectedDuration.INSTANT
