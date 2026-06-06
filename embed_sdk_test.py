import sys
sys.stdout.reconfigure(line_buffering=True)
from dotenv import load_dotenv
load_dotenv()
import os
from google import genai
from google.genai import types as genai_types

keys = [k.strip() for k in os.getenv("GEMINI_KEYS","").split(",") if k.strip()]
key = keys[0]

client = genai.Client(api_key=key)

# Test gemini-embedding-001
print("Testing gemini-embedding-001...")
result = client.models.embed_content(
    model="models/gemini-embedding-001",
    contents="hello world",
    config=genai_types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
)
print("Type:", type(result))
print("Has embeddings:", hasattr(result, 'embeddings'))
if hasattr(result, 'embeddings'):
    print("Embeddings count:", len(result.embeddings))
    print("First embedding type:", type(result.embeddings[0]))
    vals = result.embeddings[0].values
    print("Values length:", len(vals))
    print("First 5 values:", vals[:5])

# Also test gemini-embedding-2
print("\nTesting gemini-embedding-2...")
result2 = client.models.embed_content(
    model="models/gemini-embedding-2",
    contents="hello world",
    config=genai_types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"),
)
if hasattr(result2, 'embeddings'):
    print("Dim:", len(result2.embeddings[0].values))
    print("OK!")
