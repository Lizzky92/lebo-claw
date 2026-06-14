from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from threading import RLock
from typing import Any

from intent_parser import mask_meeting_code
from task_state import TaskState, assert_transition_allowed


@dataclass
class TaskRecord:
    task_id: str
    session_id: str
    user_text: str
    intent: str | None
    skill_name: str | None
    state: TaskState
    params: dict[str, Any] = field(default_factory=dict)
    masked_params: dict[str, Any] = field(default_factory=dict)
    current_observation: dict[str, Any] | None = None
    last_error: dict[str, Any] | None = None
    last_result: dict[str, Any] | None = None
    retry_count_by_error: dict[str, int] = field(default_factory=dict)
    resume_point: str | None = None
    previous_safe_checkpoint: str | None = None
    confirmation_mode: str | None = None
    human_confirmation_required: bool = False
    human_confirmation_deadline_at: float | None = None
    waiting_input_schema: dict[str, Any] | None = None
    superseded_by_task_id: str | None = None
    partial_success_reason: str | None = None
    created_at: float = 0
    updated_at: float = 0

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["state"] = self.state.value
        payload["status"] = self.state.value
        payload["user_input"] = self.user_text
        return payload


class TaskStore:
    def __init__(self) -> None:
        self._records: dict[str, TaskRecord] = {}
        self._lock = RLock()

    def create(self, user_text: str, *, session_id: str = "default-session") -> TaskRecord:
        now = time.time()
        record = TaskRecord(
            task_id=f"task-{uuid.uuid4().hex[:8]}",
            session_id=session_id,
            user_text=user_text,
            intent=None,
            skill_name=None,
            state=TaskState.TASK_CREATED,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._records[record.task_id] = record
        return record

    def get(self, task_id: str) -> TaskRecord | None:
        with self._lock:
            return self._records.get(task_id)

    def transition(self, task_id: str, to_state: TaskState, **updates: Any) -> TaskRecord | None:
        with self._lock:
            record = self._records.get(task_id)
            if record is None:
                return None
            assert_transition_allowed(record.state, to_state)
            record.state = to_state
            record.updated_at = time.time()
            for key, value in updates.items():
                if hasattr(record, key):
                    setattr(record, key, value)
            return record

    def increment_retry(self, task_id: str, error_code: str) -> int:
        with self._lock:
            record = self._records[task_id]
            next_count = int(record.retry_count_by_error.get(error_code, 0)) + 1
            record.retry_count_by_error[error_code] = next_count
            record.updated_at = time.time()
            return next_count


def mask_params(params: dict[str, Any]) -> dict[str, Any]:
    masked = dict(params or {})
    if masked.get("meeting_code"):
        masked["meeting_code"] = mask_meeting_code(str(masked["meeting_code"]))
    return masked
