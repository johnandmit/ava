# Ava — Project Overview

> High-level vision, architecture, and design principles for the Ava companion system.
> Last updated: Session 6, 2026-06-04.

---

## What We Are Building

A digital companion that feels like having an extremely capable person with you at all times. Not a chatbot. Not a voice assistant. A companion.

The user should never need to think about apps, browsers, AI models, workflows, tools, or MCP servers. They should only need to think: *"I'll ask Ava."*

The goal is to remove the friction between having a thought and getting something done.

---

## The Core Promise

The core promise is not intelligence.

The core promise is: **you don't have to pay attention to everything anymore.**

Ava pays attention on your behalf. She watches. She remembers. She follows up. She notices things. She handles things. And when something actually matters, she tells you.

---

## The Six Parts

### 1. Voice — The Person
This is who the user knows. The personality, the voice, the relationship, the conversation. Everything Ava says comes through here. When users think of Ava, this is what they are thinking of.

### 2. Senses — Awareness
This is how Ava understands what is happening around her. Unified layer covering Eyes (visual) and Ears (audio). She can observe screens, games, videos, documents, notifications, and system activity. She can hear system audio and ambient sound. The user never talks to Senses directly — it simply keeps Ava aware.

### 3. Hands — Action
This is how Ava interacts with the world. Opening applications, navigating websites, sending messages, changing settings, performing tasks. Hands turns intentions into actions using shell commands, deterministic browser scripts, and autonomous browser agents — in that order of preference.

### 4. Brain — Intelligence
This is where complex work happens. Research, planning, reasoning, long-running projects, specialised agents. Implemented as a set of connected MCP servers that expose external agents. The Brain may work for seconds, hours, or days, streaming progress back through the Orchestrator.

### 5. Attention — Judgment
This is what makes Ava feel useful instead of annoying. The Attention system (Event Bus + Intent Router) decides what matters, what doesn't, when to interrupt, when to stay silent, and when to follow up. Without Attention, Ava becomes a notification machine. With Attention, Ava feels considerate.

### 6. Orchestrator — Execution
This is the async bridge. When Ava decides something needs to happen in the background — a long research task, a multi-step workflow, a Brain agent call — the Orchestrator takes it. It runs the work, manages retries and sub-tasks, and reports back through the Event Bus when done. The Voice layer continues uninterrupted while the Orchestrator works.

---

## Architecture Overview

```
USER VOICE
    │
    │ (bypasses Event Bus — direct, streaming)
    ▼
┌─────────────────────────────────────────────┐
│              VOICE LAYER                    │
│         Gemini 2.5 Flash Live               │
│   voice in → reasoning → voice out (TTS)   │
└─────────────────────────────────────────────┘
    ▲                              │
    │ context injection            │ ACKNOWLEDGE_AND_WORK
    │ (send_realtime_input)        ▼
┌──────────────────┐    ┌─────────────────────┐
│  INTENT ROUTER   │    │    ORCHESTRATOR      │
│  decides what    │    │  runs async tasks    │
│  reaches the LLM │    │  calls Hands + Brain │
│  and when        │    │  publishes results   │
└──────────────────┘    └─────────────────────┘
    ▲                              │
    │                              │ completion events
┌─────────────────────────────────────────────┐
│               EVENT BUS                     │
│   all external inputs arrive here first    │
└─────────────────────────────────────────────┘
    ▲
    │
┌─────────────────────────────────────────────┐
│            SENSES LAYER                     │
│   screen, system audio, OCR, notifications │
└─────────────────────────────────────────────┘
```

---

## Operating Modes

### Standard Mode
User talks, Ava responds. Background Senses runs passively. Events surface through the Intent Router at appropriate moments. Ava's personality and memory drive responses.

### Active Mode
Triggered when the user asks Ava to actively watch something ("coach me", "commentate on this video"). A dedicated Gemini Live session opens with a screen video feed. It outputs text observations to the Event Bus — the Intent Router filters and injects them into the Voice session at appropriate moments. The Voice session never terminates. The user still hears Ava's voice. The mode switch is invisible. Ends when the user ends the session.

---

## Model Stack

| Role | Model |
|------|-------|
| Voice layer (conversation + TTS) | Gemini 2.5 Flash Live |
| Senses — passive vision | Gemini 2.5 Flash-Lite |
| Senses — Active Mode video | Gemini 2.5 Flash Live |
| TTS | Gemini 2.5 Flash native |
| Orchestrator — simple tasks | Gemini 2.5 Flash |
| Orchestrator — complex tasks | Gemini 2.5 Pro |
| Brain | MCP servers → external agents |
| Memory embeddings | Gemini text-embedding-004 |

---

## Key Design Principles

**Confidence over rules.** Routing and escalation decisions are signal-weighted, not deterministic hard rules. The system reasons about probability and relevance rather than firing on fixed triggers.

**The LLM should spend its budget on what to say, not whether to talk.** The Intent Router handles flow control so the model focuses entirely on response quality.

**One voice identity.** Regardless of which model is doing the reasoning or perception, the user always hears Ava. Voice consistency is non-negotiable.

**User remains the decision-maker.** Ava surfaces information and recommendations. She does not act autonomously on high-stakes decisions.

**Separation of concerns.** Senses produces events. The Event Bus stores and distributes them. The Intent Router filters and times them. The Orchestrator executes background work. The Voice layer speaks. No layer does another's job.

---

## Platform

Windows only.

---

## Related Documents

| Document | Location |
|----------|----------|
| Voice Layer spec | `docs/voice.md` |
| Senses spec | `docs/senses.md` |
| Event Bus spec | `docs/event-bus-design.md` |
| Hands spec | `docs/hands.md` |
| Intent Router spec | `docs/intent-router-design.md` |
| Brain spec | `docs/brain.md` |
| Orchestrator spec | `docs/orchestrator.md` |
| Memory spec | `docs/memory.md` |
| UI spec | `docs/ui.md` |
| Architecture (technical) | `ARCHITECTURE.md` |
| Product vision | `PRODUCT_VISION.md` |
| Project plan | `PROJECT_PLAN.md` |
