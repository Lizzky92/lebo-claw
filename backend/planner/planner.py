from __future__ import annotations

import re
from typing import Any

from task_state import TaskState

from .actions import PlannerAction, PlannerActionType


CONTINUE_WORDS = ("继续", "已登录", "处理好了", "权限处理好了", "我已处理")
MANUAL_DONE_WORDS = ("手动完成", "我已完成", "完成了")
CANCEL_WORDS = ("取消", "算了", "不做了", "停止")
CREATE_WORDS = ("创建", "快速会议", "开一个", "开个", "发起")
JOIN_WORDS = ("加入", "入会", "会议码", "会议号")
MOVIE_WORDS = ("电影", "播放", "视频", "预告片", "b站", "哔哩哔哩")


class Phase7Planner:
    """Small deterministic planner for Phase 7 multi-turn routing.

    LLM integration can later propose PlannerAction candidates, but this layer
    stays deterministic and validator-gated.
    """

    def plan_user_message(self, *, task: dict[str, Any] | None, user_text: str) -> PlannerAction | None:
        if task is None:
            return None
        task_id = task.get("task_id") or ""
        status = task.get("status")
        normalized = _normalize(user_text)

        if _is_mutually_exclusive_goal(task, normalized):
            return PlannerAction(
                PlannerActionType.MARK_SUPERSEDED,
                reason="user_changed_goal",
                task_id=task_id,
                user_message="用户输入了新的互斥目标，旧任务将被替代。",
                next_state=TaskState.SUPERSEDED,
            )

        if status == TaskState.WAITING_HUMAN_CONFIRMATION.value:
            if any(word in normalized for word in CANCEL_WORDS):
                return PlannerAction(
                    PlannerActionType.SEND_HUMAN_RESPONSE,
                    reason="user_cancelled_waiting_human",
                    task_id=task_id,
                    params={"selected_option": "cancel", "resume_policy": "cancel", "user_note": user_text},
                    next_state=TaskState.HUMAN_CANCELLED,
                )
            if any(word in normalized for word in MANUAL_DONE_WORDS):
                return PlannerAction(
                    PlannerActionType.SEND_HUMAN_RESPONSE,
                    reason="user_attested_manual_done",
                    task_id=task_id,
                    params={"selected_option": "manual_done", "resume_policy": "from_resume_point", "user_note": user_text},
                    next_state=TaskState.HUMAN_CONFIRMED,
                )
            if any(word in normalized for word in CONTINUE_WORDS):
                return PlannerAction(
                    PlannerActionType.SEND_HUMAN_RESPONSE,
                    reason="user_continue_waiting_human",
                    task_id=task_id,
                    params={"selected_option": "continue", "resume_policy": "from_resume_point", "user_note": user_text},
                    next_state=TaskState.HUMAN_CONFIRMED,
                )

        if status == TaskState.WAITING_USER_INPUT.value:
            match = re.search(r"\d[\d\s-]{2,30}\d", user_text or "")
            if match:
                value = re.sub(r"\D+", "", match.group(0))
                return PlannerAction(
                    PlannerActionType.DISPATCH_SKILL,
                    reason="user_provided_missing_input",
                    task_id=task_id,
                    skill_name=task.get("skill_name") or "Meeting_Join_Skill",
                    params={"field": "meeting_code", "value": value},
                    next_state=TaskState.SKILL_SELECTED,
                )

        return None


def _normalize(text: str) -> str:
    return re.sub(r"[\s，,。.!！?？：:；;、]+", "", (text or "").lower())


def _is_mutually_exclusive_goal(task: dict[str, Any], normalized_text: str) -> bool:
    skill_name = task.get("skill_name")
    if skill_name == "Meeting_Join_Skill" and any(word in normalized_text for word in CREATE_WORDS):
        return True
    if skill_name == "Meeting_Create_Quick_Skill" and any(word in normalized_text for word in JOIN_WORDS):
        return True
    if skill_name in {"Meeting_Join_Skill", "Meeting_Create_Quick_Skill"} and any(word in normalized_text for word in MOVIE_WORDS):
        return True
    return False
