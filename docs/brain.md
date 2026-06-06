# Ava — Brain

> Last updated: Session 6, 2026-06-04.

---

## Role

Brain is the intelligence layer. It handles work that requires reasoning, research, planning, or any task beyond fast local execution. Brain is not a single model or agent — it is a slot. Whatever MCP server the user points Ava at becomes the Brain.

Ava is the voice, personality, attention, and routing layer. Brain is whatever is plugged in underneath.

**What Brain owns:**
- Receiving delegated tasks from the Orchestrator
- Executing those tasks via external agents
- Returning results to the Orchestrator

**What Brain does not own:**
- Deciding when to delegate (Intent Router)
- Speaking to the user (Voice layer)
- Publishing completion events (Orchestrator)
- Fast local execution — app launching, browser control (Hands)

---

## The Protocol

MCP is the only integration surface. Any agent that exposes itself as an MCP server can connect to Ava. There is no custom protocol, no special SDK, no Ava-specific integration work required on the agent side.

MCP is request-response — Brain agents do not push to the Event Bus directly. The Orchestrator makes the tool call, receives the response, and converts it into an Event Bus event. Brain agents have no knowledge of the Event Bus. They only need to be reachable via MCP and return a result.

---

## Long-Running Tasks

For tasks that run for minutes or hours, a simple request-response over MCP is not sufficient. Holding a connection open for several hours is unreliable — a stream drop loses the result and neither side knows where the agent got to.

Long-running Brain agents use a **streaming + checkpoint pattern**. Two mechanisms work together:

- **Streaming** delivers progress throughout the task. The Orchestrator receives a live stream of messages from the agent rather than waiting for a single final response.
- **Checkpointing** ensures that if the stream drops, the Orchestrator can reconnect and resume from the last known state rather than restarting from the beginning.

### Required MCP Tools

Every long-running Brain agent must expose two MCP tools:

**`run(task, task_id, user_context)`**
Starts the task. Returns a streaming response. The `task_id` is passed in so the agent can use it as its checkpoint key.

**`resume(job_id)`**
Resumes from the last checkpoint. Called by the Orchestrator after a stream drop and successful reconnect. Returns a streaming response from the last saved state.

The agent owns checkpointing. It saves its state at meaningful milestones — the Orchestrator does not dictate when or how. The only requirement is that `resume(job_id)` picks up from where `run` left off.

### Stream Message Types

The stream carries three types of messages. The agent decides what constitutes a milestone — not every internal step qualifies.

| Type | Description | Orchestrator action |
|------|-------------|---------------------|
| `progress_milestone` | Meaningful progress the user would care about | Publish to Event Bus as P3 event |
| `progress_internal` | Internal steps, debugging detail | Log only, never reaches Event Bus |
| `result` | Final output — task complete | Publish `orchestrator_completion` to Event Bus |

```json
{
  "type": "progress_milestone",
  "job_id": "task_abc123",
  "summary": "Found 12 relevant sources. Beginning synthesis.",
  "progress_pct": 60,
  "checkpoint_saved": true
}
```

```json
{
  "type": "result",
  "job_id": "task_abc123",
  "output": "...",
  "summary": "Research complete. 3 key findings attached."
}
```

Milestone events surface to the user via the normal Event Bus pipeline — Ava can say "the research is about 60% done, found 12 sources so far." Internal progress events never leave the Orchestrator's log.

---

## Agent Manifest

Each connected agent declares a manifest so the Orchestrator knows what it does and when to reach for it.

```json
{
  "name": "Research Agent",
  "description": "Handles deep research tasks. Returns summaries, sources, and structured findings.",
  "triggers": ["research", "find out", "look into", "investigate"],
  "async": true,
  "average_duration_seconds": 7200,
  "streaming": true,
  "supports_resume": true
}
```

`async` tells the Orchestrator to use ACKNOWLEDGE_AND_WORK. `average_duration_seconds` gives it a baseline for setting user expectations. `streaming` and `supports_resume` tell the Orchestrator which connection pattern to use.

---

## What Agents Receive

When the Orchestrator delegates a task to a Brain agent, it includes a condensed memory summary in the task context. Agents do not need their own memory system — relevant user context arrives with each task.

```json
{
  "task": "Research the latest developments in voice AI latency optimisation",
  "user_context": {
    "name": "John",
    "project": "Ava — AI companion",
    "preferences": "Technical depth preferred. Return structured findings."
  },
  "task_id": "task_abc123"
}
```

---

## Connecting an Agent

Two steps in the Ava interface:

1. **Add MCP server URL** — the agent's MCP endpoint.
2. **Confirm manifest** — Ava reads the agent's declared tools and displays a plain-language summary of what it can do.

That is the entire setup. No code, no configuration files, no Ava-specific changes required on the agent side beyond standard MCP compliance.

---

## User Types

### Developers
Connect their own MCP servers directly. Full control over what the agent does, what tools it exposes, and how results are returned. Ava is the voice interface sitting in front of whatever they build.

### Normal Users
Connect pre-packaged agents from a catalog in the interface. One tap to enable. Ava handles everything else.

Both user types use identical plumbing underneath. The catalog is a UX layer, not a different integration path.

---

## What Ava Provides to Any Connected Agent

Every agent inherits the following by connecting to Ava:

| Capability | What It Means |
|-----------|---------------|
| Voice interface | User talks, Ava transcribes and delegates — agent never needs its own input layer |
| Attention system | Results are surfaced at the right moment, not dumped immediately |
| User memory context | Condensed user context arrives with every task |
| Hands access | Agents can request local execution via the Orchestrator |

---

## Current State vs Future

**Now:** Users connect their own Brain. Ava is the interface. Whatever MCP server the user connects is the intelligence.

**Later:** A natively integrated Brain built for Ava — handles the full range of everyday tasks without setup. The MCP integration layer is identical. The native Brain is just another MCP server, built first-party.
