# Backlog

> Prioritized work items. Items at the top are higher priority. Pull from the top.
> Last updated: Session 5, 2026-06-04.

---

## Priority: Now (Phase 5 — Brain Layer, continued)

### [TASK-012] Queue Drain on User-Idle
**Why now:** Background task results currently surface only when the user types their next message (drain is called at the top of the REPL loop). A real drain needs to detect the user transitioning to SILENT and immediately surface any queued results — without waiting for input.
**What to do:**
- Detect user transitioning to SILENT state (or implement a poll/timer that checks for pending results while the REPL is at the input prompt)
- Drain background queue: re-evaluate each queued TASK_RESULT event through the router
- Generate "while you were away" summary if multiple events queued simultaneously
- Test in harness: queue multiple results at once, go idle, watch them drain in order
- Update smoke_test.py

**Estimated effort:** 1 session
**Depends on:** TASK-017 ✅, TASK-018 ✅

**Note on current behaviour:** The test harness already calls `_drain_results()` at the top of each loop iteration (before `input()`). This means results surface as soon as the user hits Enter after their previous turn. The full "drain without waiting for Enter" requires a non-blocking input approach (e.g., threading or select), which is the main work of this task.

---

## Priority: Next (Phase 4 — Voice Layer)

### [TASK-013] Choose and Integrate STT
**Blocked on:** DECISIONS.md [OPEN-5] — settle STT provider first
**Recommendation when ready:** Whisper.cpp locally (privacy + speed). Deepgram as cloud fallback.
**What to do once decided:**
- Install chosen library
- Implement `src/voice/stt.py` — captures mic, transcribes, publishes USER_SPEECH event
- Test: speak → event fires → router handles it

### [TASK-014] Conversation LLM + Ava's Personality
**Status:** GeminiClient is built. System prompt exists in test_harness.py. Needs extraction.
**What to do:**
- Move SYSTEM, ACK_SYSTEM, CLARIFY_SYSTEM prompts out of harness into `src/voice/prompts.py`
- Iterate on Ava's personality — does she sound right? Test with real Gemini once quotas reset.
- Document final system prompts

### [TASK-015] Choose and Integrate TTS
**Blocked on:** DECISIONS.md [OPEN-4] — settle TTS provider first
**Recommendation when ready:** ElevenLabs for quality. Kokoro (local) as fallback.
**What to do once decided:**
- Install chosen library
- Implement `src/voice/tts.py` — takes text, plays audio, streaming preferred
- Update AssistantState: SPEAKING while playing, WAITING when done
- Test: Ava generates text → TTS plays it

### [TASK-016] Voice Round-Trip Test
**Depends on:** TASK-013, TASK-014, TASK-015
**What to do:**
- User speaks → STT → EventBus → Router → LLM → TTS → User hears
- Time the full round-trip. Target: < 2s from end of speech to Ava starting to speak.

---

## Priority: Phase 6 — Vision Layer

### [TASK-019] Screen Capture
**What to do:**
- Implement `src/vision/capture.py` — screenshot on interval or on change
- DXcam for GPU-rendered content (games), mss fallback for standard apps
- Two-stage pixel diff pre-filter before any model call (threshold: 2%–60% change)
- Publish VISION events to EventBus with confidence score and changed region
- Update StateStore: `current_window`, `current_app`

### [TASK-020] Game State Detection
**What to do:**
- Detect specific game events (configurable per game via RoutingMemory task context)
- Gemini Flash-Lite for passive vision analysis (non-live API call)
- Publish GAME_EVENT with confidence score (empty priority — Intent Router assigns)
- Router uses RoutingMemory to decide relevance (is `watching_game` set?)

---

## Priority: Phase 7 — Hands Layer

### [TASK-021] Basic App Control
**What to do:**
- Implement `src/hands/control.py` — open/focus applications by name
- Execution hierarchy: shell first, Playwright second, Browser Agent fallback
- State check before executing: is the app already running? (psutil)
- Retry logic: 3 attempts, 1s/3s/9s backoff
- Test: "open Spotify" → Spotify opens

### [TASK-022] Browser Automation Delegation
**What to do:**
- Hook into the existing browser-agent (`../browser-agent/run_agent.ps1`)
- Implement `src/hands/browser.py` — wraps run_agent.ps1 call
- Hands layer calls run_agent.ps1 with a task string
- Result returned as event to EventBus via Orchestrator

---

## Priority: Phase 8 — Memory Layer

