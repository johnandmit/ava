"""
src/voice/stt.py — Speech-to-Text Engine (Phase 4)

Primary STT: Browser Web Speech API (client-side, zero server dependencies).
  - The browser captures mic audio, transcribes locally, sends the final
    transcript to the server via WebSocket as {action:"chat", text:"...", source:"voice"}.
  - Works in Chrome/Edge. Firefox/Safari have limited support.

Optional STT: OpenAI Whisper (server-side, offline, private).
  - Install: pip install openai-whisper
  - Browser sends raw audio bytes via WebSocket;
    server transcribes and proceeds as normal.
  - Not yet wired into server.py (Phase 4 stretch goal).
"""
from __future__ import annotations

import os
import tempfile

try:
    import whisper as _whisper
    _WHISPER_AVAILABLE = True
except ImportError:
    _WHISPER_AVAILABLE = False

STT_AVAILABLE = _WHISPER_AVAILABLE

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large"]
DEFAULT_WHISPER_MODEL = "base"


class WhisperSTT:
    """
    Local offline STT using OpenAI Whisper.

    Install: pip install openai-whisper
    The 'base' model is a good tradeoff of speed and accuracy (~145 MB).
    """

    def __init__(self, model: str = DEFAULT_WHISPER_MODEL) -> None:
        if not _WHISPER_AVAILABLE:
            raise RuntimeError(
                "openai-whisper not installed. "
                "Run: pip install openai-whisper\n"
                "Browser Web Speech API is used instead — no install needed."
            )
        print(f"[WhisperSTT] Loading model '{model}'…")
        self._model = _whisper.load_model(model)
        print("[WhisperSTT] Ready.")

    def transcribe(self, audio_path: str) -> str:
        """Transcribe audio file (WAV / MP3 / FLAC / etc.) → text."""
        result = self._model.transcribe(audio_path)
        return (result.get("text") or "").strip()

    def transcribe_bytes(self, audio_bytes: bytes, suffix: str = ".wav") -> str:
        """Transcribe raw audio bytes (writes a temp file)."""
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            f.write(audio_bytes)
            tmp = f.name
        try:
            return self.transcribe(tmp)
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass
