@echo off
start cmd /K ""C:\Users\john\AppData\Local\Programs\Python\Python312\python.exe" -m uvicorn src.ui.server:app --port 8765 --env AVA_MOCK_LLM=1"