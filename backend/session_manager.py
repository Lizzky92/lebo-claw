from __future__ import annotations

import time
import uuid
from copy import deepcopy
from threading import RLock
from typing import Any


BUSY_TASK_STATUSES = {
    "DISPATCHING_TO_AGENT",
    "RUNNING",
    "WAITING_AGENT_RESULT",
    "WAITING_HUMAN_CONFIRMATION",
    "RESUMING",
    "CANCELLING",
}


class SessionManager:
    """In-memory task store for Phase 1."""

    def __init__(self) -> None:
        self._tasks: dict[str, dict[str, Any]] = {}
        self._lock = RLock()

    def create_task(self, user_input: str) -> dict[str, Any]:
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        now = int(time.time() * 1000)
        task = {
            "task_id": task_id,
            "user_input": user_input,
            "status": "TASK_CREATED",
            "message": "任务已创建",
            "events": [],
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._tasks[task_id] = task
            return deepcopy(task)

    def update_task(
        self,
        task_id: str,
        new_status: str,
        message: str | None = None,
        event: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None

            task["status"] = new_status
            task["updated_at"] = int(time.time() * 1000)
            if message is not None:
                task["message"] = message
            if event is not None:
                task["events"].append(event)
            return deepcopy(task)

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self._lock:
            task = self._tasks.get(task_id)
            return deepcopy(task) if task is not None else None

    def list_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            return [deepcopy(task) for task in self._tasks.values()]

    def get_busy_task(self) -> dict[str, Any] | None:
        with self._lock:
            busy = [
                task
                for task in self._tasks.values()
                if task.get("status") in BUSY_TASK_STATUSES
            ]
            if not busy:
                return None
            busy.sort(key=lambda task: int(task.get("updated_at") or 0), reverse=True)
            return deepcopy(busy[0])

    def list_busy_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            busy = [
                task
                for task in self._tasks.values()
                if task.get("status") in BUSY_TASK_STATUSES
            ]
            busy.sort(key=lambda task: int(task.get("updated_at") or 0), reverse=True)
            return [deepcopy(task) for task in busy]


session_manager = SessionManager()
