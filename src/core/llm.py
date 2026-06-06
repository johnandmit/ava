"""
src/core/llm.py — Gemini LLM client with key rotation and Live-API fallback

Primary model  : gemini-3.1-flash-lite        (text-out, RPD-limited)
Fallback model : gemini-3.1-flash-live-preview (Live API, unlimited RPM)

Key-rotation logic
------------------
1. generate() / chat() tries every API key in order on 429 / quota errors.
2. If the primary model is shut-down / 404, fall through to the Live API
   immediately (rotating keys won't fix a dead model).
3. If all keys are exhausted on the primary model, fall through to the
   Live API fallback using the same key pool.
4. If the Live API is also exhausted, raise QuotaExhaustedError.

Live-API fallback runs in a dedicated daemon thread with its own event loop
so it never conflicts with FastAPI's running loop.
"""

from __future__ import annotations

import asyncio
import os
import threading
from typing import Optional

from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Model strings
# ---------------------------------------------------------------------------
_PRIMARY_MODEL = "gemini-3.1-flash-lite"           # text-out
_LIVE_MODEL    = "gemini-3.1-flash-live-preview"    # Live API / text mode

_LIVE_TIMEOUT  = 60   # seconds before a Live-API call is considered hung


# ---------------------------------------------------------------------------
# Custom exception
# ---------------------------------------------------------------------------

class QuotaExhaustedError(RuntimeError):
    """Raised when ALL configured API keys have hit their quota on BOTH
    the primary model and the Live API fallback."""
    pass


# ---------------------------------------------------------------------------
# GeminiClient
# ---------------------------------------------------------------------------

