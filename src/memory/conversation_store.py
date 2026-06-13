"""
src/memory/conversation_store.py — SQLite-backed conversation history.

Schema: conversations(id, session_id, title, summary, start_time, end_time)
"""

import sqlite3
from typing import List, Dict, Optional
from datetime import datetime


class ConversationStore:
    """SQLite-backed conversation history store."""

    def __init__(self, db_path: str = "data/conversations.db") -> None:
        """Initialize SQLite connection and create schema."""
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        """Create the conversations table if it doesn't exist."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    title TEXT,
                    summary TEXT,
                    start_time DATETIME NOT NULL,
                    end_time DATETIME
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_session ON conversations(session_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_start ON conversations(start_time)")

    def create(self, session_id: str, title: str, summary: str) -> int:
        """Create a new conversation record."""
        start_time = datetime.now().isoformat()
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO conversations (session_id, title, summary, start_time)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, title, summary, start_time),
            )
            return cursor.lastrowid

    def update(self, conversation_id: int, title: Optional[str] = None,
               summary: Optional[str] = None, end_time: Optional[str] = None) -> None:
        """Update a conversation record."""
        updates = []
        params = []
        if title:
            updates.append("title = ?")
            params.append(title)
        if summary:
            updates.append("summary = ?")
            params.append(summary)
        if end_time:
            updates.append("end_time = ?")
            params.append(end_time)
        params.append(conversation_id)

        if updates:
            query = f"UPDATE conversations SET {', '.join(updates)} WHERE id = ?"
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(query, params)

    def get_all(self, limit: int = 50) -> List[Dict[str, str]]:
        """Retrieve all conversation records."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                SELECT id, session_id, title, summary, start_time, end_time
                FROM conversations
                ORDER BY start_time DESC
                LIMIT ?
                """,
                (limit,),
            )
            return [{
                "id": row[0],
                "session_id": row[1],
                "title": row[2],
                "summary": row[3],
                "start_time": row[4],
                "end_time": row[5],
            } for row in cursor.fetchall()]

    def get_by_session(self, session_id: str) -> List[Dict[str, str]]:
        """Retrieve conversations by session_id."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                SELECT id, session_id, title, summary, start_time, end_time
                FROM conversations
                WHERE session_id = ?
                ORDER BY start_time DESC
                """,
                (session_id,),
            )
            return [{
                "id": row[0],
                "session_id": row[1],
                "title": row[2],
                "summary": row[3],
                "start_time": row[4],
                "end_time": row[5],
            } for row in cursor.fetchall()]

    def delete(self, conversation_id: int) -> None:
        """Delete a conversation record."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))