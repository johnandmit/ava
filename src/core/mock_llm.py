"""
MockLLMClient — Drop-in replacement for GeminiClient when API quota is exhausted.

Identical interface. Returns canned but coherent responses.
Used for:
    - Infrastructure smoke tests (does the loop wire up correctly?)
    - CI / automated tests (no API cost)
    - Development when quotas are exhausted

Usage:
    from src.core.mock_llm import MockLLMClient
    llm = MockLLMClient()

    # Same as GeminiClient:
    reply = llm.generate("some prompt")
    reply, history = llm.chat("hello", history, system="You are Ava.")
"""

from __future__ import annotations

import random

# Canned acknowledge phrases — used for ACKNOWLEDGE_AND_WORK
_ACKS = [
    "On it.",
    "Give me a moment.",
    "Working on that now.",
    "I'll take a look.",
    "Sure, gimme a sec.",
]

# Canned clarify phrases
_CLARIFIES = [
    "Could you be a bit more specific?",
    "What exactly do you need from that?",
    "Can you give me more context?",
]


class MockLLMClient:
    """
    Fake LLM for testing. No API calls. Predictable output.
    """

    def __init__(self) -> None:
        print("[MockLLM] Active — no API calls will be made.")

    # ------------------------------------------------------------------
    # Mirror GeminiClient's public interface exactly
    # ------------------------------------------------------------------

    def generate(self, prompt: str, system: str = "", max_retries: int = 7) -> str:
        """
        Returns a deterministic-ish canned response based on the system prompt
        so the harness can distinguish ACK vs CLARIFY responses.
        """
        if "clarif" in system.lower():
            return random.choice(_CLARIFIES)
        if "acknowledg" in system.lower():
            return random.choice(_ACKS)
        return f"[mock] Responding to: {prompt[:60]}"

    def chat(
        self,
        message: str,
        history: list[dict],
        system: str = "",
        max_retries: int = 7,
    ) -> tuple[str, list[dict]]:
        reply = f"[mock] {message[:80]}"
        updated_history = history + [
            {"role": "user",  "parts": [{"text": message}]},
            {"role": "model", "parts": [{"text": reply}]},
        ]
        return reply, updated_history
