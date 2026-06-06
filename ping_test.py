import sys, os
sys.path.insert(0, '.')
print("Starting ping test...", flush=True)
from src.core.llm import GeminiClient
llm = GeminiClient()
print("Sending ping to Gemini...", flush=True)
try:
    reply = llm.generate("Reply with exactly the word: PING_OK and nothing else.")
    print(f"SUCCESS: {repr(reply[:100])}", flush=True)
except Exception as e:
    print(f"FAILED: {e}", flush=True)
