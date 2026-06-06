# Ava — Senses

> Last updated: Session 6, 2026-06-04.

---

## Role

Senses is the unified perception layer. It covers everything Ava can observe about the world — screen, audio, text, and system state. Senses has no direct interaction with the user. It does not speak. It does not decide. Its only output is events and state published downstream.

**Three principles govern Senses:**
1. **Observe, don't interrupt.** Raw perception never reaches the user directly. Everything goes through the Event Bus and Intent Router first.
2. **Cost follows relevance.** Expensive model calls are gated behind cheap pre-filters.
3. **Everything becomes text.** All modalities ultimately produce text. This keeps the downstream pipeline modality-agnostic.

**What Senses does not own:**
- Priority assignment — Senses publishes a confidence score only. The `priority` field on all Senses events is always empty. The Intent Router assigns priority from scratch.
- `user_speaking` state — this is written by the Voice layer, not Senses.
- Routing or filtering decisions — those belong to the Intent Router.

---

## Operating Modes

Senses runs in one of two modes. The distinction is simple: is a Live video session open or not.

### Passive Mode
Default state. Low frequency, low cost. Screen sampled periodically, audio transcribed offline, system state polled continuously.

- Screen sampled at ~0.2 Hz (one frame every 5 seconds)
- Two-stage pixel diff pre-filter discards most frames before any model call
- Vision analysis via Gemini 2.5 Flash-Lite (non-live, regular API)
- System audio transcribed via local Whisper
- **Cost: negligible.**

### Active Mode
A Gemini Live video session is open, processing the screen feed continuously. Triggered by explicit user request ("watch this," "coach me") or a cron task. Not automatic.

- Gemini 2.5 Flash Live session receives continuous DXcam screen frames
- Task-specific system prompt injected from Routing Memory context
- Model outputs text observations to Event Bus when it detects relevant events
- System audio received natively by the Live session — no separate transcription needed
- **Cost: ~$0.28/hr during Active Mode.**

Active Mode ends when the user ends it, the triggering cron task completes, or the Routing Memory flag is cleared. The video session closes. Passive Mode resumes automatically.

Content with continuous motion (video playback, fast-paced games) is routed to Active Mode — the passive pixel diff pipeline is for static-with-changes screens only.

> **Note:** The Active Mode video session is a perception source only. It has no TTS and holds no conversation state. See `docs/voice.md` for how Active Mode observations flow through to the user.

---

## Screen Vision (Eyes)

### Capture

**Library: DXcam** (DXGI Desktop Duplication API)

Standard screenshot methods fail for GPU-rendered content — games and hardware-accelerated apps return black frames. DXcam taps into the GPU pipeline via DXGI Desktop Duplication and captures actual rendered frames at up to 240 FPS with low CPU overhead.

| Method | Games | Latency | CPU |
|--------|-------|---------|-----|
| DXcam (DXGI) | ✓ | ~1ms | Low |
| mss (BitBlt) | ✗ | ~30ms | Medium |
| OBS virtual camera | ✓ | ~300ms | High |

### Pixel Diff Pre-Filter (Two-Stage)

Both stages run before any model call.

**Stage 1 — Percentage threshold**

```python
diff = np.abs(frame_gray.astype(int) - last_frame_gray.astype(int))
changed_pixels = np.sum(diff > 15)       # per-pixel sensitivity threshold
change_pct = changed_pixels / total_pixels

if change_pct < 0.02:    # below 2% → discard (no meaningful change)
    return
if change_pct > 0.60:    # above 60% → scene transition, not an in-scene event
    publish_scene_change_event()
    return
# Between 2% and 60% → proceed to Stage 2
```

Starting values: lower bound 2%, upper bound 60%, per-pixel sensitivity 15. All configurable.

The 60% upper bound prevents animated loading screens, video playback, and full-screen transitions from flooding the task-specific vision pipeline. These are logged as `scene_change` events and handled separately.

**Stage 2 — Spatial attention**

When Stage 1 passes, compute where on screen the change occurred. This drives what the vision model sees — not always the full screen.

Three cases:
- **Concentrated change (one region):** Crop the changed bounding box plus ~40% context padding. Higher signal-to-noise ratio, lower token cost.
- **Multiple scattered hotspots:** Send the largest region, or treat as a full-screen change event.
- **Diffuse change (whole screen):** Skip task-specific analysis. Publish `scene_change` event.