### [TASK-025] Memory Store — SQLite Schema and Embeddings
**What to do:**
- Create `src/memory/store.py`
- SQLite schema: `memories` table as defined in memory documentation
  - id, content, source, session_id, embedding (BLOB), timestamp, last_recalled, recall_count, tags, pinned
- `embed(text)` and `embed_query(text)` using Gemini `text-embedding-004`
- `write(content, source, tags, session_id)` — embed + insert
- `retrieve(query, top_k=5, threshold=0.75)` — cosine similarity, always include pinned
- `delete(id)` — hard delete
- `update(id, content)` — re-embeds on content change
- Unit tests

**Estimated effort:** 1 session
**Depends on:** Gemini API (key must be working)

### [TASK-026] Memory Writer
**What to do:**
- Create `src/memory/writer.py`
- Subscribe to EventBus as read-only consumer
- End-of-turn trigger: lightweight LLM extraction prompt
  - Extracts discrete facts worth keeping across sessions
  - Returns JSON array of fact strings, or empty array
  - Each fact = one `memories` record, source="conversation"
- Explicit trigger: detect "remember that", "my name is", "I prefer" patterns in user speech
  - Immediate write, no extraction needed, source="explicit"
- Fire-and-forget background thread — never in the conversation critical path
- Unit tests using MockLLMClient

**Estimated effort:** 1 session
**Depends on:** TASK-025

### [TASK-027] Session Memory Injection
**What to do:**
- Session-start injection: runs before first user utterance
  - Recency query: 5 most recently recalled records
  - Semantic query: 5 most relevant to session context (time of day, active app)
  - Deduplicate, format as plain-language block
  - Inject into Voice session via send_realtime_input (when Voice layer is built)
  - For now: inject into GeminiClient's chat history at session start
- Mid-session trigger: topic keyword detection → semantic query → inject top-3 above threshold
- Update last_recalled and recall_count on every retrieval
- Test: known facts surface correctly at session start and on topic mention

**Estimated effort:** 1 session
**Depends on:** TASK-025, TASK-026

---

## Priority: Phase 10 — UI (Blocked on [OPEN-6])

All UI tasks are blocked until [OPEN-6] (UI Technology) is settled in DECISIONS.md.

### [TASK-028] UI Technology Decision and Scaffold
**Blocked on:** DECISIONS.md [OPEN-6]
**What to do once decided:**
- Settle [OPEN-6] — Electron + React vs PyQt6 vs other
- Define backend transport layer: how does Python backend expose state to the UI?
  - Options: WebSocket server (asyncio + websockets), REST API (FastAPI), IPC (for Electron)
  - Recommendation: FastAPI + WebSocket for real-time state + REST for config writes
- Scaffold `src/ui/` directory with chosen technology
- "Hello world" window that connects to the backend and reads State Store
- System tray integration (Windows)

**Estimated effort:** 1–2 sessions
**Note:** This task defines the foundation for all subsequent UI tasks. Do not start any other UI task before this one.

### [TASK-029] AVA Page — Core MVP Loop
**Blocked on:** TASK-028, Phase 4 (Voice Layer)
**What to do:**
- Mic button — press-to-talk mode (default) and toggle mode
  - Press-to-talk: hold down → recording, release → sends audio
  - Toggle: click to start recording, click again to stop
  - Visual states: idle / recording (red pulse) / processing (blue arc) / Ava speaking (muted)
- Audio waveform / Ava presence animation
  - Idle: resting state (flat line or gentle orb)
  - User speaking: waveform that reflects mic amplitude
  - Processing: breathing pulse — intentional, not a spinner
  - Ava speaking: waveform reflects TTS audio amplitude
- **Thinking/processing state (non-negotiable):** the gap between user finishing and Ava starting must be visually distinct. A blank screen reads as broken. An animated state reads as intentional.
- Streaming text output
  - Renders token-by-token as Ava speaks
  - Markdown formatted (bold, italic, inline code)
  - User turns and Ava turns visually distinct
  - Auto-scrolls to latest turn; user can scroll up freely
- State Store reads: user_speaking, ava_speaking
- Connects to Voice layer via backend transport

**Estimated effort:** 1–2 sessions
**Depends on:** TASK-028

### [TASK-030] Settings Page — API Keys and Voice
**Blocked on:** TASK-028
**What to do:**
- Gemini key pool management:
  - List configured keys (masked — show last 4 chars only)
  - Status per key: healthy / exhausted / error
  - Add key: input field + save
  - Remove key: with confirmation
- Voice selection:
  - Dropdown of available TTS voices (from chosen TTS provider)
  - Preview button: plays a 5-second sample
  - Saves to config
