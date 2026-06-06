import json
import os
from datetime import datetime
from typing import Optional

from .interfaces import ITaskRegistry
from .types import Task, TaskStatus

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class TaskRegistry(ITaskRegistry):
    """
    Tracks what Ava is currently responsible for.

    Answers: "What am I currently doing?"
    Not history (that's Event History). Not routing config. Just active work.

    When a task completes, its result_event_id links back to the Event Bus
    so the full result can always be retrieved.
    """

    def __init__(self, persist_path: Optional[str] = None):
        os.makedirs(DATA_DIR, exist_ok=True)
        self._path = persist_path or os.path.join(DATA_DIR, "tasks.json")
        self._tasks: dict[str, Task] = {}
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self._path):
            return
        try:
            with open(self._path) as f:
                records = json.load(f)
            for r in records:
                task = Task(
                    task_id=r["task_id"],
                    task_name=r["task_name"],
                    status=TaskStatus(r["status"]),
                    started_at=datetime.fromisoformat(r["started_at"]),
                    completed_at=datetime.fromisoformat(r["completed_at"]) if r.get("completed_at") else None,
                    result_event_id=r.get("result_event_id"),
                    error=r.get("error"),
                )
                self._tasks[task.task_id] = task
        except Exception:
            self._tasks = {}

    def _save(self) -> None:
        records = [
            {
                "task_id":         t.task_id,
                "task_name":       t.task_name,
                "status":          t.status.value,
                "started_at":      t.started_at.isoformat(),
                "completed_at":    t.completed_at.isoformat() if t.completed_at else None,
                "result_event_id": t.result_event_id,
                "error":           t.error,
            }
            for t in self._tasks.values()
        ]
        with open(self._path, "w") as f:
            json.dump(records, f, indent=2)

    def register(self, task_name: str) -> Task:
        task = Task(task_name=task_name)
        self._tasks[task.task_id] = task
        self._save()
        print(f"[TaskRegistry] + {task.task_name}  ({task.task_id[:8]})")
        return task

    def update(self, task_id: str, status: TaskStatus, error: Optional[str] = None) -> None:
        task = self._tasks.get(task_id)
        if task:
            task.status = status
            if error:
                task.error = error
            self._save()

    def complete(self, task_id: str, result_event_id: Optional[str] = None) -> None:
        task = self._tasks.get(task_id)
        if task:
            task.status = TaskStatus.COMPLETED
            task.completed_at = datetime.utcnow()
            task.result_event_id = result_event_id
            self._save()
            print(f"[TaskRegistry] ✓ {task.task_name}")

    def fail(self, task_id: str, error: str) -> None:
        task = self._tasks.get(task_id)
        if task:
            task.status = TaskStatus.FAILED
            task.completed_at = datetime.utcnow()
            task.error = error
            self._save()
            print(f"[TaskRegistry] ✗ {task.task_name} — {error}")

    def get_active(self) -> list[Task]:
        return [t for t in self._tasks.values() if t.status == TaskStatus.RUNNING]

    def get_all(self) -> list[Task]:
        return list(self._tasks.values())

    def get(self, task_id: str) -> Optional[Task]:
        return self._tasks.get(task_id)
