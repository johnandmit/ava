"""
src/voice — Voice Layer (Phase 4)

STT → LLM → TTS pipeline.

STT:  Browser Web Speech API (client-side, default) or Whisper (server-side, optional).
LLM:  GeminiClient (shared with all other layers, via server.py AvaSession).
TTS:  edge-tts Microsoft neural voices (server-side) or browser SpeechSynthesis (fallback).

Components
----------
  prompts.py  — All system prompts for LLM calls (imported by server.py, brain/agent.py)
  tts.py      — EdgeTTSEngine — async MP3 synthesis, streamed to browser via WS
  stt.py      — WhisperSTT   — optional server-side transcription

Phase 4 decisions
-----------------
STT: Browser Web Speech API (settles OPEN-5 for MVP — revisit for privacy/offline).
TTS: edge-tts (settles OPEN-4 for MVP — revisit ElevenLabs for higher expressiveness).
"""

from src.voice.tts import EdgeTTSEngine, TTS_AVAILABLE, VOICES, DEFAULT_VOICE
from src.voice.stt import WhisperSTT, STT_AVAILABLE

__all__ = [
    "EdgeTTSEngine",
    "TTS_AVAILABLE",
    "VOICES",
    "DEFAULT_VOICE",
    "WhisperSTT",
    "STT_AVAILABLE",
]
