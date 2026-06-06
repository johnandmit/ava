"""
run_ui.py — Launch the Ava Dev UI

Usage:
    python run_ui.py              # default: localhost:8765
    python run_ui.py --port 9000
    python run_ui.py --mock       # force MockLLMClient (no API calls)

Then open http://localhost:8765 in your browser.
"""

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Ensure the static dir exists before the server tries to serve from it
STATIC_DIR = os.path.join(ROOT, "src", "ui", "static")
os.makedirs(STATIC_DIR, exist_ok=True)

# Copy index.html into place if it's not there yet
INDEX_SRC  = os.path.join(ROOT, "src", "ui", "static", "index.html")


def main():
    parser = argparse.ArgumentParser(description="Ava Dev UI launcher")
    parser.add_argument("--host",   default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port",   default=8765, type=int, help="Bind port (default: 8765)")
    parser.add_argument("--reload", action="store_true",   help="Enable auto-reload (dev mode)")
    parser.add_argument("--mock",   action="store_true",   help="Force MockLLMClient")
    args = parser.parse_args()

    # Inject mock flag into env so the server can read it
    if args.mock:
        os.environ["AVA_MOCK_LLM"] = "1"

    try:
        import uvicorn
    except ImportError:
        print("ERROR: uvicorn not installed. Run:  pip install uvicorn[standard]")
        sys.exit(1)

    print(f"""
╔══════════════════════════════════════════════╗
║           AVA DEV UI                         ║
╠══════════════════════════════════════════════╣
║  URL  →  http://{args.host}:{args.port:<20}  ║
║  LLM  →  {'Mock (no API)' if args.mock else 'Gemini (from .env)   ':<20}  ║
║  Mode →  {'reload' if args.reload else 'production  ':<20}  ║
╚══════════════════════════════════════════════╝
""")

    uvicorn.run(
        "src.ui.server:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
