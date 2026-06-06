"""
src/memory/writer.py — Memory Writer

Extracts and persists facts from conversation turns into the MemoryStore.

Two extraction paths
--------------------
1. Explicit trigger  — user says "remember that …" / "note that …" etc.
                       Writes immediately with source="explicit".
                       Detected during EventBus subscription callback.
                       No LLM call needed — the fact is in the trigger phrase itself.

2. End-of-turn extraction — after each full turn (user input + assistant reply).
                            Called via process_turn() by the orchestrator.
                            Runs Flash in a daemon thread (fire-and-forget).
                            Extracts 0-3 facts with source="conversation".

EventBus subscription
---------------------
MemoryWriter.start() subscribes to USER_TEXT and USER_SPEECH events.
On each event it runs _check_explicit_trigger() which handles path (1) above.
Path (2) is decoupled from the bus — the orchestrator calls process_turn()
once it has both halves of the turn.

Usage
-----
    from src.memory.store  import MemoryStore
    from src.memory.writer import MemoryWriter
    from src.core.llm      import GeminiClient
    from src.core.event_bus import EventBus

    store  = MemoryStore()
    llm    = GeminiClient()
    bus    = EventBus()

    writer = MemoryWriter(store=store, llm=llm, event_bus=bus)
    writer.start()                # begin listening to EventBus

    # Called by orchestrator after each complete turn:
    writer.process_turn(
        user_text       = "I really prefer Python over JavaScript.",
        assistant_reply = "Got it! Python it is.",
        session_id      = "sess_abc",
    )

    writer.stop()                 # unsubscribe (on shutdown)

Extraction system prompt
------------------------
Flash is asked to return zero or more lines of the form:
    FACT: <concise statement about the user>
Any other output is ignored. A maximum of 3 facts per turn is enforced.
"""

from __future__ import annotations

import re
import threading
import time
from typing import Any, Optional

from src.core.interfaces import IEventBus
from src.core.types import Event, EventSource
from src.memory.store import MemoryStore
from src.voice.prompts import MEMORY_EXTRACTION_SYSTEM as _EXTRACTION_SYSTEM

_EXTRACTION_USER_TEMPLATE = """\
Conversation turn:
USER: {user_text}
ASSISTANT: {assistant_reply}

Extract 0–3 long-term facts about the user. Output only FACT: lines, nothing else.
"""


# ---------------------------------------------------------------------------
# Explicit trigger keywords
# ---------------------------------------------------------------------------

_TRIGGER_PATTERNS = [
    re.compile(r"(?:please\s+)?remember\s+(?:that\s+)?(.+)", re.IGNORECASE),
    re.compile(r"(?:please\s+)?don'?t\s+forget\s+(?:that\s+)?(.+)", re.IGNORECASE),
    re.compile(r"note\s+(?:that\s+)?(.+)", re.IGNORECASE),
    re.compile(r"make\s+a\s+note\s+(?:that\s+)?(.+)", re.IGNORECASE),
    re.compile(r"keep\s+in\s+mind\s+(?:that\s+)?(.+)", re.IGNORECASE),
    re.compile(r"save\s+(?:the\s+fact\s+)?(?:that\s+)?(.+)", re.IGNORECASE),
    re.compile(r"i\s+want\s+you\s+to\s+remember\s+(?:that\s+)?(.+)", re.IGNORECASE),
    re.compile(r"always\s+remember\s+(?:that\s+)?(.+)", re.IGNORECASE),
]


def _extract_explicit_fact(text: str) -> Optional[str]:
    """
    If the text contains an explicit trigger phrase, return the fact fragment.
    Returns None if no trigger is detected.
    """
    for pattern in _TRIGGER_PATTERNS:
        m = pattern.search(text.strip())
        if m:
            fact = m.group(1).strip().rstrip(".")
            if fact:
                return fact
    return None


# ---------------------------------------------------------------------------
# MemoryWriter
# ---------------------------------------------------------------------------

