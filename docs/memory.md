# Ava — Memory

## Role

The Memory system gives Ava continuity across sessions. Without it, every conversation starts from zero. With it, Ava knows who the user is, what they care about, and what has happened before — from the first word of every session.

Memory is not the Event Bus. Memory is not Routing Memory. These are three separate systems that are frequently confused.

| System | What it is | Lifetime |
|--------|-----------|----------|
| Working Memory | Gemini Live's native session context | Dies with session — intentional |
| Routing Memory | Intent Router attention state | Dies with session — intentional |
| Episodic Memory | SQLite database with embeddings | Persists across sessions — this document |

The Event Bus is not memory. It is a delivery mechanism. The Memory Writer subscribes to it as a read-only consumer to know when to extract facts. The actual memory lives entirely in SQLite.

---

## Three Layers

### Layer 1 — Working Memory

Gemini Live's native session context. No implementation required. The model maintains conversational state throughout the session automatically. Lost when the session ends — this is intentional. Cost and privacy both favour not persisting raw conversation transcripts.

### Layer 2 — Episodic Memory

The persistent layer. Discrete facts extracted from conversations, stored as records with embedding vectors, retrieved by semantic similarity. This is what allows Ava to remember across sessions.

### Layer 3 — Routing Memory

Session-level attention state for the Intent Router. Documented in `intent-router.md`. Not memory in the persistent sense — it is current state, not history.

---

## Database Schema

SQLite. One table. One record per discrete fact.

```sql
CREATE TABLE memories (
    id TEXT PRIMARY KEY,
    content TEXT NOT NULL,
    source TEXT NOT NULL,          -- 'conversation' | 'observation' | 'explicit'
    session_id TEXT NOT NULL,
    embedding BLOB NOT NULL,       -- float32 array, serialised
    timestamp INTEGER NOT NULL,
    last_recalled INTEGER,
    recall_count INTEGER DEFAULT 0,
    tags TEXT,                     -- JSON array: ["preference", "personal", "project"]
    pinned INTEGER DEFAULT 0       -- 1 = excluded from TTL, always loaded
);
```

One record per fact. Not one record per conversation. The extraction step is responsible for breaking conversations into discrete, retrievable units.

---

## Embeddings

Provider: Gemini Embedding API (`text-embedding-004` model).

Each memory record's `content` field is embedded on write. The embedding is stored as a serialised float32 array in the `embedding` column. Retrieval uses cosine similarity against a query embedding generated at read time.

```python
import google.generativeai as genai

def embed(text: str) -> list[float]:
    result = genai.embed_content(
        model="models/text-embedding-004",
        content=text,
        task_type="RETRIEVAL_DOCUMENT"
    )
    return result["embedding"]

def embed_query(text: str) -> list[float]:
    result = genai.embed_content(
        model="models/text-embedding-004",
        content=text,
        task_type="RETRIEVAL_QUERY"
    )
    return result["embedding"]
```

Embedding happens on write only. Query embedding happens on read. No local model required.

---

## Write Path

Two triggers for writing a memory record.

### Trigger 1 — Explicit

User says "remember that," "my name is," "I prefer," or any similar explicit statement. Detected by keyword matching in the Voice layer. Immediate write — no extraction step needed. Source: `explicit`.

### Trigger 2 — End-of-turn Extraction

After each conversational turn, the Memory Writer runs a lightweight extraction prompt on a short-context flash model:

```
From this conversation turn, extract any facts worth remembering about
the user across future sessions. Return a JSON array of discrete fact
strings, or an empty array if nothing is worth keeping.

Only extract things that would still be relevant in a future session.
Do not extract things that are only relevant to this conversation.
Do not extract task instructions or commands.

Examples of facts worth keeping:
- "User's name is John"
- "User is building a voice AI companion called Ava"
- "User prefers dark mode"
- "User is studying for dentistry at Otago"

Examples of facts not worth keeping:
- "User asked about streaming setup"
- "User wants to research voice latency"
```

Each string in the returned array becomes one memory record. Source: `conversation`.

This runs fire-and-forget. It does not block the conversation. It does not surface to the user.

### Memory Writer Component

