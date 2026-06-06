import sys
sys.stdout.reconfigure(line_buffering=True)
from dotenv import load_dotenv
load_dotenv()
import os, requests

keys = [k.strip() for k in os.getenv("GEMINI_KEYS","").split(",") if k.strip()]
key = keys[0]

for model in ["gemini-embedding-001", "gemini-embedding-2"]:
    for ver in ["v1", "v1beta"]:
        url = f"https://generativelanguage.googleapis.com/{ver}/models/{model}:embedContent?key={key}"
        r = requests.post(
            url,
            json={"content": {"parts": [{"text": "hello world"}]}},
            timeout=15
        )
        if r.status_code == 200:
            data = r.json()
            values = data.get("embedding", {}).get("values", [])
            print(f"OK  {ver}/{model}: dim={len(values)}")
        else:
            print(f"ERR {ver}/{model}: {r.status_code} {r.text[:120]}")
