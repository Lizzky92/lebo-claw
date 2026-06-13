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
    detect_url_scheme_protocol_dialog,
    ensure_tencent_meeting_ready,
    latest_snapshot_window_handle,
    select_interactable_ref_by_keywords,
    snapshot_tencent_meeting,
)
from tools.desktop.desktop_tools import desktop_click_ref
from tools.desktop.desktop_url_scheme import build_registered_meeting_url, launch_meeting_url_scheme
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
        handle = latest_snapshot_window_handle(snapshot, handle)
        blocker = detect_url_scheme_protocol_dialog(snapshot.data) or detect_login_required(snapshot.data) or detect_permission_required(snapshot.data)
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
            if detect_cef_like_surface(snapshot.data):
                url, probe = build_registered_meeting_url("quick")
                if not url:
                    error = {
                        "code": "URL_SCHEME_NOT_REGISTERED",
                        "internal_code": "URL_SCHEME_NOT_REGISTERED",
                        "detail": "HKCR\\wemeet 和 HKCR\\wemeetapp 均未发现可用 open command，已跳过 os.startfile",
                        "suggestion": "请在电脑端手动点击快速会议/创建会议后继续",
                    }
                    meeting_data["url_scheme"] = probe
                    await self._need_human(
                        ctx,
                        snapshot,
                        "CEF_LIKE_SURFACE_DETECTED",
                        "已打开腾讯会议，但内部按钮未暴露给 UIA/Win32，无法自动点击“快速会议”。请在电脑端手动点击“快速会议”后继续。",
                        "AFTER_CLICK_QUICK_MEETING",
                        meeting_data,
                        3,
                        error,
                    )
                    return
                try:
                    launched = await state.tool(asyncio.wait_for(launch_meeting_url_scheme(url), timeout=3))
                except asyncio.TimeoutError:
                    launched = ToolResult(
                        "failed",
                        "Tencent Meeting URL Scheme 启动超时",
                        data={"url_scheme": {"attempted": True, "verified": False, "error_code": "URL_SCHEME_TIMEOUT"}},
                        error={
                            "code": "URL_SCHEME_TIMEOUT",
                            "internal_code": "URL_SCHEME_LAUNCH_TIMEOUT",
                            "detail": "URL Scheme 启动调用超过 3 秒",
                            "suggestion": "请进入 human_confirmation_required，由用户在电脑端处理",
                        },
                    )
                await state.step(3, "URL Scheme 降级", "done" if launched.status == "success" else "failed", launched.message)
                await asyncio.sleep(2)
                try:
                    after_scheme = await state.tool(asyncio.wait_for(snapshot_tencent_meeting(handle, include_screenshot=True), timeout=6))
                except asyncio.TimeoutError:
                    after_scheme = ToolResult(
                        "failed",
                        "URL Scheme 后重新识别腾讯会议窗口超时",
                        data={"desktop": {"window_handle": handle}},
                        error={
                            "code": "TIMEOUT",
                            "internal_code": "POST_URL_SCHEME_SNAPSHOT_TIMEOUT",
                            "detail": "URL Scheme 后 desktop_snapshot 超过 6 秒",
                            "suggestion": "请进入 human_confirmation_required，由用户在电脑端处理",
                        },
                    )
                handle = latest_snapshot_window_handle(after_scheme, handle)
                launched = self._with_url_scheme_verification(launched, snapshot, after_scheme)
                meeting_data["url_scheme"] = launched.data.get("url_scheme")
                if launched.status != "success" or not launched.data.get("url_scheme", {}).get("verified"):
                    blocker = detect_url_scheme_protocol_dialog(after_scheme.data)
                    if blocker:
                        await self._need_human(ctx, after_scheme, blocker["code"], blocker["detail"], "SNAPSHOT_MAIN_WINDOW", meeting_data, 3, blocker)
                        return
                    await self._need_human(
                        ctx,
                        after_scheme,
                        launched.error.get("code", "URL_SCHEME_NOT_EFFECTIVE") if launched.error else "URL_SCHEME_NOT_EFFECTIVE",
                        "已打开腾讯会议，但 URL Scheme 未能进入快速会议流程。请在电脑端点击“快速会议”后继续。",
                        "AFTER_CLICK_QUICK_MEETING",
                        meeting_data,
                        3,
                        launched.error,
                    )
                    return
                snapshot = after_scheme
            else:
                reason = "CEF_LIKE_SURFACE_DETECTED" if detect_cef_like_surface(snapshot.data) else "CREATE_ENTRY_NOT_FOUND"
                message = "已打开腾讯会议，但内部按钮未暴露给 UIA/Win32，无法自动点击“快速会议”。请在电脑端手动点击“快速会议”后继续。" if reason == "CEF_LIKE_SURFACE_DETECTED" else "未找到快速会议/创建会议入口，请在电脑端点击“快速会议”后继续"
                await self._need_human(ctx, snapshot, reason, message, "AFTER_CLICK_QUICK_MEETING", meeting_data, 3)
                return
        else:
            await state.step(3, "识别快速会议入口", "done", f"已选择创建入口 ref={create_ref['ref']}")
            allow_inferred = create_ref.get("candidate_source") == "control_tree_inferred"
            clicked = await state.tool(desktop_click_ref(create_ref["ref"], create_ref["snapshot_id"], allow_inferred=allow_inferred))
            await state.step(4, "点击快速会议", "done" if clicked.status == "success" else "failed", clicked.message)
            if await self._fail_if_needed(ctx, clicked, meeting_data, 4):
                return
            meeting_data["current_state"] = "CREATE_SUBMITTED"

        await asyncio.sleep(2)
        snapshot = await state.tool(snapshot_tencent_meeting(handle, include_screenshot=True))
        await state.step(5, "检查会前设置页", "running", "正在检查会前音视频设置页", snapshot)
        if await self._fail_if_needed(ctx, snapshot, meeting_data, 5):
            return
        handle = latest_snapshot_window_handle(snapshot, handle)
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
        meeting_data["current_state"] = "MEETING_CREATED" if state_name == "JOINED" else ("CREATE_NOT_VERIFIED" if state_name == "UNKNOWN" else state_name)
        meeting_data["entered_meeting"] = state_name == "JOINED"
        meeting_data["verified"] = state_name in {"JOINED", "PRE_MEETING_SETTING"}
        meeting_data["need_user_action"] = state_name == "PRE_MEETING_SETTING"
        await state.step(6, "确认会议创建结果", "done" if verify.status == "success" else "warning", verify.message, verify)
        if state_name == "JOINED":
            await ctx.reporter.send_task_complete("success", "已创建腾讯会议并检测到会议中控件", self._observation(ctx, verify, meeting_data, None), total_steps=TOTAL_STEPS)
            return
        if state_name == "PRE_MEETING_SETTING":
            await ctx.reporter.send_task_complete("success", "已进入腾讯会议会前设置页，需要用户继续确认音视频设置", self._observation(ctx, verify, meeting_data, None), total_steps=TOTAL_STEPS)
            return
        if state_name in {"LOGIN_REQUIRED", "PERMISSION_REQUIRED"}:
            await self._need_human(ctx, verify, state_name, verify.message, "AFTER_PERMISSION_CONFIRM", meeting_data, 6, verify.error)
            return
        if state_name == "UNKNOWN":
            error = {
                "code": "CREATE_NOT_VERIFIED",
                "internal_code": "UNKNOWN_MEETING_STATE",
                "detail": "已尝试创建腾讯会议，但 verify_meeting_entered 返回 UNKNOWN",
                "suggestion": "请确认是否仍停留在腾讯会议首页，必要时由用户手动创建",
            }
            meeting_data["current_state"] = "CREATE_UNKNOWN"
            meeting_data["verified"] = False
            meeting_data["need_user_action"] = True
            await ctx.reporter.send_task_complete(
                "failed",
                "已尝试创建腾讯会议，但未能确认进入会议。当前可能仍停留在腾讯会议首页。",
                self._observation(ctx, verify, meeting_data, error),
                total_steps=TOTAL_STEPS,
            )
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
        state = getattr(ctx, "_create_state", None)
        if state is not None:
            state.resume_continue_count += 1
        await self._resume_after_human(ctx, snapshot, meeting_data, step)

    async def _resume_after_human(self, ctx: SkillContext, snapshot: ToolResult, meeting_data: dict[str, Any], step: int) -> None:
        desktop = snapshot.data.get("desktop") or {}
        handle = desktop.get("window_handle")
        resumed = await snapshot_tencent_meeting(handle, include_screenshot=True)
        handle = latest_snapshot_window_handle(resumed, handle)
        verify = await verify_meeting_entered(window_handle=handle, timeout_ms=5000)
        state_name = verify.data.get("meeting_state") or "UNKNOWN"
        meeting_data["current_state"] = "MEETING_CREATED" if state_name == "JOINED" else ("CREATE_UNKNOWN" if state_name == "UNKNOWN" else state_name)
        meeting_data["entered_meeting"] = state_name == "JOINED"
        meeting_data["verified"] = state_name in {"JOINED", "PRE_MEETING_SETTING"}
        meeting_data["need_user_action"] = state_name in {"PRE_MEETING_SETTING", "UNKNOWN"}
        if state_name == "JOINED":
            await ctx.reporter.send_task_complete("success", "用户处理后已检测到腾讯会议会议中控件", self._observation(ctx, verify, meeting_data, None), total_steps=step)
            return
        if state_name == "PRE_MEETING_SETTING":
            await ctx.reporter.send_task_complete("success", "用户处理后已进入会前设置页，需要用户继续确认音视频设置", self._observation(ctx, verify, meeting_data, None), total_steps=step)
            return
        state = getattr(ctx, "_create_state", None)
        retry_count = getattr(state, "resume_continue_count", 1)
        if retry_count < 2:
            error = {
                "code": "CREATE_NOT_VERIFIED",
                "internal_code": "UNKNOWN_MEETING_STATE",
                "detail": "human_response continue 后重新 snapshot 仍未确认会议创建成功",
                "suggestion": "请在电脑端确认是否已进入会议页后再次点击继续，或取消任务",
            }
            await self._need_human(ctx, resumed, "CREATE_NOT_VERIFIED", "继续执行后仍未能确认腾讯会议创建成功", "SNAPSHOT_MAIN_WINDOW", meeting_data, step, error)
            return
        error = {
            "code": "RESUME_FAILED",
            "internal_code": "CREATE_NOT_VERIFIED",
            "detail": "连续 2 次 continue 后重新 snapshot 仍未确认会议创建成功",
            "suggestion": "请重新发起任务或在电脑端手动完成创建",
        }
        await ctx.reporter.send_task_complete("failed", "继续执行后仍未能确认腾讯会议创建成功", self._observation(ctx, resumed, meeting_data, error), total_steps=step)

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

    def _with_url_scheme_verification(self, launched: ToolResult, before: ToolResult, after: ToolResult) -> ToolResult:
        data = dict(launched.data or {})
        url_scheme = dict(data.get("url_scheme") or {})
        before_desktop = before.data.get("desktop") or {}
        after_desktop = after.data.get("desktop") or {}
        before_page = before_desktop.get("current_page")
        after_page = after_desktop.get("current_page")
        page_changed = before_desktop.get("snapshot_id") != after_desktop.get("snapshot_id") and before_page != after_page
        verified = after_page in {"quick", "pre_meeting", "in_meeting"} or any(candidate.get("candidate_type") == "quick_meeting" for candidate in after_desktop.get("meeting_candidates") or [])
        url_scheme.update(
            {
                "before_snapshot_id": before_desktop.get("snapshot_id"),
                "after_snapshot_id": after_desktop.get("snapshot_id"),
                "before_window_title": before_desktop.get("window_title"),
                "after_window_title": after_desktop.get("window_title"),
                "page_changed": page_changed,
                "verified": bool(verified),
                "error_code": None if verified else "URL_SCHEME_NOT_EFFECTIVE",
            }
        )
        data["url_scheme"] = url_scheme
        launched.data = data
        if not verified:
            launched.status = "failed"
            launched.error = {
                "code": "URL_SCHEME_NOT_EFFECTIVE",
                "internal_code": "URL_SCHEME_NOT_EFFECTIVE",
                "detail": "URL Scheme 尝试后页面未进入快速会议/会前/会议页面",
                "suggestion": "请进入 human_confirmation_required，由用户在电脑端处理",
            }
        return launched


class _CreateState:
    def __init__(self, ctx: SkillContext, total_steps: int) -> None:
        self.ctx = ctx
        self.total_steps = total_steps
        self.resume_continue_count = 0
        setattr(ctx, "_create_state", self)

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
