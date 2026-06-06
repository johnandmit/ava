"""
src/memory/store.py — Episodic Memory Store

Persistent SQLite-backed store for discrete facts about the user.
Each record holds one fact, its source, and a float32 embedding vector
for semantic retrieval via cosine similarity.

Schema
------
    memories(
        id            TEXT PRIMARY KEY,
        content       TEXT NOT NULL,
        source        TEXT NOT NULL,     -- 'conversation' | 'observation' | 'explicit'
        session_id    TEXT NOT NULL,
        embedding     BLOB NOT NULL,     -- float32 array, serialised via struct
        timestamp     INTEGER NOT NULL,  -- unix epoch
        last_recalled INTEGER,           -- unix epoch, null if never recalled
        recall_count  INTEGER DEFAULT 0,
        tags          TEXT,              -- JSON array e.g. ["preference", "personal"]
        pinned        INTEGER DEFAULT 0  -- 1 = never expire, always loaded at session start
    )

Key design decisions
--------------------
- One record per discrete fact — not one record per conversation.
- Embeddings are generated on write (RETRIEVAL_DOCUMENT task type).
- Query embeddings use RETRIEVAL_QUERY task type.
- Pinned records are always returned regardless of similarity score or TTL.
- No automatic deletion: TTL candidates are flagged for user review only.
- Key rotation mirrors GeminiClient — auto-rotates on 429 / quota errors.
- mock=True skips the Gemini API entirely; uses deterministic hash-based
  unit vectors so all read/write/retrieve paths still exercise real logic.

Embedding model
---------------
Uses models/gemini-embedding-001 (3072-dim). This replaced text-embedding-004
which is no longer available via the v1/v1beta APIs.

Usage
-----
    store = MemoryStore()              # real Gemini embeddings
    store = MemoryStore(mock=True)     # no API calls

    store.write(
        content="User's name is John",
        source="explicit",
        session_id="sess_abc",
        tags=["personal"],
    )

    results = store.retrieve("what is the user's name?", top_k=3)
    for r in results:
        print(r["content"])

    store.pin(results[0]["id"])
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import sqlite3
import struct
import time
import uuid
from typing import Optional

from dotenv import load_dotenv
from src.core.interfaces import IMemoryStore

load_dotenv()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DATA_DIR    = os.path.join(os.path.dirname(__file__), "..", "..", "data")
# gemini-embedding-001 replaced text-embedding-004 (which is no longer available)
EMBED_MODEL = "models/gemini-embedding-001"
EMBED_DIM   = 3072         # gemini-embedding-001 output dimension
TTL_DAYS    = 90           # days of no recall before flagging for review

_SOURCES = {"conversation", "observation", "explicit"}


# ---------------------------------------------------------------------------
# MemoryStore
# ---------------------------------------------------------------------------

class MemoryStore(IMemoryStore):
    """
    Episodic memory: write facts, retrieve by semantic similarity.

    Thread-safe for reads. Write path should only be called from the
    MemoryWriter background thread — concurrent writes are serialised by
    SQLite's WAL mode.

    Pass mock=True to skip all Gemini API calls (for testing / --mock mode).
    """

    def __init__(self, db_path: Optional[str] = None, mock: bool = False) -> None:
        os.makedirs(DATA_DIR, exist_ok=True)
        self._db_path = db_path or os.path.join(DATA_DIR, "memory.db")
        self._mock    = mock
        self._init_db()

        if mock:
            self._keys      = []
            self._key_index = 0
            self._client    = None
            print(f"[MemoryStore] Initialised (MOCK — no embeddings API). DB: {self._db_path}")
            return

        # Lazy import so mock mode never imports google.genai
        from google import genai
        self._genai = genai

        # Key pool — mirrors GeminiClient strategy
        raw = os.getenv("GEMINI_KEYS", "")
        self._keys = [k.strip() for k in raw.split(",") if k.strip()]
        if not self._keys:
            raise RuntimeError("No GEMINI_KEYS found in .env")
        self._key_index = 0
        self._client    = self._make_client()
        print(f"[MemoryStore] Initialised. DB: {self._db_path}")
        print(f"[MemoryStore] {len(self._keys)} embedding key(s) loaded. Model: {EMBED_MODEL}")

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def _make_client(self):
        return self._genai.Client(api_key=self._keys[self._key_index])

    def _rotate_key(self) -> None:
        self._key_index = (self._key_index + 1) % len(self._keys)
        self._client    = self._make_client()
        print(f"[MemoryStore] Key rotated → {self._key_index + 1}/{len(self._keys)}")

    def _init_db(self) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id            TEXT PRIMARY KEY,
                    content       TEXT NOT NULL,
                    source        TEXT NOT NULL,
                    session_id    TEXT NOT NULL,
                    embedding     BLOB NOT NULL,
                    timestamp     INTEGER NOT NULL,
                    last_recalled INTEGER,
                    recall_count  INTEGER DEFAULT 0,
                    tags          TEXT,
                    pinned        INTEGER DEFAULT 0
                )
            """)
            conn.commit()

    # ------------------------------------------------------------------
    # Embedding helpers
    # ------------------------------------------------------------------

    def _embed(self, text: str, task_type: str = "RETRIEVAL_DOCUMENT",
               max_retries: int = 7) -> list[float]:
        """
        Return a float32 embedding vector for text.

        Mock mode: deterministic unit vector derived from MD5 hash of text.
        Real mode: Gemini gemini-embedding-001 with key rotation on quota errors.
        """
        if self._mock:
            seed = int(hashlib.md5(text.encode()).hexdigest(), 16)
            rng  = random.Random(seed)
            vec  = [rng.gauss(0, 1) for _ in range(EMBED_DIM)]
            mag  = math.sqrt(sum(x * x for x in vec)) or 1.0
            return [x / mag for x in vec]

        from google.genai import types as genai_types
        for attempt in range(max_retries):
            try:
                result = self._client.models.embed_content(
                    model=EMBED_MODEL,
                    contents=text,
                    config=genai_types.EmbedContentConfig(task_type=task_type),
                )
                return list(result.embeddings[0].values)
            except Exception as exc:
                msg      = str(exc).lower()
                is_quota = any(x in msg for x in ("429", "quota", "rate", "resource_exhausted"))
                if is_quota and attempt < len(self._keys) - 1:
                    self._rotate_key()
                else:
                    raise
        raise RuntimeError("_embed() failed after all retries.")

    @staticmethod
    def _serialise(values: list[float]) -> bytes:
        return struct.pack(f"{len(values)}f", *values)

    @staticmethod
    def _deserialise(data: bytes) -> list[float]:
        count = len(data) // 4
        return list(struct.unpack(f"{count}f", data))

    # ------------------------------------------------------------------
    # Cosine similarity
    # ------------------------------------------------------------------

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na  = math.sqrt(sum(x * x for x in a))
        nb  = math.sqrt(sum(x * x for x in b))
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)

    # ------------------------------------------------------------------
    # Row → dict
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_dict(row: tuple, include_embedding: bool = False) -> dict:
        (id_, content, source, session_id, embedding_blob,
         timestamp, last_recalled, recall_count, tags_json, pinned) = row
        d = {
            "id":            id_,
            "content":       content,
            "source":        source,
            "session_id":    session_id,
            "timestamp":     timestamp,
            "last_recalled": last_recalled,
            "recall_count":  recall_count,
            "tags":          json.loads(tags_json) if tags_json else [],
            "pinned":        bool(pinned),
        }
        if include_embedding:
            d["embedding"] = MemoryStore._deserialise(embedding_blob)
        return d

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def write(
        self,
        content:    str,
        source:     str,
        session_id: str,
        tags:       Optional[list[str]] = None,
        pinned:     bool = False,
    ) -> str:
        if source not in _SOURCES:
            raise ValueError(f"source must be one of {_SOURCES}, got {source!r}")

        record_id = str(uuid.uuid4())
        embedding = self._embed(content, task_type="RETRIEVAL_DOCUMENT")
        blob      = self._serialise(embedding)
        now       = int(time.time())
        tags_json = json.dumps(tags or [])

        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO memories
                    (id, content, source, session_id, embedding, timestamp,
                     last_recalled, recall_count, tags, pinned)
                VALUES (?, ?, ?, ?, ?, ?, NULL, 0, ?, ?)
                """,
                (record_id, content, source, session_id, blob,
                 now, tags_json, 1 if pinned else 0),
            )
            conn.commit()

        print(f"[MemoryStore] Wrote [{source}] {content[:60]!r}")
        return record_id

    # ------------------------------------------------------------------
    # Retrieve
    # ------------------------------------------------------------------

    def retrieve(
        self,
        query:     str,
        top_k:     int   = 5,
        threshold: float = 0.75,
    ) -> list[dict]:
        """
        Retrieve top_k semantically similar records above threshold,
        plus all pinned records. Updates recall metadata.
        """
        query_embedding = self._embed(query, task_type="RETRIEVAL_QUERY")

        with sqlite3.connect(self._db_path) as conn:
            pinned_rows  = conn.execute(
                "SELECT * FROM memories WHERE pinned = 1 ORDER BY timestamp DESC"
            ).fetchall()
            regular_rows = conn.execute(
                "SELECT * FROM memories WHERE pinned = 0 ORDER BY timestamp DESC"
            ).fetchall()

        scored = []
        for row in regular_rows:
            emb = self._deserialise(row[4])
            # Dimension mismatch guard: skip stale 768-dim rows
            if len(emb) != EMBED_DIM:
                continue
            sim = self._cosine(query_embedding, emb)
            if sim >= threshold:
                scored.append((row, sim))

        scored.sort(key=lambda x: x[1], reverse=True)
        top_rows = [r for r, _ in scored[:top_k]]
        all_rows = pinned_rows + top_rows

        now = int(time.time())
        ids_to_update = [row[0] for row in all_rows]
        if ids_to_update:
            with sqlite3.connect(self._db_path) as conn:
                for rid in ids_to_update:
                    conn.execute(
                        "UPDATE memories SET last_recalled=?, recall_count=recall_count+1 WHERE id=?",
                        (now, rid),
                    )
                conn.commit()

        return [self._row_to_dict(row) for row in all_rows]

    def retrieve_recent(self, top_k: int = 5) -> list[dict]:
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM memories
                WHERE pinned = 0 AND last_recalled IS NOT NULL
                ORDER BY last_recalled DESC LIMIT ?
                """,
                (top_k,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Session context
    # ------------------------------------------------------------------

    def session_context(self, query: str, top_k: int = 5) -> list[dict]:
        recency  = self.retrieve_recent(top_k)
        semantic = self.retrieve(query, top_k=top_k, threshold=0.70)
        seen: set[str] = set()
        merged: list[dict] = []
        for record in recency + semantic:
            if record["id"] not in seen:
                seen.add(record["id"])
                merged.append(record)
        return merged

    def mid_session_context(self, text: str, top_k: int = 3) -> list[dict]:
        """
        Phase 8.4 — Mid-session topic trigger.

        Extract capitalized tokens (person names, project names, product names)
        from `text` and keyword-match them against the memory store.

        Uses fast SQL LIKE search — no embedding API call, no latency hit.
        Returns records not already covered by session_context() so the caller
        can merge without re-checking.
        """
        import re as _re
        # Capitalized proper-noun sequences: "John", "Project Alpha", "Spotify"
        tokens = _re.findall(r'\b[A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]+)*\b', text)
        tokens = list(dict.fromkeys(tokens))[:5]  # dedup, cap at 5 entities
        if not tokens:
            return []
        seen: set[str] = set()
        results: list[dict] = []
        for token in tokens:
            for r in self.search(token)[:top_k]:
                if r["id"] not in seen:
                    seen.add(r["id"])
                    results.append(r)
        return results

    def format_context_block(self, records: list[dict]) -> str:
        if not records:
            return ""
        lines = ["What you know about this user:"]
        for r in records:
            lines.append(f"- {r['content']}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # User control
    # ------------------------------------------------------------------

    def pin(self, record_id: str) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("UPDATE memories SET pinned = 1 WHERE id = ?", (record_id,))
            conn.commit()

    def unpin(self, record_id: str) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("UPDATE memories SET pinned = 0 WHERE id = ?", (record_id,))
            conn.commit()

    def delete(self, record_id: str) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("DELETE FROM memories WHERE id = ?", (record_id,))
            conn.commit()
        print(f"[MemoryStore] Deleted {record_id[:8]}")

    def edit(self, record_id: str, new_content: str) -> None:
        new_embedding = self._embed(new_content, task_type="RETRIEVAL_DOCUMENT")
        blob = self._serialise(new_embedding)
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                "UPDATE memories SET content = ?, embedding = ? WHERE id = ?",
                (new_content, blob, record_id),
            )
            conn.commit()
        print(f"[MemoryStore] Edited {record_id[:8]}: {new_content[:60]!r}")

    def get(self, record_id: str) -> Optional[dict]:
        with sqlite3.connect(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM memories WHERE id = ?", (record_id,)
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def get_all(self, pinned_only: bool = False) -> list[dict]:
        query = "SELECT * FROM memories"
        if pinned_only:
            query += " WHERE pinned = 1"
        query += " ORDER BY timestamp DESC"
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(query).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def search(self, text: str) -> list[dict]:
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM memories WHERE LOWER(content) LIKE ? ORDER BY timestamp DESC",
                (f"%{text.lower()}%",),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    # ------------------------------------------------------------------
    # TTL candidates
    # ------------------------------------------------------------------

    def ttl_candidates(self) -> list[dict]:
        cutoff = int(time.time()) - (TTL_DAYS * 86400)
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM memories
                WHERE pinned = 0 AND recall_count = 0 AND timestamp < ?
                ORDER BY timestamp ASC
                """,
                (cutoff,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    def stats(self) -> dict:
        with sqlite3.connect(self._db_path) as conn:
            total  = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            pinned = conn.execute("SELECT COUNT(*) FROM memories WHERE pinned=1").fetchone()[0]
            by_src = conn.execute(
                "SELECT source, COUNT(*) FROM memories GROUP BY source"
            ).fetchall()
        return {
            "total":     total,
            "pinned":    pinned,
            "by_source": {src: cnt for src, cnt in by_src},
        }
