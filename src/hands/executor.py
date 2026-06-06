"""
src/hands/executor.py — Keyboard, mouse, and OS action executor for Ava.

Provides a safe, audited interface for computer control. All actions are
logged before execution. Actions that modify system state require
`confirmed=True` to prevent accidental execution from a misclassified
LLM output.

Requires: pyautogui, pygetwindow (Windows), Pillow

Install:  pip install pyautogui pygetwindow Pillow

Action types (matching the Hands plan JSON from HANDS_PLAN_SYSTEM prompt)
--------------------------------------------------------------------------
    type_text    — Type a string via keyboard
    press_key    — Press a key or combo (e.g. "ctrl+c", "enter", "f5")
    click        — Mouse click at (x, y)
    scroll       — Scroll up or down at current cursor position
    focus_window — Bring a window to the foreground by title substring
    close_window — Close a window by title substring (posts WM_CLOSE)
    screenshot   — Capture the screen and return PNG bytes
    open_app     — Launch an application by name or full path

All public methods return an ActionResult.
"""

from __future__ import annotations

import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

try:
    import pyautogui
    pyautogui.FAILSAFE  = True    # move mouse to top-left to abort
    pyautogui.PAUSE     = 0.05   # small pause between actions (seconds)
    _PYAUTOGUI_AVAILABLE = True
except ImportError:
    _PYAUTOGUI_AVAILABLE = False
    print("[HandsExecutor] WARNING: `pyautogui` not installed — keyboard/mouse disabled.")
    print("  Install with: pip install pyautogui")

try:
    import pygetwindow as gw
    _GW_AVAILABLE = True
except ImportError:
    _GW_AVAILABLE = False
    print("[HandsExecutor] WARNING: `pygetwindow` not installed — window control disabled.")
    print("  Install with: pip install pygetwindow")


# ---------------------------------------------------------------------------
# ActionResult
# ---------------------------------------------------------------------------

@dataclass
class ActionResult:
    """
    Result of a single HandsExecutor action.

    Attributes
    ----------
    success     : True if the action completed without error.
    action_type : The action that was executed.
    message     : Human-readable success/failure description.
    data        : Optional extra data (e.g. screenshot bytes).
    executed_at : UTC timestamp.
    """
    success:     bool
    action_type: str
    message:     str
    data:        Optional[Any]  = None
    executed_at: datetime       = field(default_factory=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "success":     self.success,
            "action_type": self.action_type,
            "message":     self.message,
            "has_data":    self.data is not None,
            "executed_at": self.executed_at.isoformat(),
        }


# ---------------------------------------------------------------------------
# HandsExecutor
# ---------------------------------------------------------------------------

