"""
src/vision/watcher.py — Background screen watcher for Ava.

Periodically captures the screen, sends frames to VisionAnalyzer, and
publishes EventSource.VISION events when something noteworthy is detected.

The watcher is driven by RoutingMemory so the user can control what Ava
watches for at runtime without restarting anything:

    # Tell Ava to watch for game events
    routing_memory.set("vision_enabled",   True)
    routing_memory.set("watch_context",    "watching for boss spawns and important alerts")
    routing_memory.set("vision_interval",  5)   # seconds between frames

    # Tell Ava to stop watching
    routing_memory.set("vision_enabled", False)

Routing Memory keys used
------------------------
    vision_enabled   : bool  — master on/off (default False)
    watch_context    : str   — what to watch for (default "general monitoring")
    vision_interval  : float — seconds between captures (default 5.0)
    vision_monitor   : int   — monitor index to capture (default 1)

Design notes
------------
- One daemon thread per VisionWatcher instance.
- The thread checks vision_enabled at the top of every loop — pauses cheaply
  while disabled (sleeps, no captures, no LLM calls).
- Duplicate suppression: the same event_type is not re-published within
  `dedup_window` seconds (default 10s) to avoid flooding EventBus.
- The watcher is fire-and-forget — failures are logged and skipped, never fatal.

Usage
-----
    from src.vision.capture  import ScreenCapture
    from src.vision.analyzer import VisionAnalyzer
    from src.vision.watcher  import VisionWatcher

    watcher = VisionWatcher(
        capture        = ScreenCapture(scale=0.5),   # half-res for speed
        analyzer       = VisionAnalyzer(llm),
        event_bus      = bus,
        routing_memory = routing,
    )
    watcher.start()   # returns immediately

    # ... later ...
    watcher.stop()
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from typing import Any, Optional

from src.core.interfaces import IEventBus, IRoutingMemory
from src.core.types import Event, EventPriority, EventSource
from src.vision.analyzer import VisionAnalyzer, ScreenObservation
from src.vision.capture  import ScreenCapture


# ---------------------------------------------------------------------------
# Routing Memory key constants
# ---------------------------------------------------------------------------

_KEY_ENABLED  = "vision_enabled"
_KEY_CONTEXT  = "watch_context"
_KEY_INTERVAL = "vision_interval"
_KEY_MONITOR  = "vision_monitor"

_DEFAULT_CONTEXT  = "general screen monitoring"
_DEFAULT_INTERVAL = 5.0    # seconds
_DEFAULT_MONITOR  = 1      # primary
_DEDUP_WINDOW     = 10.0   # seconds — suppress repeated same event_type


# ---------------------------------------------------------------------------
# VisionWatcher
# ---------------------------------------------------------------------------

class VisionWatcher:
    """
    Background thread that captures the screen and publishes VISION events.

    Parameters
    ----------
    capture        : ScreenCapture instance.
    analyzer       : VisionAnalyzer instance.
    event_bus      : EventBus to publish VISION events to.
    routing_memory : RoutingMemory to read watch config from.
    dedup_window   : Seconds before the same event_type can fire again.
    """

    def __init__(
        self,
        capture:        ScreenCapture,
        analyzer:       VisionAnalyzer,
        event_bus:      IEventBus,
        routing_memory: IRoutingMemory,
        dedup_window:   float = _DEDUP_WINDOW,
    ) -> None:
        self._capture  = capture
        self._analyzer = analyzer
        self._bus      = event_bus
        self._routing  = routing_memory
        self._dedup    = dedup_window

        self._thread:   Optional[threading.Thread] = None
        self._stop_evt: threading.Event            = threading.Event()

        # event_type → last publish datetime (for deduplication)
        self._last_seen: dict[str, datetime] = {}

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start the background watcher thread."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(
            target=self._loop,
            daemon=True,
            name="vision-watcher",
        )
        self._thread.start()
        print("[VisionWatcher] Started.")

    def stop(self) -> None:
        """Signal the background thread to stop and wait for it to exit."""
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=15)
        print("[VisionWatcher] Stopped.")

    @property
    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    # ------------------------------------------------------------------
    # Background loop
    # ------------------------------------------------------------------

    def _loop(self) -> None:
        print("[VisionWatcher] Loop running.")
        while not self._stop_evt.is_set():
            enabled  = bool(self._routing.get(_KEY_ENABLED, False))
            interval = float(self._routing.get(_KEY_INTERVAL, _DEFAULT_INTERVAL))

            if not enabled:
                # Disabled — sleep cheaply and check again
                self._stop_evt.wait(timeout=max(interval, 1.0))
                continue

            context = str(self._routing.get(_KEY_CONTEXT, _DEFAULT_CONTEXT))
            monitor = int(self._routing.get(_KEY_MONITOR, _DEFAULT_MONITOR))

            self._tick(context=context, monitor=monitor)

            # Respect the configured interval, but wake early on stop()
            self._stop_evt.wait(timeout=interval)

        print("[VisionWatcher] Loop exited.")

    def _tick(self, context: str, monitor: int) -> None:
        """One capture-analyze-publish cycle."""
        # ── Capture ──────────────────────────────────────────────────
        png = self._capture.grab(monitor=monitor)
        if png is None:
            return  # capture failed — skip frame

        # ── Analyze ──────────────────────────────────────────────────
        obs = self._analyzer.analyze(image_bytes=png, watch_context=context)
        if not obs.noteworthy:
            return

        # ── Deduplication ─────────────────────────────────────────────
        if self._is_duplicate(obs.event_type):
            return

        # ── Publish ───────────────────────────────────────────────────
        self._publish(obs)

    def _is_duplicate(self, event_type: str) -> bool:
        """True if this event_type was published within the dedup window."""
        last = self._last_seen.get(event_type)
        if last is None:
            return False
        age = (datetime.utcnow() - last).total_seconds()
        return age < self._dedup

    def _publish(self, obs: ScreenObservation) -> None:
        """Publish a VISION event to the EventBus."""
        priority_int = self._analyzer.priority_int(obs)
        try:
            priority = EventPriority(priority_int)
        except ValueError:
            priority = EventPriority.P3

        event = Event(
            source=EventSource.VISION,
            priority=priority,
            payload=obs.to_event_payload(),
        )
        event_id = self._bus.publish(event)
        self._last_seen[obs.event_type] = datetime.utcnow()

        print(
            f"[VisionWatcher] Published {obs.priority} vision event: "
            f"{obs.event_type!r} — {obs.description[:80]}"
        )
