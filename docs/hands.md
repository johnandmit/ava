# Ava — Hands

> Last updated: Session 6, 2026-06-04.

---

## Role

Hands is the local execution layer. It performs actions on the computer — launching apps, running browser scripts, executing system commands, and running multi-step workflows.

Hands is a set of tools. It is not an MCP server and does not run as a standalone service. Its tools are called directly by the Orchestrator (for async tasks) or by the Voice layer (for fast sync tasks). Completion events are published by the caller after the tool returns — not by Hands itself.

Hands is never triggered by the user directly. The user talks to Ava. Ava decides. The Orchestrator or Voice layer calls Hands. Hands acts.

**What Hands is not responsible for:**
- Deciding when to act (Intent Router)
- Deciding what to say about an action (Voice layer)
- Publishing completion events (Orchestrator)
- Research, reasoning, or multi-step planning (Brain)
- Mouse movement or keyboard simulation — **removed permanently.** Kernel-level anti-cheat (Vanguard, EAC, BattlEye) flags synthetic input. This is not a tradeoff — it is a hard exclusion.

---

## Execution Hierarchy

Every action Hands takes follows this priority order. The highest applicable tier is always used first.

```
1. Shell / CLI / PowerShell     — fastest, most reliable, always first
2. Playwright (deterministic)   — scripted browser automation for known flows
3. Browser Use (autonomous)     — AI-driven browser fallback for unknown flows
```

If a task cannot be completed within this hierarchy, Ava tells the user rather than attempting any other method.

---

## Tools

### run_command

Executes a shell or PowerShell command directly.

**Use for:** launching apps, opening URLs, file operations, system settings, anything expressible as a command.

**Examples:**
- Launch Steam → `start steam://`
- Open a URL → `start https://twitch.tv`
- Check running processes → `PowerShell Get-Process`

**Speed:** ~50–150ms.
**Timeout:** 30 seconds per command. Most complete in under 1 second; 30 seconds covers slow process launches.

---

### run_playwright

Executes a deterministic, pre-scripted browser automation flow.

**Use for:** known, repeatable browser tasks where the steps are fixed — navigating to a page, clicking a specific element, filling a form.

**Not for:** unknown pages, sites that change frequently, or tasks requiring judgment. Those go to Browser Use.

**Speed:** ~100–500ms for simple flows.
**Timeout:** 60 seconds per step.

---

### run_browser_agent

The existing Browser Use + Gemini Flash autonomous browser agent.

**Use for:** any browser task not covered by a deterministic Playwright script, or when a Playwright script fails. The agent sees the page, decides what to do, acts, and confirms.

This is the fallback, not the default. It is slower and should only be reached when the tiers above cannot handle the task.

**Timeout:** 120 seconds.

---

## Retry Logic

3 retries per step across all tiers. Backoff: 1s / 3s / 9s.

**On final failure:**
- Fall back to the next tier in the hierarchy.
- If all tiers fail: the Orchestrator publishes a failed completion event, files a bug report, and tells the user directly what was attempted and what failed.
- If the user specified a fallback behaviour ("if this fails, just skip it"), execute it.

---

## Workflows

A workflow is a named, multi-step sequence of Hands actions. Workflow definitions are stored as JSON configs and loaded at execution time. The interface (workflow management page) reads and writes these configs directly.

### State Checks

Workflows are not blind scripts. Before executing any step, Hands checks whether that step is necessary. Pre-filled templates cover known applications:

```json
{
  "check_types": {
    "process": {
      "method": "psutil.process_iter()",
      "match_on": "name or exe path",
      "examples": ["Steam.exe", "obs64.exe", "cs2.exe"]
    },
    "window_title": {
      "method": "win32gui.GetWindowText(win32gui.GetForegroundWindow())",
      "match_on": "substring of window title",
      "examples": ["League of Legends", "CS2"]
    },
    "url": {
      "method": "run_playwright: get current tab URL",
      "match_on": "URL contains substring",
      "examples": ["twitch.tv/dashboard", "youtube.com/watch"]
    }
  }
}
```

For unknown applications or cases the templates don't cover: fall back to Orchestrator reasoning to determine the appropriate check. Templates will expand with real usage.

### Execution Logic

```
For each step in workflow:
    Select appropriate check type from template
    Check current state (is app already open? is tab already loaded?)
    If already done → skip
    If not done → execute (starting at tier 1)
    If execution fails → retry (up to 3 times)
    If retries exhausted → fall back to next tier
    If all tiers fail → abort step, report failure
```

### Example — "I'm about to stream CS:GO"

```
1. Check: Steam.exe running?          → if not, run_command: start steam://
2. Check: cs2.exe running?            → if not, run_command: start steam://rungameid/730
3. Check: twitch.tv/dashboard in tabs → if not, run_playwright: open twitch.tv/dashboard
4. Check: obs64.exe running?          → if not, run_command: start OBS
```

---

## Timeouts

| Tier | Timeout per step | Overall workflow cap |
|------|-----------------|---------------------|
| run_command | 30 seconds | 5 minutes |
| run_playwright | 60 seconds | 5 minutes |
| run_browser_agent | 120 seconds | 5 minutes |

On step timeout: kill the step, retry from that step (not from the beginning), up to 3 times.

---

## Concurrency

Sequential by default. If a second workflow is triggered while one is running, the user is notified that it is queued. The user can terminate the running workflow and start the queued one. Cron schedules are dynamic: one-time or repeating, adjustable at any time.

---

## Platform

Windows only.
