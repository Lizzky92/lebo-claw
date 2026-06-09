from __future__ import annotations

import asyncio
from typing import Any

from skills.base import BaseSkill
from skills.context import SkillContext
from skills.meeting_common import (
    FINAL_JOIN_KEYWORDS,
    JOIN_ENTRY_KEYWORDS,
    MEETING_CODE_INPUT_KEYWORDS,
    build_human_confirmation_required,
    build_warning,
    detect_cef_like_surface,
    detect_login_required,
    detect_permission_required,
    detect_pre_meeting_settings,
    ensure_tencent_meeting_ready,
    mask_meeting_code,
    sanitize_display_name,
    select_display_name_input_ref,
    select_edit_ref_by_keywords,
    select_interactable_ref_by_keywords,
    snapshot_tencent_meeting,
    validate_meeting_code,
)
from tools.desktop.desktop_tools import desktop_click_ref, desktop_type_ref
from tools.desktop.desktop_url_scheme import build_safe_meeting_url, is_meeting_url_scheme_available, launch_meeting_url_scheme
from tools.desktop.desktop_verify import verify_meeting_entered
from tools.tool_result import ToolResult


TOTAL_STEPS = 12
MAX_TOOL_CALLS = 15


class MeetingJoinSkill(BaseSkill):
    name = "Meeting_Join_Skill"

    async def run(self, ctx: SkillContext) -> None:
        state = _MeetingSkillState(ctx, TOTAL_STEPS)
        raw_code = ctx.params.get("meeting_code")
        meeting_code = "".join(ch for ch in str(raw_code or "") if ch.isdigit())
        valid, warning = validate_meeting_code(meeting_code)
        warning = ctx.params.get("warning") or warning
        display_name = sanitize_display_name(ctx.params.get("display_name"))
        masked_code = mask_meeting_code(meeting_code)
        meeting_data: dict[str, Any] = {
            "task_type": "join",
            "meeting_code_masked": masked_code,
            "current_state": "START",
            "entered_meeting": False,
            "need_user_action": False,
            "warning": warning,
            "warning_detail": build_warning(warning),
        }

        await state.step(1, "解析会议码", "running", "正在解析并校验会议码")
        if not meeting_code:
            await self._complete_error(
                ctx,
                state,
                "你想加入腾讯会议，但还没有提供会议码。请补充会议码，例如：加入腾讯会议，会议码123456。",
                "MISSING_MEETING_CODE",
                "No meeting code found in user input",
                "请用户补充会议码",
                meeting_data,
                1,
            )
            return
        if not valid:
            await self._complete_error(ctx, state, "会议码格式无效，请重新输入 4-15 位数字会议码", "INVALID_MEETING_CODE", "Meeting code must be 4-15 digits", "请用户重新输入会议码", meeting_data, 1)
            return
        await state.step(1, "解析会议码", "done", f"会议码已校验：{masked_code}")

        ready = await state.tool("ensure_tencent_meeting_ready", ensure_tencent_meeting_ready())
        await state.step(2, "查找腾讯会议", "done" if ready.status == "success" else "failed", ready.message)
        if await self._fail_if_needed(ctx, state, ready, meeting_data, 2):
            return
        handle = ready.data.get("window_handle")

        snapshot = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
        await state.step(3, "识别腾讯会议窗口", "done" if snapshot.status == "success" else "failed", snapshot.message, snapshot=snapshot)
        if await self._fail_if_needed(ctx, state, snapshot, meeting_data, 3):
            return
        if await self._handle_human_blockers(ctx, state, snapshot, handle, meeting_data, "AFTER_LOGIN_CHECK", 3):
            return

        join_ref = select_interactable_ref_by_keywords(snapshot.data, JOIN_ENTRY_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
        if not join_ref:
            recovered = await self._try_url_scheme_or_human(ctx, state, snapshot, handle, meeting_code, display_name, meeting_data)
            if recovered is None:
                return
            snapshot = recovered
        else:
            await state.step(4, "识别加入会议入口", "done", f"已选择加入会议入口 ref={join_ref['ref']}")
            allow_inferred = join_ref.get("candidate_source") == "control_tree_inferred"
            clicked = await state.tool("desktop_click_ref", desktop_click_ref(join_ref["ref"], join_ref["snapshot_id"], allow_inferred=allow_inferred))
            await state.step(5, "点击加入会议", "done" if clicked.status == "success" else "failed", clicked.message)
            if await self._fail_if_needed(ctx, state, clicked, meeting_data, 5):
                return
            meeting_data["current_state"] = "JOIN_ENTRY_CLICKED"
            await asyncio.sleep(1)
            snapshot = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
            await state.step(6, "识别会议码输入框", "running", "正在识别会议码输入框", snapshot=snapshot)
            if await self._fail_if_needed(ctx, state, snapshot, meeting_data, 6):
                return

        input_ref = select_edit_ref_by_keywords(snapshot.data, MEETING_CODE_INPUT_KEYWORDS)
        if not input_ref:
            await self._need_human(ctx, state, snapshot, "MEETING_CODE_INPUT_NOT_FOUND", "未找到会议码输入框，请在电脑端打开加入会议输入页后继续", "AFTER_CLICK_JOIN_MEETING", meeting_data, 6)
            return
        await state.step(6, "识别会议码输入框", "done", f"已选择会议码输入框 ref={input_ref['ref']}")

        typed = await state.tool(
            "desktop_type_ref",
            desktop_type_ref(input_ref["ref"], input_ref["snapshot_id"], meeting_code, clear=True, app_name="tencent_meeting", input_purpose="meeting_code"),
        )
        await state.step(7, "输入会议码", "done" if typed.status == "success" else "failed", f"已输入会议码 {masked_code}" if typed.status == "success" else typed.message)
        if await self._fail_if_needed(ctx, state, typed, meeting_data, 7):
            return
        meeting_data["current_state"] = "MEETING_CODE_TYPED"

        snapshot = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
        if await self._fail_if_needed(ctx, state, snapshot, meeting_data, 8):
            return
        if await self._handle_display_name(ctx, state, snapshot, handle, display_name, meeting_data):
            return
        snapshot = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
        if await self._handle_pre_meeting(ctx, state, snapshot, handle, meeting_data):
            return

        final_join = select_interactable_ref_by_keywords(snapshot.data, FINAL_JOIN_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
        if final_join:
            clicked_final = await state.tool("desktop_click_ref", desktop_click_ref(final_join["ref"], final_join["snapshot_id"]))
            await state.step(10, "点击最终加入", "done" if clicked_final.status == "success" else "failed", clicked_final.message)
            if await self._fail_if_needed(ctx, state, clicked_final, meeting_data, 10):
                return
            meeting_data["current_state"] = "JOIN_SUBMITTED"
            await asyncio.sleep(2)
        else:
            await self._need_human(ctx, state, snapshot, "CONFIRM_JOIN_NOT_FOUND", "未找到最终加入按钮，请在电脑端确认后点击继续", "AFTER_TYPE_MEETING_CODE", meeting_data, 10)
            return

        await self._verify_join_result(ctx, state, handle, meeting_data)

    async def _handle_display_name(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, handle: int | None, display_name: str | None, meeting_data: dict[str, Any]) -> bool:
        await state.step(8, "检查入会名称", "running", "正在检查是否需要填写入会名称", snapshot=snapshot)
        name_ref = select_display_name_input_ref(snapshot.data)
        if not name_ref:
            await state.step(8, "检查入会名称", "done", "未检测到必须处理的入会名称输入框")
            return False
        current_value = str(name_ref.get("value") or "").strip()
        if display_name:
            typed = await state.tool("desktop_type_ref", desktop_type_ref(name_ref["ref"], name_ref["snapshot_id"], display_name, clear=True, app_name="tencent_meeting", input_purpose="display_name"))
            await state.step(8, "检查入会名称", "done" if typed.status == "success" else "failed", typed.message)
            if await self._fail_if_needed(ctx, state, typed, meeting_data, 8):
                return True
            return False
        if current_value:
            await state.step(8, "检查入会名称", "done", "入会名称已有默认值，未自动修改")
            return False
        await self._need_human(ctx, state, snapshot, "DISPLAY_NAME_INPUT_REQUIRED", "入会名称为空，请在电脑端填写后点击继续", "AFTER_DISPLAY_NAME_INPUT", meeting_data, 8)
        return True

    async def _handle_pre_meeting(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, handle: int | None, meeting_data: dict[str, Any]) -> bool:
        await state.step(9, "检查会前设置页", "running", "正在检查会前音视频设置页", snapshot=snapshot)
        if not detect_pre_meeting_settings(snapshot.data):
            await state.step(9, "检查会前设置页", "done", "未检测到会前音视频设置页")
            return False
        final_join = select_interactable_ref_by_keywords(snapshot.data, FINAL_JOIN_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
        if not final_join:
            await self._need_human(ctx, state, snapshot, "PRE_MEETING_SETTING_UNRESOLVED", "检测到会前设置页，但未找到安全的进入会议按钮", "AFTER_PRE_MEETING_SETTING", meeting_data, 9)
            return True
        clicked = await state.tool("desktop_click_ref", desktop_click_ref(final_join["ref"], final_join["snapshot_id"]))
        await state.step(9, "检查会前设置页", "done" if clicked.status == "success" else "failed", "已在不切换麦克风/摄像头的前提下点击进入会议" if clicked.status == "success" else clicked.message)
        if await self._fail_if_needed(ctx, state, clicked, meeting_data, 9):
            return True
        await asyncio.sleep(2)
        return False

    async def _verify_join_result(self, ctx: SkillContext, state: "_MeetingSkillState", handle: int | None, meeting_data: dict[str, Any]) -> None:
        verify = await state.tool("verify_meeting_entered", verify_meeting_entered(window_handle=handle, timeout_ms=10000))
        state_name = verify.data.get("meeting_state") or ("TIMEOUT" if verify.status == "timeout" else "UNKNOWN")
        meeting_data["current_state"] = state_name if state_name != "UNKNOWN" else "JOIN_SUBMITTED"
        meeting_data["entered_meeting"] = state_name in {"JOINED", "WAITING_ROOM"}
        await state.step(11, "确认入会结果", "done" if verify.status == "success" else "warning", verify.message, snapshot=verify)
        if state_name == "UNKNOWN":
            error = {
                "code": "UNKNOWN_MEETING_STATE",
                "internal_code": "UNKNOWN_MEETING_STATE",
                "detail": "已提交加入操作，但未能确认进入会议、等候室或会前设置页",
                "suggestion": "请用户确认电脑端当前状态，必要时重新发起任务",
            }
            meeting_data["current_state"] = "UNKNOWN_MEETING_STATE"
            meeting_data["entered_meeting"] = False
            meeting_data["need_user_action"] = True
            await ctx.reporter.send_task_complete("failed", "已尝试加入腾讯会议，但未能确认入会成功", self._observation(ctx, verify, meeting_data, error), total_steps=TOTAL_STEPS)
            return
        if state_name in {"JOINED", "WAITING_ROOM", "PRE_MEETING_SETTING"}:
            meeting_data["need_user_action"] = state_name == "PRE_MEETING_SETTING"
            observation = self._observation(ctx, verify, meeting_data, None)
            await ctx.reporter.send_task_complete("success", "已输入会议码并尝试加入腾讯会议", observation, total_steps=TOTAL_STEPS)
            return
        if state_name in {"MEETING_PASSWORD_REQUIRED", "LOGIN_REQUIRED", "PERMISSION_REQUIRED"}:
            await self._need_human(ctx, state, verify, state_name, verify.message, "AFTER_PERMISSION_CONFIRM", meeting_data, 11)
            return
        await ctx.reporter.send_task_complete("failed", verify.message, self._observation(ctx, verify, meeting_data, verify.error), total_steps=TOTAL_STEPS)

    async def _try_url_scheme_or_human(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, handle: int | None, meeting_code: str, display_name: str | None, meeting_data: dict[str, Any]) -> ToolResult | None:
        if detect_cef_like_surface(snapshot.data) and is_meeting_url_scheme_available():
            try:
                url = build_safe_meeting_url("join", meeting_code=meeting_code, display_name=display_name)
            except ValueError:
                url = ""
            if url:
                launched = await state.tool("launch_meeting_url_scheme", launch_meeting_url_scheme(url))
                await state.step(4, "URL Scheme 降级", "done" if launched.status == "success" else "failed", launched.message)
                await asyncio.sleep(2)
                after_scheme = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
                launched = self._with_url_scheme_verification(launched, snapshot, after_scheme)
                meeting_data["url_scheme"] = launched.data.get("url_scheme")
                if launched.status == "success":
                    return after_scheme
        reason = "CEF_LIKE_SURFACE_DETECTED" if detect_cef_like_surface(snapshot.data) else "JOIN_ENTRY_NOT_FOUND"
        message = "腾讯会议内部按钮未暴露给 UIA/Win32，请在电脑端手动点击加入会议后继续" if reason == "CEF_LIKE_SURFACE_DETECTED" else "未找到加入会议入口，请在电脑端打开加入会议页后继续"
        await self._need_human(ctx, state, snapshot, reason, message, "AFTER_CLICK_JOIN_MEETING", meeting_data, 4)
        return None

    async def _handle_human_blockers(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, handle: int | None, meeting_data: dict[str, Any], resume_point: str, step: int) -> bool:
        blocker = detect_login_required(snapshot.data) or detect_permission_required(snapshot.data)
        if not blocker:
            return False
        await self._need_human(ctx, state, snapshot, blocker["code"], blocker["detail"], resume_point, meeting_data, step, error=blocker)
        return True

    async def _need_human(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, reason: str, message: str, resume_point: str, meeting_data: dict[str, Any], step: int, error: dict[str, str] | None = None) -> None:
        meeting_data["need_user_action"] = True
        response = await build_human_confirmation_required(ctx, reason=reason, message=message, resume_point=resume_point, previous_safe_checkpoint="SNAPSHOT_MAIN_WINDOW", snapshot=snapshot, error=error)
        if not response:
            await ctx.reporter.send_task_complete("failed", "等待人工确认超时", self._observation(ctx, snapshot, meeting_data, {"code": "TIMEOUT", "internal_code": "HUMAN_CONFIRMATION_TIMEOUT", "detail": message, "suggestion": "请重新发起任务"}), total_steps=step)
            return
        if response.get("selected_option") == "cancel":
            await ctx.reporter.send_task_complete("cancelled", "用户已取消加入腾讯会议", self._observation(ctx, snapshot, meeting_data, {"code": "USER_CANCELLED", "detail": "用户取消任务", "suggestion": "如需继续请重新发起任务"}), total_steps=step)
            return
        await self._resume_after_human(ctx, state, snapshot, resume_point, meeting_data, step)

    async def _resume_after_human(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, resume_point: str, meeting_data: dict[str, Any], step: int) -> None:
        desktop = snapshot.data.get("desktop") or {}
        handle = desktop.get("window_handle")
        meeting_code = "".join(ch for ch in str(ctx.params.get("meeting_code") or "") if ch.isdigit())
        display_name = sanitize_display_name(ctx.params.get("display_name"))
        resumed = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
        await state.step(step, "人工处理后重新 snapshot", "done" if resumed.status == "success" else "failed", resumed.message, snapshot=resumed)
        if await self._fail_if_needed(ctx, state, resumed, meeting_data, step):
            return

        if resume_point == "AFTER_PERMISSION_CONFIRM":
            await self._verify_join_result(ctx, state, handle, meeting_data)
            return
        if resume_point == "AFTER_DISPLAY_NAME_INPUT":
            await self._click_final_join_or_fail(ctx, state, resumed, handle, meeting_data, step)
            return
        if resume_point == "AFTER_PRE_MEETING_SETTING":
            if detect_pre_meeting_settings(resumed.data):
                await self._click_final_join_or_fail(ctx, state, resumed, handle, meeting_data, step)
                return
            await self._verify_join_result(ctx, state, handle, meeting_data)
            return
        if resume_point in {"AFTER_CLICK_JOIN_MEETING", "AFTER_TYPE_MEETING_CODE", "SNAPSHOT_MAIN_WINDOW", "AFTER_LOGIN_CHECK"}:
            input_ref = select_edit_ref_by_keywords(resumed.data, MEETING_CODE_INPUT_KEYWORDS)
            if not input_ref and resume_point == "SNAPSHOT_MAIN_WINDOW":
                join_ref = select_interactable_ref_by_keywords(resumed.data, JOIN_ENTRY_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
                if join_ref:
                    allow_inferred = join_ref.get("candidate_source") == "control_tree_inferred"
                    clicked = await state.tool("desktop_click_ref", desktop_click_ref(join_ref["ref"], join_ref["snapshot_id"], allow_inferred=allow_inferred))
                    if clicked.status == "success":
                        await asyncio.sleep(1)
                        resumed = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
                        input_ref = select_edit_ref_by_keywords(resumed.data, MEETING_CODE_INPUT_KEYWORDS)
            if not input_ref:
                await self._resume_failed(ctx, resumed, meeting_data, "MEETING_CODE_INPUT_NOT_FOUND", "继续执行后仍未找到会议码输入框", step)
                return
            if not meeting_code:
                await self._resume_failed(ctx, resumed, meeting_data, "MISSING_MEETING_CODE", "继续执行时缺少会议码，无法恢复入会流程", step)
                return
            typed = await state.tool(
                "desktop_type_ref",
                desktop_type_ref(input_ref["ref"], input_ref["snapshot_id"], meeting_code, clear=True, app_name="tencent_meeting", input_purpose="meeting_code"),
            )
            if await self._fail_if_needed(ctx, state, typed, meeting_data, step):
                return
            after_type = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
            name_ref = select_display_name_input_ref(after_type.data)
            if name_ref:
                current_value = str(name_ref.get("value") or "").strip()
                if display_name:
                    typed_name = await state.tool("desktop_type_ref", desktop_type_ref(name_ref["ref"], name_ref["snapshot_id"], display_name, clear=True, app_name="tencent_meeting", input_purpose="display_name"))
                    if await self._fail_if_needed(ctx, state, typed_name, meeting_data, step):
                        return
                elif not current_value:
                    await self._resume_failed(ctx, after_type, meeting_data, "DISPLAY_NAME_INPUT_REQUIRED", "继续执行后检测到入会名称为空，恢复流程不再重复请求人工确认", step)
                    return
            after_name = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
            if detect_pre_meeting_settings(after_name.data):
                final_join = select_interactable_ref_by_keywords(after_name.data, FINAL_JOIN_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
                if not final_join:
                    await self._resume_failed(ctx, after_name, meeting_data, "PRE_MEETING_SETTING_UNRESOLVED", "继续执行后检测到会前设置页，但未找到最终加入按钮", step)
                    return
                allow_inferred = final_join.get("candidate_source") == "control_tree_inferred"
                clicked_pre = await state.tool("desktop_click_ref", desktop_click_ref(final_join["ref"], final_join["snapshot_id"], allow_inferred=allow_inferred))
                if await self._fail_if_needed(ctx, state, clicked_pre, meeting_data, step):
                    return
                await asyncio.sleep(2)
                await self._verify_join_result(ctx, state, handle, meeting_data)
                return
            await self._click_final_join_or_fail(ctx, state, after_name, handle, meeting_data, step)
            return

        await self._resume_failed(ctx, resumed, meeting_data, "UNKNOWN_RESUME_POINT", f"不支持的恢复点：{resume_point}", step)

    async def _click_final_join_or_fail(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, handle: int | None, meeting_data: dict[str, Any], step: int) -> None:
        final_join = select_interactable_ref_by_keywords(snapshot.data, FINAL_JOIN_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
        if not final_join:
            await self._resume_failed(ctx, snapshot, meeting_data, "CONFIRM_JOIN_NOT_FOUND", "继续执行后仍未找到最终加入按钮", step)
            return
        allow_inferred = final_join.get("candidate_source") == "control_tree_inferred"
        clicked = await state.tool("desktop_click_ref", desktop_click_ref(final_join["ref"], final_join["snapshot_id"], allow_inferred=allow_inferred))
        if await self._fail_if_needed(ctx, state, clicked, meeting_data, step):
            return
        await asyncio.sleep(2)
        await self._verify_join_result(ctx, state, handle, meeting_data)

    async def _resume_failed(self, ctx: SkillContext, snapshot: ToolResult, meeting_data: dict[str, Any], code: str, message: str, step: int) -> None:
        meeting_data["current_state"] = code
        meeting_data["entered_meeting"] = False
        meeting_data["need_user_action"] = True
        error = {"code": code, "internal_code": code, "detail": message, "suggestion": "请重新发起任务，或在电脑端确认腾讯会议当前界面"}
        await ctx.reporter.send_task_complete("failed", message, self._observation(ctx, snapshot, meeting_data, error), total_steps=step)

    async def _fail_if_needed(self, ctx: SkillContext, state: "_MeetingSkillState", result: ToolResult, meeting_data: dict[str, Any], step: int) -> bool:
        if await state.maybe_break(result, meeting_data):
            return True
        if result.status == "success":
            return False
        await ctx.reporter.send_task_complete("failed", result.message, self._observation(ctx, result, meeting_data, result.error), total_steps=step)
        return True

    async def _complete_error(self, ctx: SkillContext, state: "_MeetingSkillState", message: str, code: str, detail: str, suggestion: str, meeting_data: dict[str, Any], step: int) -> None:
        error = {"code": code, "internal_code": code, "detail": detail, "suggestion": suggestion}
        observation = ctx.reporter.build_observation(data={"meeting": meeting_data}, error=error)
        observation["level"] = "full"
        await state.step(step, "解析会议码", "failed", message)
        await ctx.reporter.send_task_complete("failed", message, observation, total_steps=step)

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
        verified = after_page in {"join", "pre_meeting", "in_meeting"} or any(candidate.get("candidate_type") == "meeting_code_input" for candidate in after_desktop.get("meeting_candidates") or [])
        url_scheme.update(
            {
                "before_snapshot_id": before_desktop.get("snapshot_id"),
                "after_snapshot_id": after_desktop.get("snapshot_id"),
                "before_window_title": before_desktop.get("window_title"),
                "after_window_title": after_desktop.get("window_title"),
                "page_changed": before_page != after_page,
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
                "detail": "URL Scheme 尝试后页面未进入加入页/会前页/会议页",
                "suggestion": "请进入 human_confirmation_required，由用户在电脑端处理",
            }
        return launched


class _MeetingSkillState:
    def __init__(self, ctx: SkillContext, total_steps: int) -> None:
        self.ctx = ctx
        self.total_steps = total_steps
        self.tool_calls = 0

    async def step(self, index: int, name: str, status: str, message: str, snapshot: ToolResult | None = None) -> None:
        await self.ctx.reporter.send_step_update(
            index,
            name,
            status,
            message,
            progress={"current_step": index, "estimated_total_steps": self.total_steps, "percentage": int(index / self.total_steps * 100)},
            screenshot_thumbnail=(snapshot.observation or {}).get("screenshot_thumbnail") if snapshot else None,
        )

    async def tool(self, name: str, result_or_coro) -> ToolResult:
        self.tool_calls += 1
        result = await result_or_coro if hasattr(result_or_coro, "__await__") else result_or_coro
        return result

    async def maybe_break(self, result: ToolResult, meeting_data: dict[str, Any]) -> bool:
        if self.tool_calls <= MAX_TOOL_CALLS:
            return False
        error = {
            "code": "CIRCUIT_BREAKER",
            "internal_code": "MAX_STEPS_EXCEEDED",
            "detail": f"Meeting Skill tool_calls={self.tool_calls}",
            "suggestion": "请用户确认是否继续，或取消任务",
        }
        observation = self.ctx.reporter.build_observation(data={**(result.data or {}), "meeting": meeting_data}, error=error, screenshot_thumbnail=result.observation.get("screenshot_thumbnail"))
        observation["level"] = "full"
        await self.ctx.reporter.websocket_client.send_json(
            {
                "type": "circuit_breaker",
                "task_id": self.ctx.task_id,
                "skill_name": self.ctx.skill_name,
                "reason": "MAX_STEPS_EXCEEDED",
                "message": "腾讯会议任务执行步骤过多，已暂停等待人工确认",
                "pause_context": {"last_error": error, "resume_point": "SNAPSHOT_MAIN_WINDOW"},
                "observation": observation,
            }
        )
        return True
