import sys
sys.stdout.reconfigure(line_buffering=True)
from dotenv import load_dotenv
import os, requests

load_dotenv()
keys = [k.strip() for k in os.getenv('GEMINI_KEYS', '').split(',') if k.strip()]
print(f"Testing {len(keys)} keys...")

url_template = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}"

good = []
for i, key in enumerate(keys, 1):
    try:
        resp = requests.post(
            url_template.format(key=key),
            json={"contents": [{"parts": [{"text": "hi"}]}]},
            timeout=10
        )
        status = resp.status_code
        if status == 200:
            print(f"  Key {i}: OK (200)")
            good.append(i)
        elif status == 429:
            print(f"  Key {i}: QUOTA EXCEEDED (429)")
        else:
            print(f"  Key {i}: HTTP {status} — {resp.text[:100]}")
    except Exception as e:
        print(f"  Key {i}: ERROR — {e}")

print(f"\nResult: {len(good)}/{len(keys)} keys working. Good keys: {good}")
