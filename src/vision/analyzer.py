"""
src/vision/analyzer.py — Gemini Vision analysis for Ava.

Takes a screenshot (PNG bytes) and watch context, sends it to Gemini Vision,
and returns a structured ScreenObservation.

The LLM is asked to return JSON only (see VISION_ANALYSIS_SYSTEM prompt).
If the JSON is malformed or the model returns nothing noteworthy, a safe
default ScreenObservation(noteworthy=False) is returned.

Usage
-----
    from src.vision.analyzer import VisionAnalyzer, ScreenObservation
    from src.core.llm        import GeminiClient

    llm      = GeminiClient()
    analyzer = VisionAnalyzer(llm)

    obs = analyzer.analyze(
        image_bytes   = png_bytes,
        watch_context = "watching for boss spawns in a game",
    )

    if obs.noteworthy:
        print(obs.priority, obs.description)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from src.voice.prompts import VISION_ANALYSIS_SYSTEM, VISION_ANALYSIS_USER_TEMPLATE


# ---------------------------------------------------------------------------
# ScreenObservation — the structured result of one analysis pass
# ---------------------------------------------------------------------------

@dataclass
class ScreenObservation:
    """
    Structured result returned by VisionAnalyzer.analyze().

    Attributes
    ----------
    noteworthy  : Whether this frame requires Ava's attention.
    priority    : "P0"–"P3" string (only meaningful when noteworthy=True).
    event_type  : Short snake_case label, e.g. "boss_spawned", "meeting_alert".
    description : One spoken sentence describing what happened.
    details     : Free-form dict of extra data from the model (may be empty).
    raw         : The raw LLM response string (for debugging).
    captured_at : UTC timestamp when the observation was made.
    """
    noteworthy:   bool              = False
    priority:     str               = "P3"
    event_type:   str               = "screen_change"
    description:  str               = ""
    details:      dict[str, Any]    = field(default_factory=dict)
    raw:          str               = ""
    captured_at:  datetime          = field(default_factory=datetime.utcnow)

    def to_event_payload(self) -> dict:
        """Serialize to a dict suitable for an EventBus payload."""
        return {
            "noteworthy":   self.noteworthy,
            "priority":     self.priority,
            "event_type":   self.event_type,
            "description":  self.description,
            "details":      self.details,
            "captured_at":  self.captured_at.isoformat(),
        }


# ---------------------------------------------------------------------------
# Priority string → EventPriority int mapping
# ---------------------------------------------------------------------------

_PRIORITY_MAP: dict[str, int] = {
    "P0": 0,
    "P1": 1,
    "P2": 2,
    "P3": 3,
}


# ---------------------------------------------------------------------------
# VisionAnalyzer
# ---------------------------------------------------------------------------

class VisionAnalyzer:
    """
    Sends screenshots to Gemini Vision and parses structured observations.

    Thread safety: stateless after __init__. Safe to call from multiple threads
    (each call creates its own LLM request).
    """

    def __init__(self, llm: Any) -> None:
        """
        Parameters
        ----------
        llm : GeminiClient or MockLLMClient (must have generate_with_image()).
        """
        self._llm = llm

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def analyze(
        self,
        image_bytes:   bytes,
        watch_context: str = "general screen monitoring",
        mime_type:     str = "image/png",
    ) -> ScreenObservation:
        """
        Analyze a screenshot and return a ScreenObservation.

        Parameters
        ----------
        image_bytes   : PNG or JPEG screenshot bytes.
        watch_context : What Ava has been asked to watch for.
                        Included in the LLM prompt for targeted detection.
        mime_type     : "image/png" (default) or "image/jpeg".
        """
        prompt = VISION_ANALYSIS_USER_TEMPLATE.format(watch_context=watch_context)

        try:
            raw = self._llm.generate_with_image(
                prompt=prompt,
                image_bytes=image_bytes,
                mime_type=mime_type,
                system=VISION_ANALYSIS_SYSTEM,
            )
            return self._parse(raw)
        except Exception as exc:
            print(f"[VisionAnalyzer] LLM call failed: {exc}")
            return ScreenObservation(noteworthy=False, raw=str(exc))

    def priority_int(self, obs: ScreenObservation) -> int:
        """Convert obs.priority string ("P1") to the integer used by EventPriority."""
        return _PRIORITY_MAP.get(obs.priority, 3)

    # ------------------------------------------------------------------
    # JSON parsing helpers
    # ------------------------------------------------------------------

    def _parse(self, raw: str) -> ScreenObservation:
        """
        Parse the LLM response into a ScreenObservation.

        The model is instructed to return pure JSON, but may occasionally wrap
        it in markdown fences — strip those before parsing.
        """
        cleaned = self._strip_fences(raw.strip())
        if not cleaned:
            return ScreenObservation(noteworthy=False, raw=raw)

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            # Attempt to extract the first JSON object via regex
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group(0))
                except json.JSONDecodeError:
                    print(f"[VisionAnalyzer] Could not parse JSON: {cleaned[:200]}")
                    return ScreenObservation(noteworthy=False, raw=raw)
            else:
                return ScreenObservation(noteworthy=False, raw=raw)

        noteworthy = bool(data.get("noteworthy", False))
        if not noteworthy:
            return ScreenObservation(noteworthy=False, raw=raw)

        return ScreenObservation(
            noteworthy=True,
            priority=data.get("priority", "P3"),
            event_type=data.get("event_type", "screen_change"),
            description=data.get("description", "Something changed on screen."),
            details=data.get("details", {}),
            raw=raw,
        )

    @staticmethod
    def _strip_fences(text: str) -> str:
        """Remove markdown code fences if the model wraps JSON in them."""
        # ```json ... ``` or ``` ... ```
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
        text = re.sub(r"\s*```$", "", text, flags=re.MULTILINE)
        return text.strip()
