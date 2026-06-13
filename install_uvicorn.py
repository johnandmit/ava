import subprocess
import sys

try:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "uvicorn"])
    print("Uvicorn installed successfully.")
except subprocess.CalledProcessError as e:
    print(f"Failed to install uvicorn: {e}")