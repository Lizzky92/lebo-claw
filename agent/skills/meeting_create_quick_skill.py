from __future__ import annotations

import asyncio
from typing import Any

from skills.base import BaseSkill
from skills.context import SkillContext
from skills.meeting_common import (
    CREATE_ENTRY_KEYWORDS,
    EXCLUDE_CREATE_ENTRY_KEYWORDS,
    FINAL_JOIN_KEYWORDS,
    build_human_confirmation_required,
    detect_cef_like_surface,
    detect_login_required,
    detect_permission_required,
    detect_pre_meeting_settings,
    ensure_tencent_meeting_ready,
    select_interactable_ref_by_keywords,
    snapshot_tencent_meeting,
)
from tools.desktop.desktop_tools import desktop_click_ref
from tools.desktop.desktop_url_scheme import build_safe_meeting_url, is_meeting_url_scheme_available, launch_meeting_url_scheme
from tools.desktop.desktop_verify import verify_meeting_entered
from tools.tool_result import ToolResult


TOTAL_STEPS = 7


class MeetingCreateQuickSkill(BaseSkill):
    name = "Meeting_Create_Quick_Skill"

    async def run(self, ctx: SkillContext) -> None:
        state = _CreateState(ctx, TOTAL_STEPS)
        meeting_data: dict[str, Any] = {
            "task_type": "create_quick",
            "current_state": "START",
            "entered_meeting": False,
            "need_user_action": False,
        }

        ready = await state.tool(ensure_tencent_meeting_ready())
        await state.step(1, "查找腾讯会议", "done" if ready.status == "success" else "failed", ready.message)
        if await self._fail_if_needed(ctx, ready, meeting_data, 1):
            return
        handle = ready.data.get("window_handle")

        snapshot = await state.tool(snapshot_tencent_meeting(handle, include_screenshot=True))
        await state.step(2, "识别腾讯会议窗口", "done" if snapshot.status == "success" else "failed", snapshot.message, snapshot)
        if await self._fail_if_needed(ctx, snapshot, meeting_data, 2):
            return
        blocker = detect_login_required(snapshot.data) or detect_permission_required(snapshot.data)
        if blocker:
            await self._need_human(ctx, snapshot, blocker["code"], blocker["detail"], "AFTER_LOGIN_CHECK", meeting_data, 2, blocker)
            return

        create_ref = select_interactable_ref_by_keywords(
            snapshot.data,
            CREATE_ENTRY_KEYWORDS,
            exclude=EXCLUDE_CREATE_ENTRY_KEYWORDS,
            preferred_control_types={"Button", "ListItem", "Pane"},
        )
        if not create_ref:
            if detect_cef_like_surface(snapshot.data) and is_meeting_url_scheme_available():
                launched = await state.tool(launch_meeting_url_scheme(build_safe_meeting_url("quick")))
                await state.step(3, "URL Scheme 降级", "done" if launched.status == "success" else "failed", launched.message)
                if launched.status != "success":
                    await self._need_human(ctx, snapshot, "URL_SCHEME_FAILED", launched.message, "SNAPSHOT_MAIN_WINDOW", meeting_data, 3, launched.error)
                    return
            else:
                reason = "CEF_LIKE_SURFACE_DETECTED" if detect_cef_like_surface(snapshot.data) else "CREATE_ENTRY_NOT_FOUND"
                await self._need_human(ctx, snapshot, reason, "未找到快速会议/创建会议入口，请在电脑端处理后继续", "AFTER_CLICK_CREATE_MEETING", meeting_data, 3)
                return
        else:
            await state.step(3, "识别快速会议入口", "done", f"已选择创建入口 ref={create_ref['ref']}")
            clicked = await state.tool(desktop_click_ref(create_ref["ref"], create_ref["snapshot_id"]))
            await state.step(4, "点击快速会议", "done" if clicked.status == "success" else "failed", clicked.message)
            if await self._fail_if_needed(ctx, clicked, meeting_data, 4):
                return
            meeting_data["current_state"] = "CREATE_SUBMITTED"

        await asyncio.sleep(2)
        snapshot = await state.tool(snapshot_tencent_meeting(handle, include_screenshot=True))
        await state.step(5, "检查会前设置页", "running", "正在检查会前音视频设置页", snapshot)
        if await self._fail_if_needed(ctx, snapshot, meeting_data, 5):
            return
        if detect_pre_meeting_settings(snapshot.data):
            final_join = select_interactable_ref_by_keywords(snapshot.data, FINAL_JOIN_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
            if not final_join:
                await self._need_human(ctx, snapshot, "PRE_MEETING_SETTING_UNRESOLVED", "检测到会前设置页，但未找到安全的进入会议按钮", "AFTER_PRE_MEETING_SETTING", meeting_data, 5)
                return
            clicked_final = await state.tool(desktop_click_ref(final_join["ref"], final_join["snapshot_id"]))
            await state.step(5, "检查会前设置页", "done" if clicked_final.status == "success" else "failed", "已在不切换麦克风/摄像头的前提下点击进入会议" if clicked_final.status == "success" else clicked_final.message)
            if await self._fail_if_needed(ctx, clicked_final, meeting_data, 5):
                return
            await asyncio.sleep(2)
        else:
            await state.step(5, "检查会前设置页", "done", "未检测到会前音视频设置页")

        verify = await state.tool(verify_meeting_entered(window_handle=handle, timeout_ms=15000))
        state_name = verify.data.get("meeting_state") or ("TIMEOUT" if verify.status == "timeout" else "UNKNOWN")
        meeting_data["current_state"] = "MEETING_CREATED" if state_name == "JOINED" else ("CREATE_SUBMITTED" if state_name == "UNKNOWN" else state_name)
        meeting_data["entered_meeting"] = state_name == "JOINED"
        await state.step(6, "确认会议创建结果", "done" if verify.status == "success" else "warning", verify.message, verify)
        if state_name in {"JOINED", "PRE_MEETING_SETTING", "UNKNOWN"}:
            await ctx.reporter.send_task_complete("success", "已尝试创建腾讯会议", self._observation(ctx, verify, meeting_data, None), total_steps=TOTAL_STEPS)
            return
        if state_name in {"LOGIN_REQUIRED", "PERMISSION_REQUIRED"}:
            await self._need_human(ctx, verify, state_name, verify.message, "AFTER_PERMISSION_CONFIRM", meeting_data, 6, verify.error)
            return
        await ctx.reporter.send_task_complete("failed", verify.message, self._observation(ctx, verify, meeting_data, verify.error), total_steps=TOTAL_STEPS)

    async def _need_human(self, ctx: SkillContext, snapshot: ToolResult, reason: str, message: str, resume_point: str, meeting_data: dict[str, Any], step: int, error: dict[str, str] | None = None) -> None:
        meeting_data["need_user_action"] = True
        response = await build_human_confirmation_required(ctx, reason=reason, message=message, resume_point=resume_point, previous_safe_checkpoint="SNAPSHOT_MAIN_WINDOW", snapshot=snapshot, error=error)
        if not response:
            await ctx.reporter.send_task_complete("failed", "等待人工确认超时", self._observation(ctx, snapshot, meeting_data, {"code": "TIMEOUT", "internal_code": "HUMAN_CONFIRMATION_TIMEOUT", "detail": message, "suggestion": "请重新发起任务"}), total_steps=step)
            return
        if response.get("selected_option") == "cancel":
            await ctx.reporter.send_task_complete("cancelled", "用户已取消创建腾讯会议", self._observation(ctx, snapshot, meeting_data, {"code": "USER_CANCELLED", "detail": "用户取消任务", "suggestion": "如需继续请重新发起任务"}), total_steps=step)
            return
        await ctx.reporter.send_task_complete("success", "用户已接管处理，腾讯会议创建流程暂停在人工确认后", self._observation(ctx, snapshot, meeting_data, None), total_steps=step)

    async def _fail_if_needed(self, ctx: SkillContext, result: ToolResult, meeting_data: dict[str, Any], step: int) -> bool:
        if result.status == "success":
            return False
        await ctx.reporter.send_task_complete("failed", result.message, self._observation(ctx, result, meeting_data, result.error), total_steps=step)
        return True

    def _observation(self, ctx: SkillContext, result: ToolResult, meeting_data: dict[str, Any], error: dict[str, str] | None) -> dict[str, Any]:
        data = dict(result.data or {})
        data["meeting"] = meeting_data
        desktop = data.get("desktop") or {}
        observation = ctx.reporter.build_observation(data=data, error=error, screenshot_thumbnail=result.observation.get("screenshot_thumbnail"))
        observation["level"] = "full"
        observation["active_window_title"] = desktop.get("window_title")
        return observation


class _CreateState:
    def __init__(self, ctx: SkillContext, total_steps: int) -> None:
        self.ctx = ctx
        self.total_steps = total_steps

    async def step(self, index: int, name: str, status: str, message: str, snapshot: ToolResult | None = None) -> None:
        await self.ctx.reporter.send_step_update(
            index,
            name,
            status,
            message,
            progress={"current_step": index, "estimated_total_steps": self.total_steps, "percentage": int(index / self.total_steps * 100)},
            screenshot_thumbnail=(snapshot.observation or {}).get("screenshot_thumbnail") if snapshot else None,
        )

    async def tool(self, result_or_coro) -> ToolResult:
        return await result_or_coro if hasattr(result_or_coro, "__await__") else result_or_coro
