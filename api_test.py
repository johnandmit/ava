import sys
sys.stdout.reconfigure(line_buffering=True)
from dotenv import load_dotenv
import os, requests

load_dotenv()
keys = [k.strip() for k in os.getenv('GEMINI_KEYS', '').split(',') if k.strip()]
key = keys[0]
print(f"Testing key: {key[:8]}...")

url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}"
try:
    resp = requests.post(
        url,
        json={"contents": [{"parts": [{"text": "Say hi"}]}]},
        timeout=10
    )
    print(f"HTTP Status: {resp.status_code}")
    print(f"Body: {resp.text[:300]}")
except Exception as e:
    print(f"Request failed: {type(e).__name__}: {e}")
