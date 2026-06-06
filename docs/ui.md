# UI Specification

> The frontend interface for Ava. This document covers all pages, their purpose, what each contains, which backend state they read from, and MVP vs full scope.
> Last updated: Session 5, 2026-06-04.

---

## Design Philosophy

The UI is a **window into Ava's state**, not a chat interface. It should communicate:
- What Ava is doing right now
- What Ava is responsible for
- What happened while you were away
- What Ava has access to

Most of the time, the user won't be looking at the UI at all — they'll be talking to Ava. The UI exists for configuration, monitoring, and the moments where voice alone isn't enough (viewing documents, checking task history, managing schedules).

Three constraints shape every design decision:

1. **Voice is primary.** The UI augments voice interaction; it does not replace it. Every page should be legible at a glance, not require careful reading.
2. **State, not data entry.** Most pages are read-only views of backend state. Write operations (create schedule, disable integration, edit memory) are the exception.
3. **Transparency builds trust.** For an autonomous assistant, the user needs to see what Ava can do, what she's doing, and what she remembers. Opacity causes distrust.

---

## Navigation Structure

The app has a persistent left sidebar with icon + label navigation. Main content fills the right panel. No nested navigation — all pages are one click from the sidebar.

```
┌────────────────────────────────────────────────┐
│  AVA    [status dot]   [waveform]               │  ← top bar (always visible)
├──────────┬─────────────────────────────────────┤
│          │                                     │
│  ●  AVA  │         Main content area           │
│     Tasks│                                     │
│     Cron │                                     │
│  Connections                                   │
│  History │                                     │
│  Settings│                                     │
│  Alerts  │                                     │
│          │                                     │
└──────────┴─────────────────────────────────────┘
```

**Top bar (persistent):**
- Ava's status dot — colour-coded: green (listening), blue (thinking), purple (speaking), grey (idle/offline)
- Compact waveform — always visible, reflects current audio state
- Active task count badge — "2 running" if tasks are in flight
- Notification bell with unread count

**System tray:** Ava lives in the Windows system tray when the window is minimised. Tray icon mirrors the status dot colour. Right-click menu: Open, Mute, Exit.

---

## UI Technology Decision

See `DECISIONS.md` [OPEN-6]. Not yet settled. The two leading options are:

- **Electron + React:** web-based UI with Python backend communicated over a local WebSocket/REST API. Best for complex animated UI (waveform, streaming). Most mature ecosystem.
- **PyQt6 / PySide6:** native Python UI. Simpler stack (one language). Less capable for rich animations and streaming text.

Until [OPEN-6] is settled, UI code should not be written. The spec below is technology-agnostic.

---

## Global Components

These appear across multiple pages or are always visible.

### Ava Status Indicator
Shows Ava's current state at all times. Reads `user_speaking` and `ava_speaking` from State Store, plus Orchestrator state.

| State | Colour | Animation |
|-------|--------|-----------|
| Idle / listening | Green | Slow pulse |
| User speaking | Amber | Waveform mirrors mic input |
| Processing (thinking) | Blue | Rotating arc or breathing pulse |
| Ava speaking | Purple | Waveform mirrors TTS output |
| Task running in background | Blue dot badge | Static |
| Connection error | Red | Static |

### Running Task Badge
Persistent indicator (top bar or sidebar) showing count of in-flight Orchestrator tasks. Clicking opens the Tasks page filtered to "running."

---

## Pages

---

### 1. AVA — Main Interface

**Purpose:** The primary interaction surface. Where the user talks to Ava and sees her responses. Everything else is support; this is the product.

**Data sources:**
- State Store: `user_speaking`, `ava_speaking`, `active_window`, `current_task`
- Voice layer: streaming text output (TTS transcript)
- Intent Router: tool-use context events ("searching the web…")
- Memory system: memory indicator (what was injected this session)
- Event Bus: conversation turn history

---

#### MVP (voice test — build first)

**Mic button**
- Large, central, unmissable.
- Two modes: press-to-talk (hold to speak, release to send) and toggle (click once to start, click again to stop).
- Toggle switches in Settings.
- Visual states:
  - Idle: default (grey/neutral)
  - Recording: active (red pulsing ring)
  - Processing: thinking (blue animation — spinner or arc)
  - Ava speaking: muted/disabled (Ava has the floor)

