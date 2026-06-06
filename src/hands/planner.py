"""
src/hands/planner.py — LLM-driven action planner for Ava's Hands layer.

Converts a plain-English user intent (e.g. "open Notepad and type hello world")
into a JSON action plan that HandsExecutor can execute.

The planner calls the LLM with HANDS_PLAN_SYSTEM, parses the returned JSON,
and returns a HandsPlan dataclass. Falls back to an empty plan on any error
so the caller can surface a friendly message rather than crashing.

Usage
-----
    from src.hands.planner  import HandsPlanner
    from src.hands.executor import HandsExecutor
    from src.core.llm       import GeminiClient

    llm      = GeminiClient()
    planner  = HandsPlanner(llm)
    executor = HandsExecutor()

    plan    = planner.plan("open Notepad and type 'hello world'")
    results = executor.execute_plan(plan.actions, confirmed=False)

    for r in results:
        print(r.success, r.message)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from src.voice.prompts import HANDS_PLAN_SYSTEM


# ---------------------------------------------------------------------------
# HandsPlan — result of a single planning call
# ---------------------------------------------------------------------------

@dataclass
class HandsPlan:
    """
    Structured result from HandsPlanner.plan().

    Attributes
    ----------
    actions : List of action dicts, each with a "type" key and type-specific args.
              Ready to be passed to HandsExecutor.execute_plan().
    summary : One spoken sentence describing the planned actions.
    raw     : Raw LLM response string (for debugging).
    """
    actions: list[dict] = field(default_factory=list)
    summary: str        = ""
    raw:     str        = ""

    def is_empty(self) -> bool:
        return len(self.actions) == 0


# ---------------------------------------------------------------------------
# HandsPlanner
# ---------------------------------------------------------------------------

class HandsPlanner:
    """
    Converts plain-English intent to an executable action plan via Gemini.

    Thread safety: stateless after __init__. One LLM call per plan() invocation.
    Safe to share across threads.
    """

    def __init__(self, llm: Any) -> None:
        """
        Parameters
        ----------
        llm : GeminiClient or MockLLMClient — must expose .generate().
        """
        self._llm = llm

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def plan(self, intent: str) -> HandsPlan:
        """
        Ask the LLM to produce an action plan for the given intent.

        Parameters
        ----------
        intent : Plain-English user intent, e.g. "open Chrome and go to google.com".

        Returns
        -------
        HandsPlan with actions and summary. Returns HandsPlan(actions=[]) on failure.
        """
        prompt = (
            f"The user wants Ava to do the following on their computer:\n\n"
            f'"{intent}"\n\n'
            f"Produce the JSON action plan."
        )

        try:
            raw = self._llm.generate(prompt, system=HANDS_PLAN_SYSTEM)
            return self._parse(raw)
        except Exception as exc:
            print(f"[HandsPlanner] LLM call failed: {exc}")
            return HandsPlan(raw=str(exc), summary=f"Planning failed: {exc}")

    # ------------------------------------------------------------------
    # JSON parsing
    # ------------------------------------------------------------------

    def _parse(self, raw: str) -> HandsPlan:
        """
        Parse the LLM response into a HandsPlan.
        The model is prompted to return pure JSON, but may wrap in fences.
        """
        cleaned = self._strip_fences(raw.strip())
        if not cleaned:
            return HandsPlan(raw=raw, summary="Empty response from planner.")

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            # Try extracting the first JSON object via regex
            match = re.search(r"\{.*\}", cleaned, re.DOTALL)
            if match:
                try:
                    data = json.loads(match.group(0))
                except json.JSONDecodeError:
                    print(f"[HandsPlanner] JSON parse failed: {cleaned[:200]}")
                    return HandsPlan(raw=raw, summary="Could not parse planner response.")
            else:
                return HandsPlan(raw=raw, summary="No JSON found in planner response.")

        actions = data.get("actions", [])
        summary = data.get("summary", "")

        # Validate actions are dicts with a "type" key
        valid = [a for a in actions if isinstance(a, dict) and "type" in a]
        if len(valid) != len(actions):
            dropped = len(actions) - len(valid)
            print(f"[HandsPlanner] Dropped {dropped} malformed action(s).")

        return HandsPlan(actions=valid, summary=summary, raw=raw)

    @staticmethod
    def _strip_fences(text: str) -> str:
        """Remove markdown code fences if the model wraps JSON in them."""
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
        text = re.sub(r"\s*```$",          "", text, flags=re.MULTILINE)
        return text.strip()

    # ------------------------------------------------------------------
    # Convenience: describe a plan for logging / UI
    # ------------------------------------------------------------------

    @staticmethod
    def describe(plan: HandsPlan) -> str:
        """Return a compact human-readable description of the plan for logging."""
        if not plan.actions:
            return "(no actions)"
        lines = [f"{i+1}. {a['type']}" for i, a in enumerate(plan.actions)]
        return f"{plan.summary}\n" + "\n".join(lines)
