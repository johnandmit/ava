"""
src/memory/store.py — SQLite-backed memory store with embeddings.

Schema: memories(id, content, source, session_id, embedding BLOB, timestamp,
last_recalled, recall_count, tags JSON, pinned INT)

Embeddings use Gemini text-embedding-004 (RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY).

Operations:
- write(content, source, session_id, tags)
- retrieve(query, top_k=5, threshold=0.75)
- update_recall(id)
- pin(id)
- unpin(id)
- delete(id)

MemoryWriter is fire-and-forget (never blocks critical path).
"""

import sqlite3
import json
import numpy as np
from typing import List, Dict, Optional, Any
from datetime import datetime
from google.generativeai import GenerativeModel
from src.core.types import EventSource


# Gemini embedding model
_EMBEDDING_MODEL = GenerativeModel("text-embedding-004")
_EMBEDDING_TASK_DOCUMENT = "RETRIEVAL_DOCUMENT"
_EMBEDDING_TASK_QUERY = "RETRIEVAL_QUERY"


class MemoryStore:
    """SQLite-backed memory store with embeddings."""

    def __init__(self, db_path: str = "data/memories.db") -> None:
        """Initialize SQLite connection and create schema."""
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        """Create the memories table if it doesn't exist."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    source TEXT NOT NULL,  -- e.g., 'explicit', 'conversation', 'vision'
                    session_id TEXT,
                    embedding BLOB,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    last_recalled DATETIME,
                    recall_count INTEGER DEFAULT 0,
                    tags TEXT,  -- JSON array
                    pinned INTEGER DEFAULT 0  -- 0=unpinned, 1=pinned
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_embedding ON memories(embedding)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_pinned ON memories(pinned)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_recall ON memories(recall_count)")

    def _embed(self, text: str, task_type: str) -> List[float]:
        """Generate embedding for text using Gemini."""
        result = _EMBEDDING_MODEL.embed_content(
            model="text-embedding-004",
            content=text,
            task_type=task_type,
        )
        return result.embedding

    def embed(self, text: str) -> List[float]:
        """Embed text for document storage."""
        return self._embed(text, _EMBEDDING_TASK_DOCUMENT)

    def embed_query(self, text: str) -> List[float]:
        """Embed text for query."""
        return self._embed(text, _EMBEDDING_TASK_QUERY)

    def write(
        self,
        content: str,
        source: str,
        session_id: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> int:
        """Write a memory record and return its id."""
        embedding = self.embed(content)
        tags_json = json.dumps(tags) if tags else "[]"

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO memories (
                    content, source, session_id, embedding, tags
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (content, source, session_id, embedding, tags_json),
            )
            return cursor.lastrowid

    def retrieve(
        self, query: str, top_k: int = 5, threshold: float = 0.75
    ) -> List[Dict[str, Any]]:
        """Retrieve top_k records by cosine similarity."""
        query_embedding = self.embed_query(query)
        query_array = np.array(query_embedding).astype(np.float32)

        with sqlite3.connect(self.db_path) as conn:
            # Fetch all embeddings (pinned first, then similarity)
            cursor = conn.execute(
                """
                SELECT id, content, source, session_id, embedding, tags, pinned
                FROM memories
                ORDER BY pinned DESC, recall_count DESC
                """
            )
            rows = cursor.fetchall()

        if not rows:
            return []

        # Compute cosine similarity
        similarities = []
        for row in rows:
            emb = np.frombuffer(row[4], dtype=np.float32)
            cosine_sim = np.dot(query_array, emb) / (
                np.linalg.norm(query_array) * np.linalg.norm(emb)
            )
            if cosine_sim >= threshold or row[6] == 1:  # Include pinned
                similarities.append((cosine_sim, row))

        # Sort by similarity (desc) and return top_k
        similarities.sort(reverse=True, key=lambda x: x[0])
        return [
            {
                "id": row[0],
                "content": row[1],
                "source": row[2],
                "session_id": row[3],
                "tags": json.loads(row[5]) if row[5] else [],
                "pinned": bool(row[6]),
                "similarity": sim,
            }
            for sim, row in similarities[:top_k]
        ]

    def update_recall(self, id: int) -> None:
        """Update last_recalled and recall_count."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                UPDATE memories
                SET last_recalled = CURRENT_TIMESTAMP,
                    recall_count = recall_count + 1
                WHERE id = ?
                """,
                (id,),
            )

    def pin(self, id: int) -> None:
        """Pin a memory record."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE memories SET pinned = 1 WHERE id = ?", (id,))

    def unpin(self, id: int) -> None:
        """Unpin a memory record."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE memories SET pinned = 0 WHERE id = ?", (id,))

    def delete(self, id: int) -> None:
        """Delete a memory record."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM memories WHERE id = ?", (id,))

    def session_context(self, query: str, top_k: int = 5) -> str:
        """Retrieve recency + semantic context for session start."""
        records = self.retrieve(query, top_k=top_k)
        return self._format_context_block(records)

    def mid_session_context(self, text: str, top_k: int = 3) -> str:
        """Regex extract proper nouns and retrieve related context."""
        import re
        # Simple regex for capitalized words (proper nouns)
        nouns = re.findall(r"\b[A-Z][a-zA-Z]+\b", text)
        if not nouns:
            return ""
        # Query for each noun and deduplicate
        records = []
        seen_ids = set()
        for noun in nouns:
            for record in self.retrieve(noun, top_k=top_k):
                if record["id"] not in seen_ids:
                    records.append(record)
                    seen_ids.add(record["id"])
        return self._format_context_block(records)

    def _format_context_block(self, records: List[Dict[str, Any]]) -> str:
        """Format records into a system prompt block."""
        if not records:
            return "No relevant memory."
        context = "\n".join(
            f"- {record['content']}"
            f"{f' (tags: {', '.join(record['tags'])})' if record['tags'] else ''}"
            for record in records
        )
        return f"What you know about this user:\n{context}"
