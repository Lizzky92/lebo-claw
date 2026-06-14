from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from task_state import TaskState


class PlannerActionType(str, Enum):
    DISPATCH_SKILL = "DISPATCH_SKILL"
    DISPATCH_TOOL = "DISPATCH_TOOL"
    ASK_HUMAN_CONFIRMATION = "ASK_HUMAN_CONFIRMATION"
    SEND_HUMAN_RESPONSE = "SEND_HUMAN_RESPONSE"
    RESUME_TASK = "RESUME_TASK"
    ASK_USER_FOR_INPUT = "ASK_USER_FOR_INPUT"
    MARK_PARTIAL_SUCCESS = "MARK_PARTIAL_SUCCESS"
    MARK_COMPLETED = "MARK_COMPLETED"
    MARK_FAILED = "MARK_FAILED"
    MARK_CANCELLED = "MARK_CANCELLED"
    MARK_SUPERSEDED = "MARK_SUPERSEDED"


@dataclass
class PlannerAction:
    action_type: PlannerActionType
    reason: str
    task_id: str
    skill_name: str | None = None
    tool_name: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    user_message: str | None = None
    next_state: TaskState | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_type": self.action_type.value,
            "reason": self.reason,
            "task_id": self.task_id,
            "skill_name": self.skill_name,
            "tool_name": self.tool_name,
            "params": self.params,
            "user_message": self.user_message,
            "next_state": self.next_state.value if self.next_state else None,
        }