**Audio waveform / talking animation**
- Ava's visual presence. Always visible in the main area.
- States:
  - Idle: flat line or resting orb
  - User speaking: waveform reflects mic amplitude
  - Processing: slow breathing pulse — intentional, not broken
  - Ava speaking: waveform reflects TTS audio amplitude
- The transition from user → processing → speaking must look deliberate, not like a freeze.

**Thinking/processing state — critical**
- The gap between user finishing speech and Ava's first word is the most important moment in the UI.
- Must be visually distinct from: idle, speaking, and offline/error.
- A rotating arc, a breathing dot, or a subtle "thinking…" label are all acceptable.
- This is non-negotiable for MVP — silence without a state reads as a bug.

**Text output**
- Streaming transcript of what Ava says, rendered as it arrives (token by token).
- Markdown supported: bold, italic, inline code.
- Each turn is a distinct block. User turns and Ava turns visually differentiated.
- Auto-scrolls to latest turn; user can scroll up to read history without it jumping back.

---

#### Full scope (post-voice MVP)

**Image rendering**
- When Ava surfaces an image (from research, screen observation, or generated content), it renders inline in the conversation.
- Clicking opens a full-size view.

**Document viewer**
- Inline rendering for: Markdown (formatted), PDF (page view), plain text, CSV (table view).
- Code files open in the code block viewer (see below).
- The Orchestrator or Brain returns a document reference; the UI fetches and renders it.
- "Open externally" button to hand off to the OS default application.

**Code blocks with syntax highlighting**
- Any code in Ava's response renders as a syntax-highlighted block, not inline text.
- Language auto-detected or declared.
- Per-block copy button.
- Line numbers.
- Scrollable for long snippets.

**Tool-use visibility**
- When Ava is doing something in the background mid-response, the UI shows an inline status chip:
  - "Searching the web…"
  - "Running task…"
  - "Reading your drive…"
  - "Calling [Agent Name]…"
- This updates as the Orchestrator progresses. Chips fade when the step completes.
- Source: Orchestrator milestone events from the Event Bus, filtered to the current conversation turn.

**Context / memory indicator**
- A subtle, non-intrusive indicator of what Ava currently "knows" in this session.
- On hover or click: expands to show the memory records injected at session start.
- Examples: "Your name is John", "Working on Ava project", "You prefer dark mode"
- Not editable from here — editing lives in History/Memory page.
- This makes the memory system legible without making it prominent.

**Conversation history scroll**
- All turns in the current session, scrollable upward.
- Ava's turns are markdown-rendered; user turns are plain text.
- Each turn has a timestamp on hover.
- Each Ava turn has a copy button.

**Voice selection**
- Dropdown or quick-access in the top bar.
- Lists available TTS voices.
- Preview button: plays a short sample in that voice.
- Writes to Settings.

**Output copy button**
- Per-turn copy button (appears on hover for each Ava response).
- Global "copy last response" button for quick access.
- Copies plain text (markdown stripped) by default; "copy with markdown" as secondary option.

**Input method toggle**
- Text input field as fallback when voice isn't appropriate (meetings, public spaces).
- Toggled via a keyboard shortcut or a small icon near the mic button.
- Submits on Enter. Shift+Enter for newline.
- Text input events go through the same Event Bus pipeline as voice — no special handling.

---

### 2. Tasks

**Purpose:** See what Ava is currently doing, what she has done, and what failed. The operational view of the Orchestrator and Task Registry.

**Data sources:**
- Task Registry: all tasks, status, name, started_at, completed_at
- Event Bus: `orchestrator_completion`, `orchestrator_milestone` events
- Orchestrator: live log stream per task

---

#### MVP (read-only)

- Task list with status badges: **running** (spinner), **finished** (green check), **failed** (red X)
- Task name and start time
- Elapsed time for running tasks, total duration for completed

---

#### Full scope

**Task list**
- Ordered by start time, most recent first.
- Each row:
  - Status badge (running / finished / failed / cancelled)
  - Task name (from Task Registry)
  - Source (user request, cron trigger, or Brain sub-task)
  - Started at timestamp
  - Duration (elapsed for running, total for done)
  - Quick actions: cancel (running), retry (failed), view details
- Running tasks pulse to indicate activity.
- Failed tasks show a brief failure reason inline (from `failure_detail`).

