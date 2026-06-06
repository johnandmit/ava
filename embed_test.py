import sys
sys.stdout.reconfigure(line_buffering=True)
from dotenv import load_dotenv
load_dotenv()
import os, requests

keys = [k.strip() for k in os.getenv("GEMINI_KEYS","").split(",") if k.strip()]
key = keys[0]
print(f"Key: {key[:15]}...")

tests = [
    ("v1",     "text-embedding-004"),
    ("v1beta", "text-embedding-004"),
    ("v1",     "embedding-001"),
    ("v1beta", "embedding-001"),
    ("v1beta", "gemini-embedding-exp-03-07"),
    ("v1",     "gemini-embedding-exp-03-07"),
]

for ver, model in tests:
    url = f"https://generativelanguage.googleapis.com/{ver}/models/{model}:embedContent?key={key}"
    try:
        r = requests.post(
            url,
            json={"content": {"parts": [{"text": "hello world"}]}},
            timeout=10
        )
        print(f"  {ver}/{model}: HTTP {r.status_code} {r.text[:120]}")
    except Exception as e:
        print(f"  {ver}/{model}: ERROR {e}")