The Memory Writer is a lightweight background component. It:
- Subscribes to the Event Bus as a read-only consumer
- Receives turn-completion signals from the Voice layer
- Runs the extraction prompt
- Embeds the extracted facts
- Writes records to SQLite

It does not speak. It has no routing logic. It is never in the critical path.

---

## Read Path

### Session Start

Before the first user utterance is processed, the Memory system loads and injects a condensed user context block.

Two queries run in parallel:
- **Recency query:** 5 most recently recalled records (`ORDER BY last_recalled DESC LIMIT 5`)
- **Semantic query:** 5 most semantically relevant records, using the session's initial context as the query — time of day, active application, or the first utterance if available

Combined, deduplicated, formatted as a plain-language block, injected into the Voice session:

```python
await session.send_realtime_input(text="""
What you know about this user:
- Their name is John.
- They are building a voice AI companion called Ava.
- They prefer technical depth in responses.
- They are a Year 12 student pursuing dentistry at Otago.
""")
```

On recall, each record's `last_recalled` timestamp and `recall_count` are updated.

### Mid-Session Triggers

When the user mentions a person, project, or topic that may have associated memories, the Voice layer queries the memory store and injects relevant records at the next injection window.

Trigger: Voice layer detects a topic keyword and calls the memory store with a semantic query against that keyword. Top-3 results above a similarity threshold are injected. Below threshold: nothing injected, no inference made.

---

## Retrieval — Cosine Similarity

```python
import numpy as np

def cosine_similarity(a: list[float], b: list[float]) -> float:
    a, b = np.array(a), np.array(b)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))

def retrieve(query: str, top_k: int = 5, threshold: float = 0.75) -> list[dict]:
    query_embedding = embed_query(query)
    all_records = db.execute("SELECT * FROM memories WHERE pinned = 0").fetchall()
    pinned = db.execute("SELECT * FROM memories WHERE pinned = 1").fetchall()

    scored = [
        (record, cosine_similarity(query_embedding, deserialise(record["embedding"])))
        for record in all_records
    ]
    scored.sort(key=lambda x: x[1], reverse=True)

    results = [r for r, score in scored if score >= threshold][:top_k]
    return pinned + results   # pinned records always included
```

Pinned records are always returned regardless of similarity score or TTL.

---

## What Brain Agents Receive

When the Orchestrator delegates a task to a Brain agent, it includes a condensed memory summary in the task context. Brain agents do not need their own memory system — relevant user context arrives with each task.

```json
{
  "task": "Research the latest developments in voice AI latency",
  "user_context": {
    "name": "John",
    "project": "Ava — AI companion",
    "preferences": "Technical depth preferred. Structured findings."
  },
  "task_id": "task_abc123"
}
```

The Orchestrator generates `user_context` by running a session-start-style memory query scoped to the task description. The most relevant facts for that specific task are included, not the full memory set.

---

## TTL and Pinning

Records are not kept forever by default.

| Condition | Behaviour |
|-----------|-----------|
| `recall_count = 0` after 90 days | Candidate for deletion — surfaced in History/Memory tab for user review |
| `pinned = 1` | Never deleted, always loaded at session start regardless of relevance score |
| Explicit user deletion | Immediate hard delete, embedding removed |

There is no automatic deletion. The system flags candidates; the user decides. This is a privacy and trust decision — Ava does not silently discard things the user may have said.

---

## User-Facing Controls (History/Memory Tab)

| Control | Function |
|---------|----------|
| List all records | Searchable by content or tag |
| Delete record | Hard delete — immediate |
| Edit record | Correct a misextracted fact |
| Pin record | Excluded from TTL, always loaded |
| Export all | Full SQLite dump or JSON export |
| View recall history | When a record was last used and how often |

---

## What Memory Is Not

**Memory is not a conversation log.** Raw conversation transcripts are not stored. Only discrete extracted facts persist. If the user wants to review what was said in a session, that is a separate logging feature and is not part of this system.

**Memory is not always-on retrieval.** The system does not query the database on every turn. It queries at session start, on explicit mid-session triggers, and when building task context for the Orchestrator. Constant retrieval would add latency and noise.
