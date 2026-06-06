import sys
sys.stdout.reconfigure(line_buffering=True)
from dotenv import load_dotenv
load_dotenv()
import os, requests

keys = [k.strip() for k in os.getenv("GEMINI_KEYS","").split(",") if k.strip()]

# Try all keys, find one that works on chat
working_key = None
for key in keys:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}"
    r = requests.post(url, json={"contents": [{"parts": [{"text": "hi"}]}]}, timeout=10)
    if r.status_code == 200:
        working_key = key
        print(f"Found working key: {key[:15]}...")
        break
    else:
        print(f"Key {key[:10]}: {r.status_code}")

if not working_key:
    print("No working chat key, using first key anyway")
    working_key = keys[0]

# List all models
key = working_key
print("\nListing models:")
for ver in ["v1", "v1beta"]:
    url = f"https://generativelanguage.googleapis.com/{ver}/models?key={key}&pageSize=100"
    r = requests.get(url, timeout=10)
    if r.status_code == 200:
        data = r.json()
        models = data.get("models", [])
        print(f"\n{ver} - {len(models)} models:")
        for m in models:
            name = m.get("name","")
            methods = m.get("supportedGenerationMethods", [])
            if "embedContent" in methods or "embed" in name.lower():
                print(f"  EMBED: {name} | {methods}")
    else:
        print(f"{ver}: {r.status_code} {r.text[:100]}")
