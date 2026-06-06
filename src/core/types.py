from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Event
# ---------------------------------------------------------------------------

class EventSource(str, Enum):
    USER_TEXT      = "user_text"
    USER_SPEECH    = "user_speech"
    TASK_RESULT    = "task_result"
    GAME_EVENT     = "game_event"
    RESEARCH       = "research"
    CRON           = "cron"
    VISION         = "vision"
    SYSTEM         = "system"


class EventPriority(int, Enum):
    P0 = 0  # Emergency — always interrupt
    P1 = 1  # Important + time-sensitive — may interrupt
    P2 = 2  # Useful — queue, drain when idle
    P3 = 3  # Background — queue
    P4 = 4  # Noise — discard


class EventState(str, Enum):
    PENDING  = "pending"
    CONSUMED = "consumed"
    ARCHIVED = "archived"


@dataclass
class Event:
    source:      EventSource
    priority:    EventPriority
    payload:     dict[str, Any]
    id:          str            = field(default_factory=lambda: str(uuid.uuid4()))
    state:       EventState     = EventState.PENDING
    created_at:  datetime       = field(default_factory=datetime.utcnow)
    consumed_at: Optional[datetime] = None
    archived_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

class ExpectedDuration(str, Enum):
    INSTANT  = "instant"   # < 500ms  — answer immediately, no acknowledgment
    QUICK    = "quick"     # 1–3s     — wait silently, then answer
    SHORT    = "short"     # 5–30s    — acknowledge, then work
    MODERATE = "moderate"  # minutes  — acknowledge, then work
    LONG     = "long"      # hours    — acknowledge + set expectation


class UserState(str, Enum):
    SPEAKING = "speaking"
    SILENT   = "silent"
    AFK      = "afk"
    FOCUSED  = "focused"


class AssistantState(str, Enum):
    SPEAKING    = "speaking"
    WAITING     = "waiting"
    CLARIFYING  = "clarifying"


class RouterAction(str, Enum):
    ANSWER_NOW          = "answer_now"           # Respond immediately
    WAIT_FOR_RESULT     = "wait_for_result"      # Wait silently < 300ms, then answer
    ACKNOWLEDGE_AND_WORK = "acknowledge_and_work" # Say something brief, then do the work
    QUEUE               = "queue"                # Hold until user is free
    INTERRUPT           = "interrupt"            # Break whatever is happening
    CLARIFY             = "clarify"              # Ask for more info before proceeding
    ASSUME              = "assume"               # Clarification timed out, use best guess
    DISCARD             = "discard"              # P4 noise — drop it


@dataclass
class RouterInput:
    source:                 EventSource
    priority:               EventPriority
    expected_duration:      ExpectedDuration
    user_state:             UserState
    assistant_state:        AssistantState
    active_task_count:      int  = 0
    awaiting_clarification: bool = False
    event_id:               Optional[str] = None


# ---------------------------------------------------------------------------
# Task
# ---------------------------------------------------------------------------

class TaskStatus(str, Enum):
    RUNNING   = "running"
    COMPLETED = "completed"
    FAILED    = "failed"


@dataclass
class Task:
    task_name:       str
    task_id:         str            = field(default_factory=lambda: str(uuid.uuid4()))
    status:          TaskStatus     = TaskStatus.RUNNING
    started_at:      datetime       = field(default_factory=datetime.utcnow)
    completed_at:    Optional[datetime] = None
    result_event_id: Optional[str]  = None
    error:           Optional[str]  = None


# ---------------------------------------------------------------------------
# Routing Memory
# ---------------------------------------------------------------------------

@dataclass
class RoutingMemoryEntry:
    key:    str
    value:  Any
    set_at: datetime = field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# State Store
# ---------------------------------------------------------------------------

@dataclass
class StateStoreSnapshot:
    data:     dict[str, Any]
    taken_at: datetime = field(default_factory=datetime.utcnow)
