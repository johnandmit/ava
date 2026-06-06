# Contributing

> How Claude instances should work on this project. This is the operating manual.

---

## Session Protocol

Every Claude session working on Ava should follow this protocol:

### Start of Session

1. **Read `README.md`** — reorient to the project
2. **Read `tasks/in-progress.md`** — understand active work
3. **Read `tasks/backlog.md`** — understand what's next
4. **Check `DECISIONS.md`** — do not re-litigate settled decisions
5. **Pick up an in-progress task OR pull the next backlog item**
6. **If pulling from backlog:** move it to `in-progress.md` and note the date + what you plan to do

### During Work

- **One task at a time.** Don't start a new task while another is in progress.
- **Update files as you go.** Don't leave future Claude instances guessing about state.
- **Document decisions immediately.** If you make an architectural decision, add it to `DECISIONS.md` before the session ends.
- **If you get blocked:** document the blocker in `in-progress.md` and note what information is needed to unblock.
- **Leave breadcrumbs.** Future Claude instances have no memory of this session. Write notes as if explaining to someone who was not here.

### End of Session

1. Move completed tasks from `in-progress.md` to `completed.md`
2. Update `PROJECT_PLAN.md` — check off completed milestones
3. Update `tasks/backlog.md` — add any newly discovered work
4. Update `DECISIONS.md` — add any decisions made
5. Leave a "session summary" comment at the top of `in-progress.md` describing what happened

---

## File Ownership

| File | When to Update |
|------|---------------|
| `README.md` | Only if project structure changes |
| `PRODUCT_VISION.md` | Only if product direction changes (rare) |
| `ARCHITECTURE.md` | When architecture changes or is clarified |
| `PROJECT_PLAN.md` | Each session — check off completed items |
| `DECISIONS.md` | Whenever a decision is made |
| `tasks/in-progress.md` | Start and end of every session |
| `tasks/backlog.md` | Whenever new work is discovered or priorities shift |
| `tasks/completed.md` | When tasks are done |
| `docs/*.md` | When the relevant component is designed or changed |
| `src/**` | When implementing |

---

## Code Standards

### File Structure

Each `src/` module should have:
```
src/
└── [module]/
    ├── README.md      ← What this module does, how to use it
    ├── index.ts       ← Public API (exports only what other modules need)
    ├── types.ts       ← Types specific to this module
    └── [component].ts ← Implementation files
```

### No Cross-Layer Direct Calls

Layers communicate through the Event Bus only. Example:

```
# WRONG — Brain layer calling Voice layer directly
voice.speak("Research complete")

# RIGHT — Brain layer publishing an event
event_bus.publish({
  source: "brain",
  type: "research_complete",
  priority: "P2",
  payload: { task_id: "123", summary: "..." }
})
# The Intent Router picks this up and decides what to do with it
```

### Types Before Implementation

Always define types before writing implementation code. If a type is undefined or fuzzy, the implementation will be too.

### Tests

- Write unit tests for the Event Bus, State Store, Task Registry, and Intent Router
- Write integration tests for full event flow scenarios
- Document test scenarios in the relevant `docs/*.md` file

---

## Asking Questions

If you're unsure about something, document the question in `tasks/backlog.md` as a question item:

```
## Questions / Open Items
- [ ] Q: Should the State Store persist to disk on every write, or batch writes?
  Context: High-frequency events (game state) could make per-write persistence expensive.
```

Leave the question open. The next session can answer it.

---

## How to Use the Docs Folder

`docs/` contains deep dives on individual components. These are living documents.

- Update them when design decisions change
- Add examples and edge cases as they're discovered
- Use them to onboard future Claude sessions on complex components

---

## Principles Reminder

From README.md — don't forget these:

1. **Deterministic before LLM.** If routing can be logic, it should be logic.
2. **Separate concerns cleanly.** State / Tasks / Routing / History. Never merge these.
3. **Events are replayable.** Pending → Consumed → Archived.
4. **Latency is personality.** How Ava handles time is how she feels.
5. **The user should never feel managed.**