- Theme toggle: light / dark / system
- These three items are the minimum needed before voice testing

**Estimated effort:** 1 session
**Depends on:** TASK-028

### [TASK-031] Tasks Page
**Blocked on:** TASK-028
**What to do — MVP (read-only first):**
- Task list from Task Registry
- Status badges: running (spinner) / finished (green check) / failed (red X) / cancelled (grey dash)
- Task name, started timestamp, elapsed/total duration
- Filter bar: All / Running / Finished / Failed / Cancelled
- Search: fuzzy match on task name

**Full scope (after MVP):**
- Live log streaming per running task (requires streaming transport)
- Progress bar driven by orchestrator_milestone events (progress_pct field)
- Retry button for failed tasks (re-submits to Orchestrator)
- Cancel button for running tasks (with confirmation if task > 30s old)
- Task detail drill-in: input, output summary, steps taken, sub-tasks, timeline
- Bulk clear: select finished/failed, clear to archive

**Estimated effort:** 1 session (MVP), 1–2 more for full scope
**Depends on:** TASK-028

### [TASK-032] Notifications Page
**Blocked on:** TASK-028
**What to do:**
- Alert feed from Event Bus (P1–P2 events + Orchestrator completion events)
- Each alert: source icon, priority badge, summary text, timestamp, read/unread state
- Mark as read (per item and bulk "mark all read")
- Dismiss (UI-only state — does not modify Event Bus record)
- Filter: All / Unread / by source (Orchestrator / Senses / System / Cron) / by priority
- Notification preferences shortcut → Settings

**Estimated effort:** 1 session
**Depends on:** TASK-028

### [TASK-033] AVA Page — Full Scope
**Blocked on:** TASK-029 (core AVA page), TASK-028
**What to do:**
- Image rendering: inline images in conversation, click to expand full-size
- Document viewer: Markdown (formatted), PDF (page view), plain text, CSV (table)
  - "Open externally" button hands off to OS default app
- Code blocks: syntax highlighting (language auto-detected), line numbers, per-block copy button
- Tool-use visibility chips:
  - Appear inline while Ava is working mid-response
  - "Searching the web…", "Running task…", "Reading your drive…", "Calling [Agent]…"
  - Source: Orchestrator milestone events filtered to current conversation turn
  - Fade out when step completes
- Context/memory indicator:
  - Subtle, non-intrusive indicator in the top bar or sidebar
  - Hover/click to expand: shows memory records injected this session
  - Read-only here — editing in History/Memory page
- Text input fallback: toggled via keyboard shortcut or icon near mic button
- Requires Phase 8 (Memory Layer) for memory indicator

**Estimated effort:** 1–2 sessions
**Depends on:** TASK-029, TASK-025 (memory indicator)

### [TASK-034] History / Memory Page
**Blocked on:** TASK-028, Phase 8 (Memory Layer) must be complete
**What to do:**
- Two-panel layout: conversation history (left), recalled facts (right)
- Recalled facts panel:
  - List all memory records from SQLite
  - Each record: content, source badge, tags, last recalled, recall count, pin toggle
  - Inline edit: click content → editable field → save (re-embeds on save)
  - Delete with confirmation dialog
  - Pin/unpin toggle
  - TTL candidates (recall_count=0 after 90 days) shown with "Review" badge
  - Search: full-text on content
  - Filter: by source, tags, pinned only
  - Export: JSON or plain text
- Conversation history panel:
  - Past sessions ordered by date
  - Each entry: date, auto-generated session summary, duration, message count
  - Pin/star sessions
  - Session detail: best-available reconstruction from Event Bus history
  - Search on session summaries
  - Filter: date range, pinned only, sessions with tasks

**Estimated effort:** 2 sessions
**Depends on:** TASK-028, TASK-025, TASK-026, TASK-027

### [TASK-035] Cron / Scheduled Tasks Page
**Blocked on:** TASK-028, TASK-023 (Scheduler component — not yet written)
**What to do:**
- Schedule list: name, human-readable schedule, next run, last run, last status, enable/disable toggle
- Create/edit modal:
  - Name field
  - Task description: natural language (what should Ava do?)
  - Schedule: NL input ("every weekday at 8am") with cron preview below
  - Toggle to raw cron expression mode
  - NL → cron conversion via lightweight LLM call, shows cron + next 5 run times for verification
- Enable/disable toggle per schedule (writes to Scheduler config)
- Run history per schedule: expandable, last 10 executions, link to Task page per execution
- Manual trigger: "Run now" button → creates Task immediately → navigates to Tasks page

