"""
src/vision/capture.py — Screen capture for Ava's vision layer.

Uses `mss` for fast cross-platform screen capture with zero OS dependencies.
Falls back gracefully if mss is not installed (returns None so the watcher
can skip the frame without crashing).

Usage
-----
    from src.vision.capture import ScreenCapture

    cap = ScreenCapture()
    png_bytes = cap.grab()          # full primary monitor → PNG bytes
    png_bytes = cap.grab(monitor=2) # secondary monitor
    png_bytes = cap.grab_region(    # arbitrary region
        left=0, top=0, width=800, height=600
    )

All methods return raw PNG bytes ready to send to Gemini Vision, or None on failure.
"""

from __future__ import annotations

import io
from typing import Optional

try:
    import mss
    import mss.tools
    _MSS_AVAILABLE = True
except ImportError:
    _MSS_AVAILABLE = False
    print("[ScreenCapture] WARNING: `mss` not installed — screen capture disabled.")
    print("  Install with: pip install mss")

try:
    from PIL import Image
    _PIL_AVAILABLE = True
except ImportError:
    _PIL_AVAILABLE = False
    print("[ScreenCapture] WARNING: `Pillow` not installed — capture will return raw BGRA.")
    print("  Install with: pip install Pillow")


class ScreenCapture:
    """
    Thin wrapper around mss for capturing screenshots.

    Thread safety: mss contexts are not thread-safe; each call creates its own
    context internally so instances can be shared across threads.
    """

    def __init__(self, scale: float = 1.0) -> None:
        """
        Parameters
        ----------
        scale : Resize factor applied before returning. 0.5 = half resolution.
                Reducing size speeds up Gemini Vision calls significantly.
                Default 1.0 (no resize).
        """
        self.scale = scale
        if not _MSS_AVAILABLE:
            raise RuntimeError(
                "mss is required for screen capture. "
                "Install with: pip install mss"
            )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def grab(self, monitor: int = 1) -> Optional[bytes]:
        """
        Capture a full monitor and return PNG bytes.

        Parameters
        ----------
        monitor : 1-indexed monitor number. 1 = primary. 0 = all monitors combined.
        """
        try:
            with mss.mss() as sct:
                mon = sct.monitors[monitor]
                sct_img = sct.grab(mon)
                return self._to_png(sct_img)
        except Exception as exc:
            print(f"[ScreenCapture] grab() failed: {exc}")
            return None

    def grab_region(
        self,
        left:   int,
        top:    int,
        width:  int,
        height: int,
    ) -> Optional[bytes]:
        """
        Capture a specific region of the screen and return PNG bytes.
        Coordinates are in screen pixels from top-left of the primary monitor.
        """
        try:
            region = {"left": left, "top": top, "width": width, "height": height}
            with mss.mss() as sct:
                sct_img = sct.grab(region)
                return self._to_png(sct_img)
        except Exception as exc:
            print(f"[ScreenCapture] grab_region() failed: {exc}")
            return None

    def monitor_count(self) -> int:
        """Return the number of monitors detected (excluding the combined monitor 0)."""
        try:
            with mss.mss() as sct:
                return len(sct.monitors) - 1   # index 0 is "all"
        except Exception:
            return 0

    def monitor_info(self) -> list[dict]:
        """Return list of monitor dicts: {id, width, height, left, top}."""
        try:
            with mss.mss() as sct:
                return [
                    {
                        "id":     i,
                        "width":  m["width"],
                        "height": m["height"],
                        "left":   m["left"],
                        "top":    m["top"],
                    }
                    for i, m in enumerate(sct.monitors)
                    if i > 0   # skip combined
                ]
        except Exception:
            return []

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _to_png(self, sct_img) -> bytes:
        """
        Convert an mss screenshot to PNG bytes.

        If Pillow is available: convert BGRA → RGB, optionally resize, then encode.
        If Pillow is not available: use mss's built-in PNG encoder (BGRA, no resize).
        """
        if _PIL_AVAILABLE:
            # mss returns BGRA — convert to RGB for Gemini
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
            if self.scale != 1.0:
                new_w = int(img.width  * self.scale)
                new_h = int(img.height * self.scale)
                img = img.resize((new_w, new_h), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True)
            return buf.getvalue()
        else:
            # Fallback: mss raw PNG (BGRA — Gemini handles it but colours may look odd)
            buf = io.BytesIO()
            mss.tools.to_png(sct_img.rgb, sct_img.size, output=buf)
            return buf.getvalue()