class MemoryWriter:
    """
    Listens on the Event Bus for user turns and persists extracted facts
    to the MemoryStore. Fire-and-forget design — never blocks the main thread.
    """

    def __init__(
        self,
        store:     MemoryStore,
        llm:       Any,          # GeminiClient | MockLLMClient — .generate() interface
        event_bus: IEventBus,
        session_id: str = "default",
    ) -> None:
        self._store:      MemoryStore  = store
        self._llm:        Any          = llm
        self._bus:        IEventBus    = event_bus
        self._session_id: str          = session_id
        self._sub_ids:    list[str]    = []
        self._running:    bool         = False

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    def set_session(self, session_id: str) -> None:
        """Update the session_id (call at the start of each new conversation session)."""
        self._session_id = session_id

    # ------------------------------------------------------------------
    # Start / stop
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Subscribe to EventBus and begin watching for explicit triggers."""
        if self._running:
            return
        self._running = True

        for source in (EventSource.USER_TEXT, EventSource.USER_SPEECH):
            sub_id = self._bus.subscribe(source, self._on_user_event)
            self._sub_ids.append(sub_id)

        print(f"[MemoryWriter] Started. Session: {self._session_id}")

    def stop(self) -> None:
        """Unsubscribe from EventBus."""
        for sub_id in self._sub_ids:
            try:
                self._bus.unsubscribe(sub_id)
            except Exception:
                pass
        self._sub_ids.clear()
        self._running = False
        print("[MemoryWriter] Stopped.")

    # ------------------------------------------------------------------
    # EventBus callback — explicit triggers only
    # ------------------------------------------------------------------

    def _on_user_event(self, event: Event) -> None:
        """
        Called from the EventBus dispatch thread.
        Only handles explicit trigger phrases — fast path, no LLM call.
        """
        text = event.payload.get("text", "").strip()
        if not text:
            return

        fact = _extract_explicit_fact(text)
        if fact:
            # Write in a background thread so the callback returns instantly.
            t = threading.Thread(
                target=self._write_explicit_fact,
                args=(fact,),
                daemon=True,
                name="mem-explicit",
            )
            t.start()

    def _write_explicit_fact(self, fact: str) -> None:
        try:
            record_id = self._store.write(
                content=fact,
                source="explicit",
                session_id=self._session_id,
                tags=["explicit"],
            )
            print(f"[MemoryWriter] Explicit fact written: {fact[:60]!r}  id={record_id[:8]}")
        except Exception as exc:
            print(f"[MemoryWriter] Failed to write explicit fact: {exc}")

    # ------------------------------------------------------------------
    # End-of-turn extraction — called by orchestrator
    # ------------------------------------------------------------------

    def process_turn(
        self,
        user_text:       str,
        assistant_reply: str,
        session_id:      Optional[str] = None,
    ) -> None:
        """
        Fire-and-forget: spawn a daemon thread to extract facts from this turn.
        Returns immediately — never blocks the main thread.

        Parameters
        ----------
        user_text       : The user's message for this turn.
        assistant_reply : Ava's reply for this turn.
        session_id      : Override session_id for this turn (uses instance default if None).
        """
        sid = session_id or self._session_id
        t = threading.Thread(
            target=self._extract_and_write,
            args=(user_text, assistant_reply, sid),
            daemon=True,
            name=f"mem-extract-{int(time.time() * 1000) % 99999}",
        )
        t.start()

    def _extract_and_write(
        self,
        user_text:       str,
        assistant_reply: str,
        session_id:      str,
    ) -> None:
        """Runs in daemon thread. Calls LLM, parses FACT: lines, writes to store."""
        try:
            prompt = _EXTRACTION_USER_TEMPLATE.format(
                user_text=user_text,
                assistant_reply=assistant_reply,
            )
            raw = self._llm.generate(prompt, system=_EXTRACTION_SYSTEM)
            facts = self._parse_facts(raw)

            if not facts:
                return  # Nothing to remember — silent return

            for fact in facts[:3]:  # hard cap at 3
                self._store.write(
                    content=fact,
                    source="conversation",
                    session_id=session_id,
                    tags=["auto"],
                )
            print(f"[MemoryWriter] Extracted {len(facts)} fact(s) from turn.")

        except Exception as exc:
            print(f"[MemoryWriter] Extraction failed: {exc}")

    # ------------------------------------------------------------------
    # Parse LLM output
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_facts(raw: str) -> list[str]:
        """
        Extract FACT: lines from LLM output.
        Strips whitespace, skips blanks and non-FACT lines.
        """
        facts = []
        for line in raw.splitlines():
            line = line.strip()
            if line.upper().startswith("FACT:"):
                fact = line[5:].strip()
                if fact:
                    facts.append(fact)
        return facts
