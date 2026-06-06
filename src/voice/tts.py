"""
src/voice/tts.py — Text-to-Speech Engine (Phase 4)

Two TTS backends:
  1. EdgeTTS (preferred) — Microsoft neural voices via `edge-tts` package.
     Free, high quality, no API key. Requires: pip install edge-tts
     Synthesizes MP3 audio server-side, streams to browser as base64 over WebSocket.

  2. Browser SpeechSynthesis (fallback) — handled entirely client-side in index.html.
     No server-side component. Lower quality but zero dependencies.

Usage (server-side):
    engine = EdgeTTSEngine()
    audio_bytes = await engine.synthesize("Hello world")

The AvaSession in server.py will call handle_tts() which uses this engine
and sends: {"type": "audio", "data": "<base64-mp3>", "format": "mp3"}
"""
from __future__ import annotations

try:
    import edge_tts as _edge_tts
    _EDGE_TTS_AVAILABLE = True
except ImportError:
    _EDGE_TTS_AVAILABLE = False

TTS_AVAILABLE = _EDGE_TTS_AVAILABLE

# High-quality English voices (display name, voice id)
VOICES: list[dict] = [
    {"name": "Aria — US, Female",    "id": "en-US-AriaNeural"},
    {"name": "Jenny — US, Female",   "id": "en-US-JennyNeural"},
    {"name": "Guy — US, Male",       "id": "en-US-GuyNeural"},
    {"name": "Davis — US, Male",     "id": "en-US-DavisNeural"},
    {"name": "Sonia — UK, Female",   "id": "en-GB-SoniaNeural"},
    {"name": "Ryan — UK, Male",      "id": "en-GB-RyanNeural"},
    {"name": "Natasha — AU, Female", "id": "en-AU-NatashaNeural"},
    {"name": "William — AU, Male",   "id": "en-AU-WilliamNeural"},
]

DEFAULT_VOICE = "en-US-AriaNeural"


class EdgeTTSEngine:
    """
    Async TTS engine using Microsoft Edge neural voices.

    Install: pip install edge-tts
    """

    def __init__(self, voice: str = DEFAULT_VOICE) -> None:
        if not _EDGE_TTS_AVAILABLE:
            raise RuntimeError(
                "edge-tts not installed. Run: pip install edge-tts\n"
                "Without it, the browser will fall back to native SpeechSynthesis."
            )
        self.voice = voice

    async def synthesize(self, text: str) -> bytes:
        """Convert text to MP3 bytes. Raises on API failure."""
        communicate = _edge_tts.Communicate(text, self.voice)
        audio = b""
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio += chunk["data"]
        return audio

    def set_voice(self, voice_id: str) -> None:
        self.voice = voice_id

    @staticmethod
    def voices() -> list[dict]:
        return VOICES