The vision model can request a full-screen frame by returning `needs_context: true`. The next call includes a full frame.

### Vision Pipeline (Passive)

```
DXcam frame
     ↓
Stage 1: percentage threshold
     ↓ (2%–60% change)
Stage 2: spatial attention — compute changed region
     ↓
Crop + context padding
     ↓
Gemini 2.5 Flash-Lite (non-live API call)
  prompt: task-specific from Routing Memory
  e.g. "Has anything relevant to [task] happened? Confidence 0–100."
     ↓
Confidence ≥ 40?  →  Publish event to Event Bus
Confidence < 40?  →  Discard
```

### Vision Pipeline (Active)

```
DXcam frames (continuous stream)
     ↓
Gemini 2.5 Flash Live session
  video feed + task system prompt
     ↓
Model outputs text when event detected
     ↓
Structured event published to Event Bus
```

### Confidence Threshold

Hard cutoff at 40 (range 0–100). Events below 40 are discarded before reaching the Event Bus. Configurable.

---

## Audio (Ears)

### System Audio

Captures audio playing on the device — game sounds, video audio, meeting output, notification sounds.

- **Library:** sounddevice
- **Passive Mode:** transcription via local Whisper (offline, no cost)
- **Active Mode:** Gemini Live receives the audio stream natively alongside the video feed — no separate transcription step
- **Output:** transcribed text delta → Event Bus

System audio is separate from the microphone. The microphone is user voice and is handled by the Voice layer, not Senses.

---

## OCR (Reading)

Full-screen text extraction. Not a queue event — a persistent state record.

- **Library:** pytesseract or PaddleOCR
- **Trigger:** tied to pixel diff Stage 1 — only runs when the screen has changed
- **Output:** updates a single persistent record in the Event Bus (not a new queued event)

```json
{
  "type": "screen_text_state",
  "id": "ocr_persistent",
  "source": "senses.ocr",
  "content": "full text content of screen at this moment",
  "timestamp": 1234567890,
  "state": "current"
}
```

This record is updated in place on every OCR trigger. It is never queued as a new event. The Intent Router reads it as current state when a routing decision requires screen text awareness — it does not route on OCR changes.

**Why OCR separately from vision:** Vision models can miss or misread small UI text — error messages, HUD numbers, status indicators. OCR is deterministic and precise for text. Running both in parallel means Ava catches things either alone might miss.

---

## System State (Peripheral Awareness)

Runs on a separate thread. Reads directly from system APIs. Output goes to the State Store (current facts) or Event Bus (discrete events).

| Signal | Method | Output |
|--------|--------|--------|
| Active window | `win32gui.GetForegroundWindow()` | State Store |
| Running processes | `psutil.process_iter()` | State Store |
| System notifications | WinRT `ToastNotificationManager` | Event Bus |
| User idle/AFK | Input monitoring via pynput | State Store |

System notifications are discrete events and go to the Event Bus with their own priority assessment (applied by Intent Router, not Senses).

---

## Output Schema

All Senses events published to the Event Bus carry an **empty priority field**. Senses is a signal classifier — it publishes confidence, not priority. The Intent Router assigns priority.

```json
{
  "type": "screen_observation",
  "source": "senses.vision",
  "modality": "vision",
  "priority": "",
  "summary": "Boss enemy spawned bottom lane",
  "confidence": 87,
  "trigger_task": "watching_game",
  "region": { "x": 120, "y": 340, "w": 200, "h": 150 },
  "timestamp": 1234567890,
  "state": "pending"
}
```

```json
{
  "type": "audio_transcription",
  "source": "senses.audio",
  "modality": "audio",
  "priority": "",
  "summary": "Game announcer: Baron Nashor has spawned",
  "confidence": 95,
  "timestamp": 1234567891,
  "state": "pending"
}
```

---

## Model Stack

| Role | Model | Mode |
|------|-------|------|
| Passive vision analysis | Gemini 2.5 Flash-Lite | Non-live API call |
| Active video monitoring | Gemini 2.5 Flash Live | Live session with video feed |
| Audio transcription | Whisper (local) | Passive Mode |
| Audio + vision | Gemini 2.5 Flash Live | Active Mode (unified multimodal) |

---

## Platform

Windows only.
