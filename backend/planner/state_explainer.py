from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class StateExplainInput:
    task: Any
    latest_event: dict[str, Any]
    observation: dict[str, Any] | None


@dataclass
class StateExplainOutput:
    title: str
    message: str
    severity: str
    user_options: list[str]


class StateExplainer:
    def explain(self, data: StateExplainInput) -> StateExplainOutput:
        state = _task_get(data.task, "state") or _task_get(data.task, "status")
        event_type = data.latest_event.get("type")
        error = (data.observation or {}).get("error") or data.latest_event.get("error") or {}
        code = error.get("canonical_error_code") or error.get("code")

        if code == "CEF_LIKE_SURFACE_DETECTED":
            return StateExplainOutput(
                title="腾讯会议界面暂时无法被结构化识别",
                message="系统已打开腾讯会议，但当前界面的按钮无法通过 UIA / Win32 读取。请在电脑端手动完成后选择继续、取消或我已完成。",
                severity="warning",
                user_options=["continue", "cancel", "manual_done"],
            )
        if str(state) in {"TaskState.PARTIAL_SUCCESS", "PARTIAL_SUCCESS"}:
            return StateExplainOutput(
                title="任务可能已完成，但未能自动验证",
                message="你已确认手动完成。由于腾讯会议控件不可见，本次记录为 partial_success。",
                severity="warning",
                user_options=["new_task"],
            )
        if event_type == "ask_user_for_input":
            return StateExplainOutput(
                title="需要补充参数",
                message=data.latest_event.get("message") or "请补充必要信息后继续。",
                severity="info",
                user_options=["submit", "cancel"],
            )
        return StateExplainOutput(
            title="任务状态已更新",
            message=data.latest_event.get("message") or "系统已更新任务状态。",
            severity="info",
            user_options=[],
        )


def _task_get(task: Any, key: str) -> Any:
    if isinstance(task, dict):
        return task.get(key)
    return getattr(task, key, None)