**Estimated effort:** 2 sessions
**Depends on:** TASK-028, TASK-023 (Scheduler)

### [TASK-036] Connections / Tools Page
**Blocked on:** TASK-028, integration registry (new component — not yet designed)
**What to do:**
- Connection list:
  - Each integration: icon, name, type badge (MCP / API / Built-in), description, status badge, enable/disable toggle
  - Status badges: connected (green) / expired (yellow) / error (red) / disabled (grey) / built-in (blue outline)
  - Last used timestamp
- Add MCP server flow:
  - Step 1: paste MCP server URL
  - Step 2: Ava fetches manifest (name, description, tools)
  - Step 3: shows plain-language capability summary, "Add to Ava" button
  - On add: writes URL + manifest to integration registry
- Auth status:
  - OAuth-based: token expiry + "Re-authenticate" button
  - API key-based: masked key + "Rotate key" button
  - MCP: URL + last successful connection time
- Permission scopes: plain-language description of what the integration can access
- Test connection: lightweight ping → shows response time or error, updates status badge
- Built-in capabilities shown at top (non-removable): Shell, Playwright, Browser Agent

**Estimated effort:** 2 sessions
**Depends on:** TASK-028, integration registry component (design TBD)

---

## New Backend Components Required by UI

These components do not exist yet and must be designed and built before the UI pages that depend on them.

### [TASK-023] Scheduler Component
**Required by:** TASK-035 (Cron page)
**What to do:**
- `src/scheduler/scheduler.py` — manages cron schedule definitions
- Schedule definition: name, task_description, cron_expression, enabled, created_at, last_run, next_run
- Persistence: JSON config file (same pattern as Task Registry)
- Trigger mechanism: background thread checks every minute, fires `cron_trigger` event to EventBus when a schedule's time arrives
- `create(name, task_description, cron_expression)` → schedule ID
- `update(id, ...)` — edit name, description, or expression
- `enable(id)` / `disable(id)` → toggle
- `trigger(id)` → fires immediately, bypasses schedule
- NL → cron conversion: lightweight LLM call, returns cron string
- Unit tests

**Estimated effort:** 1 session

### [TASK-024] Integration Registry
**Required by:** TASK-036 (Connections page)
**What to do:**
- `src/integrations/registry.py` — manages connected MCP servers and API integrations
- Integration record: id, name, type (mcp/api/builtin), url (for MCP), manifest, enabled, auth_status, last_used
- Persistence: JSON config file
- `add_mcp(url)` → fetches manifest via MCP list_tools, stores record
- `remove(id)` → removes record (with Orchestrator notification to stop calling it)
- `enable(id)` / `disable(id)` → toggle
- `test(id)` → lightweight connection ping, returns status and latency
- `get_all()` → list (includes built-ins as non-removable entries)
- Orchestrator reads from registry when deciding which Brain agents to call
- Unit tests

**Estimated effort:** 1 session

---

## Cleanup / Housekeeping

### [CLEANUP-001] Delete Debug Scripts (when quota resets)
- `ping_test.py`, `api_test.py`, `key_test.py` — kept until ≥1 Gemini key confirms working
- Delete all of the above plus their `*_out.txt` / `*_err.txt` output files once a key is confirmed good

### [CLEANUP-002] Settle DECISION-7 (EventBus Implementation)
Currently marked as "informal" in DECISIONS.md. The in-memory + SQLite approach is working well. Formally settle it.

---

## Open Questions

- [ ] How should Ava handle two simultaneous long tasks?
  Context: "Research X" then immediately "also monitor Y". Both in TaskRegistry. Does the router need to know about multiple active tasks?

- [ ] Conversation history — owned by Voice layer or EventBus?
  Context: LLM needs conversation history per session. Currently lives in test_harness.py as a local list. When Voice layer is built, where does it live? Recommendation: Voice layer owns it (it's dialogue context, not event history).

- [ ] What is Ava's final name?
  Context: "Ava" is working name. Placeholder. Not urgent.

- [ ] [OPEN-6] UI Technology — See DECISIONS.md. Electron vs PyQt6 vs FastAPI+React vs other. Must be settled before TASK-028.

- [ ] Log streaming transport — How does the Orchestrator's internal log reach the UI in real time? Depends on [OPEN-6] decision.

- [ ] Conversation logging — Raw transcripts are not stored by default (per Memory docs). What exactly is available in the History page session detail view? Decision needed before TASK-034.

- [ ] Screen snapshots — Do Vision events store a snapshot of the screen region? If yes: where, how long, how accessed from Notifications page?
