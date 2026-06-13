from src.ui.server import app

print("Server module imported successfully.")

# Test if the app is a FastAPI instance
from fastapi import FastAPI

if isinstance(app, FastAPI):
    print("App is a valid FastAPI instance.")
else:
    print("App is not a valid FastAPI instance.")