**Live log streaming**
- Clicking a running task opens a detail panel.
- The Orchestrator's internal log streams into this panel in real time.
- Each log line: timestamp, step, result.
- Internal `progress_internal` messages from Brain agents appear here (they are never surfaced to Ava's voice, but they are available in the log).
- Auto-scrolls; user can pause scroll with a "Pause" button.

**Progress indicators**
- For long-running Brain tasks, the milestone stream drives a progress bar.
- Progress bar: 0–100%, labelled with the current milestone summary.
  - e.g., "Found 12 relevant sources. Beginning synthesis." — 60%
- Source: `orchestrator_milestone` events. `progress_pct` field drives the bar.

**Retry and cancel controls**
- **Cancel** (running): sends cancellation signal to Orchestrator. Task moves to "cancelled." Confirmation dialog for tasks > 30 seconds old ("This task has been running for 2 minutes — cancel it?").
- **Retry** (failed): re-submits the original task description to the Orchestrator. Creates a new task entry (new task_id). Links to original via parent reference.

**Task detail drill-in**
- Clicking any task opens a full detail panel (or modal):
  - **Input:** the original user request / trigger that created this task
  - **Output:** the completion summary (or failure detail)
  - **Steps taken:** sequence of Hands calls or Brain agent calls made
  - **Sub-tasks:** if parent task, shows child task statuses
  - **Timeline:** visual timeline of start → steps → end
  - **Raw log:** full streaming log (same as live log, but historical for completed tasks)

**Input/output summary**
- Collapsed by default in the task list row.
- Expanding shows: what was asked (first 200 chars of input) and what was produced (first 200 chars of output).
- "View full" link opens the detail panel.

**Timestamps**
- Started at, completed at, total duration — shown in task list and detail.
- Relative times ("2 minutes ago") for recent, absolute for older.

**Filter and search**
- Filter bar at top: All / Running / Finished / Failed / Cancelled
- Date range picker
- Search field: fuzzy match on task name

**Bulk clear**
- Checkbox per row.
- "Select all finished" and "Select all failed" shortcuts.
- "Clear selected" archives them from the Task Registry. Does not delete from Event Bus history.

---

### 3. Cron / Scheduled Tasks

**Purpose:** Manage scheduled work — things Ava should do automatically on a timer. Connects to the Scheduler (component TBD — see tasks/backlog.md TASK-023).

**Data sources:**
- Scheduler config (new component, not yet built)
- Task Registry: execution history per schedule
- Event Bus: `cron_trigger` events

---

#### MVP

Not needed for voice MVP.

---

#### Full scope

**Schedule list**
- Table view. Each row:
  - Name
  - Schedule summary (human-readable: "Every day at 9:00 AM")
  - Next run (absolute timestamp + relative "in 3 hours")
  - Last run (relative timestamp)
  - Last run status (success / failed / never run)
  - Enable/disable toggle
  - Actions: edit, run now, delete

**Enable/disable toggle**
- Toggle per schedule. Disabled schedules are greyed out and skipped at their trigger time.
- Toggle state persists in Scheduler config.

**Create and edit schedule**
- Modal or slide-in panel.
- Fields:
  - **Name:** what to call this schedule
  - **What should Ava do:** natural language task description (e.g., "Send me a morning briefing with weather, news headlines, and my top 3 calendar events")
  - **Schedule:** two input modes — toggle between:
    - Natural language: "every weekday at 8am", "first Monday of the month at 6pm"
    - Cron expression: classic `0 8 * * 1-5` with live preview of next 5 run times
  - **Natural language → cron:** auto-converts NL input to a cron expression. Shows the cron string below the NL input so the user can verify.
- Save validates the expression before persisting.

**Run history per schedule**
- Expandable section per schedule row.
- Shows last N executions: timestamp, status, duration, link to Task page for that execution.
- Default: last 10. "Show more" loads older.

**Manual trigger**
- "Run now" button per schedule.
- Creates a Task in the Task Registry immediately (same as if the cron had fired).
- Navigates to Tasks page filtered to the resulting task.

---

### 4. Connections / Tools

**Purpose:** What services, APIs, and capabilities Ava has access to. The trust and permissions surface. For an autonomous assistant, users need to see and control what Ava can reach.

**Data sources:**
- Integration registry / config (new component, not yet built)
- Brain MCP server manifests
- Built-in Hands tool registry

---

#### MVP

Not needed for voice MVP.

---

#### Full scope

**Connection list**
- Each integration shown as a card or row:
  - Icon / logo (from manifest or generic fallback)
  - Name and type badge (MCP / API / Built-in)
  - One-line description (from agent manifest `description` field)
  - Status badge (see below)
  - Enable/disable toggle
  - Last used timestamp
  - Quick actions: test, edit, remove

**Status badges**
- **Connected** (green): auth valid, last test passed
- **Expired** (yellow): auth token expired, re-auth needed
- **Error** (red): connection failed on last test
- **Disabled** (grey): user-disabled, not called regardless of status
- **Built-in** (blue outline): native Hands capability (shell, browser, OS), always available

**Auth status and re-auth**
- For OAuth-based integrations: shows token expiry date and a "Re-authenticate" button.
- For API key-based: shows a masked key and a "Rotate key" button.
- For MCP servers: shows URL and last successful connection time.

**Permission scopes**
- Each integration shows what it can do:
  - e.g., "Read and write Google Calendar", "Read-only Google Drive", "Send emails via Gmail"
- Sourced from the agent manifest or OAuth scopes.
- Plain language, not technical scope strings.

**Add new connection flow**
- Step 1: "Paste MCP server URL" input field + "Connect" button.
- Step 2: Ava fetches the manifest from the URL. Shows the agent's name, description, and capabilities (plain language summary of its tools).
- Step 3: "Add to Ava" button. Writes the URL and manifest to the integration registry.
- The MCP URL is all that's needed — no code, no config files (per Brain document design).
- For API-key integrations (future catalog items): guided auth flow with fields for key/secret.

**Test connection button**
- Sends a lightweight ping to the integration (MCP list_tools or equivalent).
- Shows: "✓ Connected — responded in 210ms" or "✗ Error: Connection refused".
- Updates status badge immediately.

**Built-in capabilities**
- Always shown at the top of the list, non-removable, non-disableable:
  - **Shell / PowerShell** — run commands, launch apps
  - **Playwright** — deterministic browser scripts
  - **Browser Agent** — autonomous browser control (AI-driven)
- Each shows a summary of what it does and is used for.

---

### 5. History / Memory

**Purpose:** What Ava remembers. Both conversation history and long-term recalled facts. Two distinct panels.

**Data sources:**
- Memory SQLite database (`data/memory.db`)
- Event Bus / Event history (for conversation reconstruction)
- Session metadata

---

#### MVP

Not needed for voice MVP.

---

#### Full scope

**Two-panel layout:**
- Left: conversation history list
- Right: recalled facts panel
- Both scrollable and searchable independently.

#### Conversation History (left panel)

**Past conversation list**
- Ordered by date, most recent first.
- Each entry:
  - Date and time of session
  - Auto-generated session summary (short, 1–2 sentences, generated by a lightweight LLM call at session end)
  - Session duration
  - Message count
  - Pin/star toggle
- Clicking a session opens the session detail view.

**Session detail view**
- Best available reconstruction of the session:
  - If logging is enabled: full transcript
  - If logging is disabled: timeline of events from Event Bus history (what tasks ran, what events fired, Orchestrator completion summaries)
- Note: per the Memory document, raw transcripts are not stored by default. The detail view reconstructs from available signals.

**Search and filter**
- Full-text search across session summaries (not full transcripts — those aren't stored).
- Filter by: date range, pinned/starred only, sessions with tasks, sessions with errors.

**Pinned / starred sessions**
- Star any session. Pinned sessions appear in a separate "Pinned" section at the top.
- Useful for marking sessions where important decisions were made or context was set.

#### Recalled Facts Panel (right panel)

**What Ava remembers about you.** This is the Memory system's SQLite records, made visible and editable.

**Facts list**
- Each record from `memories` table displayed as a card:
  - **Content:** the fact text (e.g., "User's name is John")
  - **Source badge:** Explicit (user said "remember this") / Conversation (extracted) / Observation
  - **Tags:** preference, personal, project, etc.
  - **Last recalled:** when this fact was last loaded into a session
  - **Recall count:** how many times it's been used
  - **Pin toggle:** pinned records are always loaded at session start, never TTL'd
- Actions per record: Edit, Delete, Pin/Unpin

**Edit a record**
- Inline edit: click the content text → becomes an editable field → save.
- Use case: Ava misextracted "User prefers light mode" when the user actually said dark mode.
- Edit updates the `content` field and re-generates the embedding.

**Delete a record**
- Confirmation dialog: "Delete this memory? This can't be undone."
- Hard delete — removes record and embedding from SQLite.

**Pin a record**
- Sets `pinned = 1` in SQLite.
- Pinned records: always loaded at session start regardless of similarity score, never deleted by TTL.
- Visual indicator: pin icon on the card.

**TTL candidates**
- Records with `recall_count = 0` after 90 days are flagged with a "Review" badge.
- The system does not auto-delete them — it surfaces them here for user review.
- User can: keep (clears the flag), pin, or delete.

**Search**
- Full-text search on record content.
- Filter by: source, tags, pinned only, recall count ("recalled more than N times").

**Export**
- "Export all memories" button.
- Formats: JSON (full record including metadata) or plain text (content only, one per line).
- Does not export embedding vectors (internal implementation detail).

---

### 6. Settings

**Purpose:** Configure Ava's behaviour, voice, preferences, and system access.

**Data sources:**
- Config store (new component, not yet built — see DECISIONS.md)
- API key pool (Gemini key rotation config)
- Memory system TTL settings

---

#### MVP

Voice selection and Gemini API key management may be needed early for voice testing.

---

#### Full scope

Settings are grouped into sections. Each section is a collapsible card or tabbed sub-page.

**Voice**
- Voice model / provider selection (dependent on [OPEN-4] TTS decision)
- Voice selection within provider (dropdown with preview button — plays a 5-second sample)
- Speaking speed: slider (0.5× to 2.0×, default 1.0×)
- Speaking pitch: slider (if provider supports it)

**Wake word**
- Enable/disable toggle for always-on listening
- Wake word selection: "Ava", "Hey Ava", or custom phrase
- Sensitivity slider: how strictly the wake word must match
- Visual indicator showing current wake word detection state

**Persona**
- Ava's name (used in system prompts and UI)
- Personality notes: freeform text injected into the system prompt. Example: "Be concise. Don't hedge. Talk like a trusted colleague."
- These notes are prepended to the system prompt on every session start.

**Notification preferences**
- Which event types trigger voice notifications (Ava speaks them)
- Which types are silent (appear in Notifications feed only)
- Per-priority config:
  - P0: always voice (non-configurable)
  - P1: voice (default on, can disable for specific sources)
  - P2: voice or silent (default: voice for task completions, silent for downloads)
  - P3: silent only (default)

**API key management**
- Gemini key pool: list of configured keys, masked.
- Each key shows: last successful call, current status (healthy / exhausted / error).
- Add / remove keys.
- Key rotation is automatic; this panel is for visibility and management only.
- Future: API keys for other providers (ElevenLabs TTS, Deepgram STT, etc.)

**Theme**
- Light / Dark / System (follows Windows setting)

**Language**
- UI language (English only for now — placeholder for future localisation)
- Ava's response language: "Respond in the language the user speaks" (auto-detect) or fixed language

**Data retention**
- Event Bus history: keep for N days (default: 90). Events older than N days are pruned from SQLite.
- Conversation logs: enable/disable (default: disabled — only summaries are kept)
- Memory record TTL: configure the 90-day review threshold (or disable TTL entirely)

**Danger zone**
- Separated visually (red border section at the bottom).
- **Reset all memories:** deletes all records from the memory SQLite. Confirmation: type "RESET" to confirm.
- **Wipe all data:** deletes memory, event history, task registry, routing memory, all config. Effectively factory reset. Confirmation: type "WIPE" to confirm.
- Both actions are irreversible. No undo.

---

### 7. Notifications / Alerts

**Purpose:** The feed of proactive alerts from Ava — things that happened that the user should know about. Ava surfaces P1–P2 events through voice; this page captures everything for review.

**Data sources:**
- Event Bus: all events that were routed as P1 or P2
- Orchestrator: `orchestrator_completion` events (success and failure)
- Cron: `cron_trigger` events
- State system: `routing_memory_stale` events

---

#### MVP

Not needed for voice MVP. During voice testing, Ava speaks alerts directly.

---

#### Full scope

**Alert feed**
- Ordered by timestamp, newest first.
- Unread alerts appear with a highlighted background; read alerts are dimmed.
- Each alert:
  - Source icon and label (Vision, Orchestrator, Cron, System)
  - Priority badge (P0/P1/P2)
  - Summary text (from event `summary` field)
  - Timestamp (relative: "3 minutes ago", absolute on hover)
  - Read/unread indicator
  - Quick actions: mark as read, dismiss, view related task

**Alert types and sources**

| Type | Source | Example |
|------|--------|---------|
| Task complete | Orchestrator | "Research finished — 3 key findings ready" |
| Task failed | Orchestrator | "Steam failed to launch after 3 attempts" |
| Milestone | Orchestrator | "Research 60% done — found 12 sources" |
| Game event | Senses / Vision | "Baron Nashor has spawned" |
| System notification | OS | "Battery at 15%" |
| Cron fired | Scheduler | "Morning briefing is ready" |
| Routing memory stale | System | "The game you were watching is no longer running" |

**Mark as read**
- Per item: click or tap.
- Bulk: "Mark all as read" button at top.
- Alerts marked as read are moved to a "Past Alerts" section (collapsed by default).

**Dismiss**
- Removes the alert from the feed entirely.
- The underlying Event Bus record is unchanged — dismiss is a UI-only state.

**Source links**
- "Task complete" alerts link to the Task detail page for that task.
- "Cron fired" alerts link to the Schedule's run history.
- Vision events link to a screen snapshot if one was captured (future capability).

**Notification preferences shortcut**
- "Configure notification settings" link at the top of the page → jumps to Settings > Notification preferences.

**Filter**
- All / Unread only
- By source: Orchestrator / Senses / System / Cron
- By priority: P0–P2 filter
- Date range

---

## MVP Build Order

The goal of the MVP is to validate the voice experience. Only build what you need for that.

**Phase 1 — Voice test (build first):**
1. **AVA page — core loop only:** mic button, waveform animation, processing state, text output
2. **Settings — API key management only:** needed to manage the Gemini key pool

**Phase 2 — Operational visibility (build when tasks exist):**
3. **Tasks page — read-only:** status list with badges, basic drill-in. Needed once Brain layer is running.
4. **Notifications page — read feed only:** needed once the system starts generating events worth reviewing.

**Phase 3 — Full scope (post-validation):**
5. AVA page — full scope (images, documents, code, tool-use chips)
6. Cron page (needs Scheduler component — see TASK-023)
7. Connections page (needs integration registry — see TASK-024)
8. History / Memory page (needs Memory system — Phase TBD in PROJECT_PLAN)
9. Settings — full scope

**The one non-obvious requirement for MVP:** the **thinking/processing animation**. The gap between the user finishing speaking and Ava starting to respond must have a visual state. Without it, silence reads as a bug even when it isn't. This is more important than any second page.

---

## State the UI Reads From

| Page | Primary Data Source | Write Operations |
|------|--------------------|--------------
| AVA | State Store, Voice layer text stream, Event Bus (tool-use chips), Memory | None |
| Tasks | Task Registry, Event Bus (milestone/completion events), Orchestrator log stream | Cancel, retry |
| Cron | Scheduler config (TBD) | Create, edit, enable/disable, trigger |
| Connections | Integration registry (TBD), Brain MCP manifests | Add, enable/disable, remove |
| History | Memory SQLite, Event Bus history | Edit memory, delete memory, pin |
| Settings | Config store (TBD), API key pool | All settings |
| Notifications | Event Bus (P1–P2 events), Orchestrator events | Mark read, dismiss |

The UI should be a **read-mostly view of backend state**. Write operations are narrow and intentional.

---

## Open Questions

- **[OPEN-6] UI Technology** — See DECISIONS.md. Electron vs PyQt6 vs other. Must be settled before any UI code is written.
- **Log streaming transport** — How does the Orchestrator's internal log reach the UI in real time? Options: WebSocket push, polling, shared file tail. Depends on [OPEN-6].
- **Conversation logging** — The Memory document says raw transcripts are not stored. If the user wants to review exactly what was said in a session, what's available? Decision needed on what Session logs store.
- **Screen snapshot storage** — Vision events reference screen regions. Do we store snapshots? Where? How long? Relevant to Notifications page (linking to visual context for game events).