class HandsExecutor:
    """
    Safe computer control interface.

    All actions are logged. Destructive actions (close_window) check
    the `confirmed` flag so LLM planning mistakes don't silently cause damage.

    Thread safety: pyautogui is not thread-safe. Callers should ensure only
    one thread calls execute_action() at a time (the server serialises this
    via the WebSocket handler which is single-threaded per session).
    """

    def __init__(self) -> None:
        if not _PYAUTOGUI_AVAILABLE:
            print("[HandsExecutor] Initialised in degraded mode — no keyboard/mouse.")

    # ------------------------------------------------------------------
    # High-level dispatcher
    # ------------------------------------------------------------------

    def execute_action(self, action: dict, confirmed: bool = False) -> ActionResult:
        """
        Dispatch a single action dict (from the LLM plan) to the right handler.

        Parameters
        ----------
        action    : Dict with at least a "type" key.
        confirmed : If True, destructive actions (close_window) are allowed.

        Returns
        -------
        ActionResult with success/failure details.
        """
        action_type = action.get("type", "unknown")
        print(f"[HandsExecutor] Executing: {action_type} — {action}")

        handlers = {
            "type_text":    self._type_text,
            "press_key":    self._press_key,
            "click":        self._click,
            "scroll":       self._scroll,
            "focus_window": self._focus_window,
            "close_window": self._close_window,
            "screenshot":   self._screenshot,
            "open_app":     self._open_app,
        }

        handler = handlers.get(action_type)
        if handler is None:
            return ActionResult(
                success=False,
                action_type=action_type,
                message=f"Unknown action type: {action_type!r}",
            )

        # Gate destructive actions
        if action_type == "close_window" and not confirmed:
            return ActionResult(
                success=False,
                action_type=action_type,
                message="close_window requires confirmed=True to prevent accidental data loss.",
            )

        try:
            return handler(action)
        except Exception as exc:
            return ActionResult(
                success=False,
                action_type=action_type,
                message=f"Action failed: {exc}",
            )

    def execute_plan(
        self,
        actions:   list[dict],
        confirmed: bool = False,
        stop_on_failure: bool = True,
    ) -> list[ActionResult]:
        """
        Execute a list of actions from the LLM plan in order.

        Parameters
        ----------
        actions         : List of action dicts.
        confirmed       : Passed to execute_action for destructive actions.
        stop_on_failure : If True, stop executing after first failure.

        Returns
        -------
        List of ActionResult, one per action attempted.
        """
        results = []
        for action in actions:
            result = self.execute_action(action, confirmed=confirmed)
            results.append(result)
            if not result.success and stop_on_failure:
                print(f"[HandsExecutor] Plan aborted at: {action.get('type')} — {result.message}")
                break
        return results

    # ------------------------------------------------------------------
    # Action handlers
    # ------------------------------------------------------------------

    def _type_text(self, action: dict) -> ActionResult:
        """Type a string character by character."""
        if not _PYAUTOGUI_AVAILABLE:
            return ActionResult(False, "type_text", "pyautogui not installed")
        text = str(action.get("text", ""))
        if not text:
            return ActionResult(False, "type_text", "No text provided")
        pyautogui.write(text, interval=0.02)
        return ActionResult(True, "type_text", f"Typed {len(text)} characters")

    def _press_key(self, action: dict) -> ActionResult:
        """Press a key or key combo (e.g. 'ctrl+c', 'enter', 'f5')."""
        if not _PYAUTOGUI_AVAILABLE:
            return ActionResult(False, "press_key", "pyautogui not installed")
        key = str(action.get("key", ""))
        if not key:
            return ActionResult(False, "press_key", "No key provided")
        # Handle combos like "ctrl+c", "alt+tab"
        if "+" in key:
            parts = [p.strip() for p in key.split("+")]
            pyautogui.hotkey(*parts)
        else:
            pyautogui.press(key)
        return ActionResult(True, "press_key", f"Pressed {key!r}")

    def _click(self, action: dict) -> ActionResult:
        """Click the mouse at (x, y)."""
        if not _PYAUTOGUI_AVAILABLE:
            return ActionResult(False, "click", "pyautogui not installed")
        x = action.get("x")
        y = action.get("y")
        if x is None or y is None:
            return ActionResult(False, "click", "x and y required")
        button = action.get("button", "left")
        pyautogui.click(int(x), int(y), button=button)
        return ActionResult(True, "click", f"Clicked ({x}, {y}) with {button} button")

    def _scroll(self, action: dict) -> ActionResult:
        """Scroll the mouse wheel up or down."""
        if not _PYAUTOGUI_AVAILABLE:
            return ActionResult(False, "scroll", "pyautogui not installed")
        direction = action.get("direction", "down")
        amount    = int(action.get("amount", 3))
        clicks    = amount if direction == "up" else -amount
        pyautogui.scroll(clicks)
        return ActionResult(True, "scroll", f"Scrolled {direction} {amount} click(s)")

    def _focus_window(self, action: dict) -> ActionResult:
        """Bring a window to the foreground by title substring."""
        if not _GW_AVAILABLE:
            return ActionResult(False, "focus_window", "pygetwindow not installed")
        title = str(action.get("title", ""))
        if not title:
            return ActionResult(False, "focus_window", "No title provided")
        windows = gw.getWindowsWithTitle(title)
        if not windows:
            return ActionResult(False, "focus_window", f"No window found matching {title!r}")
        win = windows[0]
        try:
            win.activate()
            time.sleep(0.2)   # small pause for window manager
            return ActionResult(True, "focus_window", f"Focused window: {win.title!r}")
        except Exception as exc:
            # Some windows resist activate() on Windows — try minimize+restore
            try:
                win.minimize()
                time.sleep(0.1)
                win.restore()
                return ActionResult(True, "focus_window", f"Focused window (restore): {win.title!r}")
            except Exception:
                return ActionResult(False, "focus_window", f"Could not focus window: {exc}")

    def _close_window(self, action: dict) -> ActionResult:
        """Close a window by title substring (requires confirmed=True)."""
        if not _GW_AVAILABLE:
            return ActionResult(False, "close_window", "pygetwindow not installed")
        title = str(action.get("title", ""))
        if not title:
            return ActionResult(False, "close_window", "No title provided")
        windows = gw.getWindowsWithTitle(title)
        if not windows:
            return ActionResult(False, "close_window", f"No window found matching {title!r}")
        win = windows[0]
        win.close()
        return ActionResult(True, "close_window", f"Closed window: {win.title!r}")

    def _screenshot(self, action: dict) -> ActionResult:
        """Take a screenshot and return PNG bytes in result.data."""
        if not _PYAUTOGUI_AVAILABLE:
            return ActionResult(False, "screenshot", "pyautogui not installed")
        import io
        img = pyautogui.screenshot()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return ActionResult(
            True, "screenshot", "Screenshot captured", data=buf.getvalue()
        )

    def _open_app(self, action: dict) -> ActionResult:
        """Launch an application by name or full path."""
        app = str(action.get("app", ""))
        if not app:
            return ActionResult(False, "open_app", "No app name/path provided")

        try:
            if sys.platform == "win32":
                # On Windows: use 'start' for known app names, direct path otherwise
                if "\\" in app or "/" in app or app.endswith(".exe"):
                    subprocess.Popen(app, shell=False)
                else:
                    subprocess.Popen(f'start "" "{app}"', shell=True)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-a", app])
            else:
                # Linux
                subprocess.Popen([app])

            return ActionResult(True, "open_app", f"Launched: {app!r}")
        except FileNotFoundError:
            return ActionResult(False, "open_app", f"App not found: {app!r}")
        except Exception as exc:
            return ActionResult(False, "open_app", f"Failed to launch {app!r}: {exc}")

    # ------------------------------------------------------------------
    # Convenience: list open windows
    # ------------------------------------------------------------------

    def list_windows(self) -> list[dict]:
        """Return list of open windows: [{title, width, height, left, top}]."""
        if not _GW_AVAILABLE:
            return []
        try:
            return [
                {
                    "title":  w.title,
                    "width":  w.width,
                    "height": w.height,
                    "left":   w.left,
                    "top":    w.top,
                }
                for w in gw.getAllWindows()
                if w.title.strip()
            ]
        except Exception:
            return []
