"""
src/memory/writer.py — MemoryWriter

Subscribes to EventBus as a read-only consumer. Writes memories on:
- Explicit triggers ("remember that", "my name is", etc.)
- End-of-turn extraction (lightweight LLM call to extract facts)

Runs fire-and-forget in a background thread — never blocks conversation.
"""

import threading
import re
from typing import Any, Optional
from src.core.interfaces import IEventBus
from src.core.types import Event, EventSource
from src.memory.store import MemoryStore


class MemoryWriter:
    """Writes memories to MemoryStore in a background thread."""

    def __init__(
        self,
        event_bus: IEventBus,
        memory_store: MemoryStore,
        llm: Any,  # GeminiClient | MockLLMClient
    ) -> None:
        self._bus = event_bus

        self._store = memory_store
        self._llm = llm
        self._thread: Optional[threading.Thread] = None
        self._running = False

    def start(self) -> None:
        """Start the background thread and subscribe to EventBus."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name="memory-writer",
        )
        self._thread.start()
        # Subscribe to all events (read-only)
        self._bus.subscribe(self._handle_event, source=None)

    def stop(self) -> None:
        """Stop the background thread."""
        self._running = False
        if self._thread:
            self._thread.join()

    def _run(self) -> None:
        """Background thread loop."""
        while self._running:
            # No-op loop; actual work happens in _handle_event
            pass

    def _handle_event(self, event: Event) -> None:
        """Handle an event from EventBus."""
        if not self._running:
            return

        # Explicit trigger detection (e.g., "remember that X")
        if event.source == EventSource.USER_SPEECH:
            self._handle_explicit_trigger(event)

        # End-of-turn extraction (e.g., after assistant reply)
        if event.source == EventSource.ASSISTANT_REPLY:
            self._handle_end_of_turn(event)

    def _handle_explicit_trigger(self, event: Event) -> None:
        """Detect explicit memory triggers in user speech."""
        text = event.payload.get("text", "")
        triggers = [
            r"remember that (.+)",
            r"my name is (.+)",
            r"I prefer (.+)",
            r"I like (.+)",
            r"I don’t like (.+)",
        ]
        for pattern in triggers:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                fact = match.group(1).strip()
                self._store.write(
                    content=fact,
                    source="explicit",
                    session_id=event.session_id,
                    tags=["user_preference"],
                )
                print(f"[MemoryWriter] Explicit memory written: {fact}")

    def _handle_end_of_turn(self, event: Event) -> None:
        """Extract facts from the conversation turn."""
        # Use LLM to extract discrete facts
        prompt = (
            "Extract discrete facts from this conversation turn. "
            "Return a JSON array of strings, no longer than 1 sentence each. "
            "Only include facts that are relevant for future interactions. "
            "Ignore task instructions, conversation-only context, or transient details.\n\n"
            f"User: {event.payload.get('user_text', '')}\n"
            f"Assistant: {event.payload.get('text', '')}\n"
        )
        try:
            response = self._llm.generate(prompt, system="You are a memory extraction agent.")
            facts = self._parse_llm_response(response)
            for fact in facts:
                self._store.write(
                    content=fact,
                    source="conversation",
                    session_id=event.session_id,
                    tags=["conversation"],
                )
            print(f"[MemoryWriter] End-of-turn memories written: {len(facts)} facts")
        except Exception as e:
            print(f"[MemoryWriter] Extraction failed: {e}")

    def _parse_llm_response(self, response: str) -> List[str]:
        """Parse LLM response into a list of facts."""
        import json
        try:
            data = json.loads(response)
            if isinstance(data, list):
                return [fact.strip() for fact in data if fact.strip()]
        except json.JSONDecodeError:
            pass
        # Fallback: treat as plain text
        return [response.strip()] if response.strip() else []