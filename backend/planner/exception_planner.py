from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from task_state import TaskState

from .actions import PlannerAction, PlannerActionType
from .recovery_policy import can_auto_recover


@dataclass
class ExceptionPlannerInput:
    task: Any
    error_code: str
    observation: dict[str, Any] | None
    retry_count: int
    user_context: dict[str, Any] = field(default_factory=dict)


class ExceptionPlanner:
    def plan(self, planner_input: ExceptionPlannerInput) -> PlannerAction:
        task_id = _task_get(planner_input.task, "task_id") or ""
        code = (planner_input.error_code or "").upper()

        if code in {"MISSING_MEETING_CODE", "INVALID_MEETING_CODE"}:
            return PlannerAction(
                PlannerActionType.ASK_USER_FOR_INPUT,
                reason=code,
                task_id=task_id,
                user_message="请补充有效的腾讯会议会议码" if code == "MISSING_MEETING_CODE" else "会议码无效，请重新输入",
                next_state=TaskState.WAITING_USER_INPUT,
                params=meeting_code_input_schema(),
            )

        if code == "DISPLAY_NAME_INPUT_REQUIRED":
            return PlannerAction(
                PlannerActionType.ASK_USER_FOR_INPUT,
                reason=code,
                task_id=task_id,
                user_message="请提供参会显示名；不要输入手机号、账号、密码或验证码",
                next_state=TaskState.WAITING_USER_INPUT,
                params={
                    "field": "display_name",
                    "label": "显示名",
                    "placeholder": "请输入参会显示名",
                    "type": "text",
                    "min_length": 1,
                    "max_length": 32,
                    "required": True,
                },
            )

        if code in {
            "LOGIN_REQUIRED",
            "PERMISSION_REQUIRED",
            "MEETING_PASSWORD_REQUIRED",
            "PRE_MEETING_SETTING_UNRESOLVED",
            "URL_SCHEME_NOT_EFFECTIVE",
            "HUMAN_CONFIRMATION_REQUIRED",
            "CIRCUIT_BREAKER",
        }:
            return PlannerAction(
                PlannerActionType.ASK_HUMAN_CONFIRMATION,
                reason=code,
                task_id=task_id,
                user_message=_human_message_for(code),
                next_state=TaskState.WAITING_HUMAN_CONFIRMATION,
                params={"mode": "manual_completion_required" if code in {"CEF_LIKE_SURFACE_DETECTED", "URL_SCHEME_NOT_EFFECTIVE", "CIRCUIT_BREAKER"} else "human_confirmation_required"},
            )

        if code == "CEF_LIKE_SURFACE_DETECTED" and can_auto_recover(code, planner_input.retry_count):
            return PlannerAction(
                PlannerActionType.DISPATCH_TOOL,
                reason=code,
                task_id=task_id,
                tool_name="desktop_print_control_identifiers",
                params={"window_title": "腾讯会议"},
                next_state=TaskState.RETRYING,
            )

        if code == "WINDOW_HANDLE_INVALID" and can_auto_recover(code, planner_input.retry_count):
            return PlannerAction(
                PlannerActionType.DISPATCH_TOOL,
                reason=code,
                task_id=task_id,
                tool_name="desktop_list_windows",
                params={"title_keyword": "腾讯会议"},
                next_state=TaskState.RETRYING,
            )

        if code == "DESKTOP_LIST_WINDOWS_TIMEOUT" and can_auto_recover(code, planner_input.retry_count):
            return PlannerAction(
                PlannerActionType.DISPATCH_TOOL,
                reason=code,
                task_id=task_id,
                tool_name="system_wait",
                params={"duration_ms": 1000},
                next_state=TaskState.RETRYING,
            )

        if code == "ELEMENT_NOT_FOUND" and can_auto_recover(code, planner_input.retry_count):
            return PlannerAction(
                PlannerActionType.DISPATCH_TOOL,
                reason=code,
                task_id=task_id,
                tool_name="desktop_snapshot",
                params={"window_title": "腾讯会议", "include_screenshot": True},
                next_state=TaskState.RETRYING,
            )

        if code == "ELEMENT_NOT_INTERACTABLE" and can_auto_recover(code, planner_input.retry_count):
            return PlannerAction(
                PlannerActionType.DISPATCH_TOOL,
                reason=code,
                task_id=task_id,
                tool_name="system_wait",
                params={"duration_ms": 1000},
                next_state=TaskState.RETRYING,
            )

        if code == "TIMEOUT" and can_auto_recover(code, planner_input.retry_count):
            return PlannerAction(
                PlannerActionType.DISPATCH_TOOL,
                reason=code,
                task_id=task_id,
                tool_name="desktop_snapshot",
                params={"window_title": "腾讯会议", "include_screenshot": True},
                next_state=TaskState.RETRYING,
            )

        if code in {"APP_NOT_FOUND", "APP_NOT_ALLOWED", "DOMAIN_NOT_ALLOWED", "CONNECTION_LOST"}:
            return PlannerAction(
                PlannerActionType.MARK_FAILED,
                reason=code,
                task_id=task_id,
                user_message=_failed_message_for(code),
                next_state=TaskState.FAILED,
            )

        return PlannerAction(
            PlannerActionType.ASK_HUMAN_CONFIRMATION,
            reason=code or "UNKNOWN_MEETING_STATE",
            task_id=task_id,
            user_message="当前状态无法安全自动恢复，请在电脑端处理后选择继续、取消或我已完成。",
            next_state=TaskState.WAITING_HUMAN_CONFIRMATION,
            params={"mode": "manual_completion_required"},
        )


def meeting_code_input_schema() -> dict[str, Any]:
    return {
        "field": "meeting_code",
        "label": "会议码",
        "placeholder": "请输入 4-15 位腾讯会议码",
        "type": "digits",
        "min_length": 4,
        "max_length": 15,
        "required": True,
    }


def _task_get(task: Any, key: str) -> Any:
    if isinstance(task, dict):
        return task.get(key)
    return getattr(task, key, None)


def _human_message_for(code: str) -> str:
    messages = {
        "LOGIN_REQUIRED": "腾讯会议需要登录，请在电脑端完成登录后继续。",
        "PERMISSION_REQUIRED": "腾讯会议需要系统权限，请在电脑端处理后继续。",
        "MEETING_PASSWORD_REQUIRED": "会议需要密码，系统不会自动输入，请在电脑端处理。",
        "PRE_MEETING_SETTING_UNRESOLVED": "会前音视频设置无法安全判断，请在电脑端确认。",
        "URL_SCHEME_NOT_EFFECTIVE": "URL Scheme 未能完成目标，请在电脑端手动处理。",
        "CIRCUIT_BREAKER": "任务已触发硬熔断，已暂停等待人工确认。",
    }
    return messages.get(code, "任务需要人工确认。")


def _failed_message_for(code: str) -> str:
    messages = {
        "APP_NOT_FOUND": "未找到白名单应用，请先安装腾讯会议。",
        "APP_NOT_ALLOWED": "该应用不在 Phase 7 白名单内。",
        "DOMAIN_NOT_ALLOWED": "该网站不在 Phase 7 白名单内。",
        "CONNECTION_LOST": "Windows Agent 连接中断，请确认电脑端已重新连接。",
    }
    return messages.get(code, "任务失败。")