class GeminiClient:
    """
    Gemini client using the google-genai SDK (v1.x).

    Automatically rotates keys on 429 / quota errors.
    Falls back to the Live API when the primary model's keys are all spent.
    Raises QuotaExhaustedError only when every layer is exhausted.

    One-shot:
        reply = llm.generate("What time is it?", system="You are Ava.")

    Multi-turn chat (pass history each call, get updated history back):
        history = []
        reply, history = llm.chat("Hello", history, system="You are Ava.")
        reply, history = llm.chat("Tell me more", history, system="You are Ava.")
    """

    def __init__(self) -> None:
        raw = os.getenv("GEMINI_KEYS", "")
        self.keys = [k.strip() for k in raw.split(",") if k.strip()]
        if not self.keys:
            raise RuntimeError("No GEMINI_KEYS found in .env")
        self._index  = 0
        self._client = self._make_client()
        print(f"[Gemini] {len(self.keys)} key(s) loaded. Using key 1.")
        print(f"[Gemini] Primary model  : {_PRIMARY_MODEL}")
        print(f"[Gemini] Fallback model : {_LIVE_MODEL} (Live API)")

    # ------------------------------------------------------------------
    # Key-management helpers
    # ------------------------------------------------------------------

    def _make_client(self) -> genai.Client:
        return genai.Client(api_key=self.keys[self._index])

    def _rotate(self) -> None:
        self._index = (self._index + 1) % len(self.keys)
        self._client = self._make_client()
        print(f"[Gemini] Rotated → key {self._index + 1}/{len(self.keys)}")

    def _reset_to_first(self) -> None:
        """Return to key 1 after a successful live-fallback call."""
        if self._index != 0:
            self._index  = 0
            self._client = self._make_client()

    # ------------------------------------------------------------------
    # Error-classification helpers
    # ------------------------------------------------------------------

    def _is_quota_error(self, exc: Exception) -> bool:
        """True for 429 / rate-limit / quota-exhausted errors."""
        msg = str(exc).lower()
        return (
            "429"                in msg or
            "quota"              in msg or
            "resource_exhausted" in msg
        )
        # NOTE: 'rate' intentionally omitted — too broad, false-positives.
        # NOTE: 404 / not_found means model removed; key rotation won't help.

    def _is_model_gone(self, exc: Exception) -> bool:
        """True when the model no longer exists (deprecated/shut-down/404)."""
        msg = str(exc).lower()
        return "404" in msg or "not_found" in msg or "not found" in msg

    # ------------------------------------------------------------------
    # Live-API fallback — async core
    # ------------------------------------------------------------------

    async def _live_generate_async(self, prompt: str, system: str) -> str:
        """
        Open a Live-API session, send a text prompt via send_client_content,
        and collect the TEXT response.
        Uses the current key (_index) at call time.
        """
        cfg: dict = {"response_modalities": ["TEXT"]}
        if system:
            cfg["system_instruction"] = system

        client = self._make_client()  # snapshot current key

        async with client.aio.live.connect(model=_LIVE_MODEL, config=cfg) as session:
            # send_client_content is the correct path for text-in / text-out;
            # turn_complete=True (default) signals the model to reply immediately.
            await session.send_client_content(
                turns=types.Content(
                    role="user",
                    parts=[types.Part(text=prompt)],
                ),
                turn_complete=True,
            )

            parts: list[str] = []
            async for msg in session.receive():
                # SDK exposes msg.text as a convenience accessor
                if getattr(msg, "text", None):
                    parts.append(msg.text)
                # stop collecting once the server signals turn is complete
                sc = getattr(msg, "server_content", None)
                if sc and getattr(sc, "turn_complete", False):
                    break

        return "".join(parts)

    # ------------------------------------------------------------------
    # Live-API fallback — sync wrapper (thread-per-call)
    # ------------------------------------------------------------------

    def _live_generate(self, prompt: str, system: str = "") -> str:
        """
        Sync wrapper for the Live API.  Spawns a daemon thread with its own
        event loop on each attempt to avoid clashing with FastAPI's loop.
        Rotates keys on Live-API quota errors just like the primary path.
        """
        n = len(self.keys)

        for attempt in range(n):
            result_box: list = [None]
            error_box:  list = [None]

            def _run() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    result_box[0] = loop.run_until_complete(
                        self._live_generate_async(prompt, system)
                    )
                except Exception as exc:  # noqa: BLE001
                    error_box[0] = exc
                finally:
                    loop.close()

            t = threading.Thread(target=_run, daemon=True)
            t.start()
            t.join(timeout=_LIVE_TIMEOUT)

            if t.is_alive():
                raise RuntimeError(
                    f"Live API call timed out after {_LIVE_TIMEOUT}s."
                )

            if error_box[0] is not None:
                exc = error_box[0]
                if self._is_quota_error(exc) and attempt < n - 1:
                    self._rotate()
                    continue
                raise exc

            return result_box[0] or ""

        raise QuotaExhaustedError(
            f"All {n} key(s) exhausted on Live API fallback. "
            "Free-tier limits reset daily. Add more keys to .env."
        )

    # ------------------------------------------------------------------
    # Internal: primary → live fallback dispatcher
    # ------------------------------------------------------------------

    def _fallback_to_live(self, prompt: str, system: str) -> str:
        """Called when primary model is unavailable or all keys spent."""
        print(f"[Gemini] Switching to Live API fallback ({_LIVE_MODEL}).")
        try:
            result = self._live_generate(prompt, system)
            self._reset_to_first()
            return result
        except QuotaExhaustedError:
            raise
        except Exception as exc:
            if self._is_quota_error(exc):
                raise QuotaExhaustedError(
                    f"All {len(self.keys)} key(s) exhausted on both "
                    f"{_PRIMARY_MODEL} and {_LIVE_MODEL}."
                ) from exc
            raise

    # ------------------------------------------------------------------
    # Vision generation — image + text prompt  (public)
    # ------------------------------------------------------------------

    def generate_with_image(
        self,
        prompt:      str,
        image_bytes: bytes,
        mime_type:   str   = "image/png",
        system:      str   = "",
        max_retries: Optional[int] = None,
    ) -> str:
        """
        Generate a reply given an image + text prompt.
        Falls back to Live API (text-only) on quota exhaustion.

        Parameters
        ----------
        prompt      : Text prompt accompanying the image.
        image_bytes : Raw image bytes (PNG or JPEG).
        mime_type   : "image/png" or "image/jpeg".
        system      : System instruction string.
        max_retries : Key-rotation attempts (default: len(self.keys)).
        """
        n      = max_retries if max_retries is not None else len(self.keys)
        config = types.GenerateContentConfig(system_instruction=system) if system else None

        for attempt in range(n):
            try:
                contents = [
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    prompt,
                ]
                response = self._client.models.generate_content(
                    model=_PRIMARY_MODEL,
                    contents=contents,
                    config=config,
                )
                return response.text

            except Exception as exc:
                if self._is_model_gone(exc):
                    print(f"[Gemini] Primary model unavailable for vision: {exc}")
                    # Fall back to text-only Live API with image description stripped
                    return self._fallback_to_live(
                        f"[Image analysis requested but model unavailable] {prompt}", system
                    )

                if self._is_quota_error(exc):
                    if attempt < n - 1:
                        self._rotate()
                        continue
                    return self._fallback_to_live(
                        f"[Image analysis — describe what you see] {prompt}", system
                    )

                raise

        return self._fallback_to_live(prompt, system)

    # ------------------------------------------------------------------
    # One-shot generation  (public)
    # ------------------------------------------------------------------

    def generate(self, prompt: str, system: str = "",
                 max_retries: Optional[int] = None) -> str:
        """
        Generate a single reply.

        Tries the primary model across all keys; falls back to the Live API
        if every key is quota-exhausted or the model has been removed.
        """
        n      = max_retries if max_retries is not None else len(self.keys)
        config = types.GenerateContentConfig(system_instruction=system) if system else None

        for attempt in range(n):
            try:
                response = self._client.models.generate_content(
                    model=_PRIMARY_MODEL,
                    contents=prompt,
                    config=config,
                )
                return response.text

            except Exception as exc:
                if self._is_model_gone(exc):
                    # Model shut down — rotating keys won't help
                    print(f"[Gemini] Primary model unavailable: {exc}")
                    return self._fallback_to_live(prompt, system)

                if self._is_quota_error(exc):
                    if attempt < n - 1:
                        self._rotate()
                        continue
                    # All keys spent on primary
                    return self._fallback_to_live(prompt, system)

                raise   # unexpected error — surface immediately

        # Exhausted loop without a successful return
        return self._fallback_to_live(prompt, system)

    # ------------------------------------------------------------------
    # Multi-turn chat  (public)
    # ------------------------------------------------------------------

    def chat(
        self,
        message: str,
        history: list[dict],
        system: str = "",
        max_retries: Optional[int] = None,
    ) -> tuple[str, list[dict]]:
        """
        Multi-turn chat via the primary model, with Live-API fallback.

        history format:
            [
                {"role": "user",  "parts": [{"text": "Hello"}]},
                {"role": "model", "parts": [{"text": "Hi, I'm Ava."}]},
            ]
        Returns (reply_text, updated_history).
        """
        n      = max_retries if max_retries is not None else len(self.keys)
        config = types.GenerateContentConfig(system_instruction=system) if system else None

        for attempt in range(n):
            try:
                chat_session = self._client.chats.create(
                    model=_PRIMARY_MODEL,
                    history=history,
                    config=config,
                )
                response = chat_session.send_message(message)
                reply    = response.text
                updated  = history + [
                    {"role": "user",  "parts": [{"text": message}]},
                    {"role": "model", "parts": [{"text": reply}]},
                ]
                return reply, updated

            except Exception as exc:
                if self._is_model_gone(exc):
                    print(f"[Gemini] Primary model unavailable: {exc}")
                    break
                if self._is_quota_error(exc):
                    if attempt < n - 1:
                        self._rotate()
                        continue
                    break   # all keys spent — fall through to live
                raise

        # ── Live API fallback: flatten history into a single prompt ────
        combined = self._history_to_prompt(message, history, system)
        reply    = self._fallback_to_live(combined, system="")  # system baked in
        updated  = history + [
            {"role": "user",  "parts": [{"text": message}]},
            {"role": "model", "parts": [{"text": reply}]},
        ]
        return reply, updated

    # ------------------------------------------------------------------
    # Static helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _history_to_prompt(message: str, history: list[dict],
                           system: str) -> str:
        """
        Flatten multi-turn chat history into a single text prompt for the
        Live API (which has no native history concept for text).
        """
        lines: list[str] = []
        if system:
            lines.append(f"[SYSTEM]\n{system}\n")
        for turn in history:
            role = "User" if turn["role"] == "user" else "Ava"
            text = (turn.get("parts") or [{}])[0].get("text", "")
            lines.append(f"{role}: {text}")
        lines.append(f"User: {message}")
        lines.append("Ava:")
        return "\n".join(lines)
