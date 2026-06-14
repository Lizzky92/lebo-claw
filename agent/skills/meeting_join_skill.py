from __future__ import annotations

import asyncio
import re
from typing import Any

from skills.base import BaseSkill
from skills.context import SkillContext
from skills.meeting_common import (
    FINAL_JOIN_KEYWORDS,
    JOIN_ENTRY_KEYWORDS,
    MEETING_CODE_INPUT_KEYWORDS,
    build_human_confirmation_required,
    build_manual_completion_required,
    build_warning,
    detect_abnormal_meeting_snapshot,
    detect_cef_like_surface,
    detect_login_required,
    detect_permission_required,
    detect_pre_meeting_settings,
    detect_url_scheme_protocol_dialog,
    ensure_tencent_meeting_ready,
    latest_snapshot_window_handle,
    mask_meeting_code,
    sanitize_display_name,
    select_display_name_input_ref,
    select_edit_ref_by_keywords,
    select_interactable_ref_by_keywords,
    snapshot_tencent_meeting,
    validate_meeting_code,
)
from tools.desktop.desktop_tools import desktop_click_ref, desktop_type_ref
from tools.desktop.desktop_url_scheme import build_registered_meeting_url, launch_meeting_url_scheme
from tools.desktop.desktop_verify import verify_meeting_entered
from tools.tool_result import ToolResult


TOTAL_STEPS = 12
MAX_TOOL_CALLS = 15
MASKED_MEETING_CODE_RE = re.compile(r"^<meeting_code:\d+ digits>$")


class MeetingJoinSkill(BaseSkill):
    name = "Meeting_Join_Skill"

    async def run(self, ctx: SkillContext) -> None:
        state = _MeetingSkillState(ctx, TOTAL_STEPS)
        raw_code = ctx.params.get("meeting_code")
        meeting_code = str(raw_code or "").strip()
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
        if MASKED_MEETING_CODE_RE.fullmatch(meeting_code):
            await self._complete_error(
                ctx,
                state,
                "会议码参数已被脱敏占位符污染，无法执行自动入会。请重新发起任务并传入真实数字会议码。",
                "INVALID_MEETING_CODE_SANITIZED_PARAM",
                "meeting_code param contains a sanitized placeholder instead of real digits",
                "请检查日志脱敏链路，确保只在展示层脱敏，不要污染 skill_call params",
                meeting_data,
                1,
            )
            return
        if not valid:
            await self._complete_error(ctx, state, "会议码格式无效，请重新输入 4-15 位数字会议码", "INVALID_MEETING_CODE", "Meeting code must be 4-15 digits", "请用户重新输入会议码", meeting_data, 1)
            return
        await state.step(1, "解析会议码", "done", "会议码已校验")

        ready = await state.tool("ensure_tencent_meeting_ready", ensure_tencent_meeting_ready())
        await state.step(2, "查找腾讯会议", "done" if ready.status == "success" else "failed", ready.message)
        if await self._fail_if_needed(ctx, state, ready, meeting_data, 2):
            return
        handle = ready.data.get("window_handle")

        await state.step(3, "识别腾讯会议窗口", "running", "正在等待腾讯会议界面稳定并获取截图")
        snapshot = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
        await state.step(3, "识别腾讯会议窗口", "done" if snapshot.status == "success" else "failed", snapshot.message, snapshot=snapshot)
        if await self._fail_if_needed(ctx, state, snapshot, meeting_data, 3):
            return
        handle = latest_snapshot_window_handle(snapshot, handle)
        if await self._handle_human_blockers(ctx, state, snapshot, handle, meeting_data, "AFTER_LOGIN_CHECK", 3):
            return
        if detect_abnormal_meeting_snapshot(snapshot):
            recovered = await self._try_url_scheme_or_human(ctx, state, snapshot, handle, meeting_code, display_name, meeting_data)
            if recovered is None:
                return
            snapshot = recovered
            handle = latest_snapshot_window_handle(snapshot, handle)

        join_ref = select_interactable_ref_by_keywords(snapshot.data, JOIN_ENTRY_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
        if not join_ref:
            recovered = await self._try_url_scheme_or_human(ctx, state, snapshot, handle, meeting_code, display_name, meeting_data)
            if recovered is None:
                return
            snapshot = recovered
            handle = latest_snapshot_window_handle(snapshot, handle)
        else:
            await state.step(4, "识别加入会议入口", "done", f"已选择加入会议入口 ref={join_ref['ref']}")
            allow_inferred = join_ref.get("candidate_source") == "control_tree_inferred"
            clicked = await state.tool("desktop_click_ref", desktop_click_ref(join_ref["ref"], join_ref["snapshot_id"], allow_inferred=allow_inferred))
            await state.step(5, "点击加入会议", "done" if clicked.status == "success" else "failed", clicked.message)
            if await self._fail_if_needed(ctx, state, clicked, meeting_data, 5):
                return
            meeting_data["current_state"] = "JOIN_ENTRY_CLICKED"
            await asyncio.sleep(1)
            await state.step(6, "识别会议码输入框", "running", "正在重新获取加入会议页面")
            snapshot = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
            await state.step(6, "识别会议码输入框", "running", "正在识别会议码输入框", snapshot=snapshot)
            if await self._fail_if_needed(ctx, state, snapshot, meeting_data, 6):
                return
            handle = latest_snapshot_window_handle(snapshot, handle)

        input_ref = select_edit_ref_by_keywords(snapshot.data, MEETING_CODE_INPUT_KEYWORDS)
        if not input_ref:
            if detect_cef_like_surface(snapshot.data):
                await self._manual_completion_required(
                    ctx,
                    state,
                    snapshot,
                    "MEETING_CODE_INPUT_NOT_EXPOSED",
                    "已尝试进入腾讯会议加入流程，但会议号输入框仍未暴露给 UIA/Win32。Phase 6 不能通过截图/OCR/坐标继续自动输入，请在电脑端手动完成入会后点击验证结果。",
                    "VERIFY_MANUAL_COMPLETION",
                    meeting_data,
                    6,
                    previous_safe_checkpoint="SNAPSHOT_JOIN_PAGE",
                    error={
                        "code": "MEETING_CODE_INPUT_NOT_EXPOSED",
                        "internal_code": "MEETING_CODE_INPUT_NOT_EXPOSED",
                        "detail": "腾讯会议界面仍是黑盒控件或未暴露安全可操作输入框",
                        "suggestion": "请用户手动完成入会；Agent 仅验证最终是否进入会议/等候室",
                    },
                )
            else:
                await self._need_human(
                    ctx,
                    state,
                    snapshot,
                    "MEETING_CODE_INPUT_NOT_FOUND",
                    "已进入加入会议流程，但未能识别会议号输入框。请在电脑端点击会议号输入框后继续。",
                    "AFTER_CLICK_JOIN_MEETING",
                    meeting_data,
                    6,
                    previous_safe_checkpoint="SNAPSHOT_JOIN_PAGE",
                )
            return
        await state.step(6, "识别会议码输入框", "done", f"已选择会议码输入框 ref={input_ref['ref']}")

        typed = await state.tool(
            "desktop_type_ref",
            desktop_type_ref(input_ref["ref"], input_ref["snapshot_id"], meeting_code, clear=True, app_name="tencent_meeting", input_purpose="meeting_code"),
        )
        await state.step(7, "输入会议码", "done" if typed.status == "success" else "failed", "已输入会议码" if typed.status == "success" else typed.message)
        if await self._fail_if_needed(ctx, state, typed, meeting_data, 7):
            return
        meeting_data["current_state"] = "MEETING_CODE_TYPED"

        snapshot = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
        if await self._fail_if_needed(ctx, state, snapshot, meeting_data, 8):
            return
        handle = latest_snapshot_window_handle(snapshot, handle)
        if await self._handle_display_name(ctx, state, snapshot, handle, display_name, meeting_data):
            return
        snapshot = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
        handle = latest_snapshot_window_handle(snapshot, handle)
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
        if detect_cef_like_surface(snapshot.data):
            try:
                url, probe = build_registered_meeting_url("join", meeting_code=meeting_code, display_name=display_name)
            except ValueError:
                url, probe = None, {"checked_schemes": [], "registered_schemes": [], "selected_scheme": None}
            if url:
                try:
                    launched = await state.tool("launch_meeting_url_scheme", asyncio.wait_for(launch_meeting_url_scheme(url), timeout=3))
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
                await state.step(4, "URL Scheme 降级", "done" if launched.status == "success" else "failed", launched.message)
                await asyncio.sleep(2)
                try:
                    after_scheme = await state.tool("desktop_snapshot", asyncio.wait_for(snapshot_tencent_meeting(handle, include_screenshot=True), timeout=6))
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
                if launched.status == "success":
                    return after_scheme
                blocker = detect_url_scheme_protocol_dialog(after_scheme.data)
                if blocker:
                    await self._need_human(ctx, state, after_scheme, blocker["code"], blocker["detail"], "SNAPSHOT_MAIN_WINDOW", meeting_data, 4, error=blocker)
                    return None
                await self._manual_completion_required(
                    ctx,
                    state,
                    after_scheme,
                    launched.error.get("code", "URL_SCHEME_NOT_EFFECTIVE") if launched.error else "URL_SCHEME_NOT_EFFECTIVE",
                    "已打开腾讯会议，但 URL Scheme 未能进入加入会议页，且腾讯会议内部按钮未暴露给 UIA/Win32。Phase 6 无法继续自动点击，请在电脑端手动完成入会后点击验证结果。",
                    "VERIFY_MANUAL_COMPLETION",
                    meeting_data,
                    4,
                    error=launched.error,
                )
                return None
            error = {
                "code": "URL_SCHEME_NOT_REGISTERED",
                "internal_code": "URL_SCHEME_NOT_REGISTERED",
                "detail": "HKCR\\wemeet 和 HKCR\\wemeetapp 均未发现可用 open command，已跳过 os.startfile",
                "suggestion": "请在电脑端手动完成入会后点击验证结果",
            }
            meeting_data["url_scheme"] = probe
            await self._manual_completion_required(ctx, state, snapshot, "URL_SCHEME_NOT_REGISTERED", "Tencent Meeting URL Scheme 未注册，且腾讯会议内部按钮未暴露给 UIA/Win32。Phase 6 无法继续自动点击，请在电脑端手动完成入会后点击验证结果。", "VERIFY_MANUAL_COMPLETION", meeting_data, 4, error=error)
            return None
        reason = "CEF_LIKE_SURFACE_DETECTED" if detect_cef_like_surface(snapshot.data) else "JOIN_ENTRY_NOT_FOUND"
        if reason == "CEF_LIKE_SURFACE_DETECTED":
            await self._manual_completion_required(
                ctx,
                state,
                snapshot,
                reason,
                "已打开腾讯会议，但内部按钮未暴露给 UIA/Win32，无法自动点击“加入会议”。Phase 6 不使用截图/OCR/坐标作为主流程，请在电脑端手动完成入会后点击验证结果。",
                "VERIFY_MANUAL_COMPLETION",
                meeting_data,
                4,
                error={
                    "code": reason,
                    "internal_code": reason,
                    "detail": "腾讯会议只暴露窗口外壳，未发现可安全操作的业务候选控件",
                    "suggestion": "请用户手动完成入会；Agent 仅验证最终是否进入会议/等候室",
                },
            )
            return None
        message = "已打开腾讯会议，但未能识别“加入会议”入口。请在电脑端点击“加入会议”后继续。"
        await self._need_human(ctx, state, snapshot, reason, message, "AFTER_CLICK_JOIN_MEETING", meeting_data, 4)
        return None

    async def _handle_human_blockers(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, handle: int | None, meeting_data: dict[str, Any], resume_point: str, step: int) -> bool:
        blocker = detect_url_scheme_protocol_dialog(snapshot.data) or detect_login_required(snapshot.data) or detect_permission_required(snapshot.data)
        if not blocker:
            return False
        await self._need_human(ctx, state, snapshot, blocker["code"], blocker["detail"], resume_point, meeting_data, step, error=blocker)
        return True

    async def _need_human(
        self,
        ctx: SkillContext,
        state: "_MeetingSkillState",
        snapshot: ToolResult,
        reason: str,
        message: str,
        resume_point: str,
        meeting_data: dict[str, Any],
        step: int,
        error: dict[str, str] | None = None,
        previous_safe_checkpoint: str = "SNAPSHOT_MAIN_WINDOW",
    ) -> None:
        meeting_data["need_user_action"] = True
        response = await build_human_confirmation_required(ctx, reason=reason, message=message, resume_point=resume_point, previous_safe_checkpoint=previous_safe_checkpoint, snapshot=snapshot, error=error)
        if not response:
            await ctx.reporter.send_task_complete("failed", "等待人工确认超时", self._observation(ctx, snapshot, meeting_data, {"code": "TIMEOUT", "internal_code": "HUMAN_CONFIRMATION_TIMEOUT", "detail": message, "suggestion": "请重新发起任务"}), total_steps=step)
            return
        if response.get("selected_option") == "cancel":
            await ctx.reporter.send_task_complete("cancelled", "用户已取消加入腾讯会议", self._observation(ctx, snapshot, meeting_data, {"code": "USER_CANCELLED", "detail": "用户取消任务", "suggestion": "如需继续请重新发起任务"}), total_steps=step)
            return
        state.resume_continue_count += 1
        await self._resume_after_human(ctx, state, snapshot, resume_point, meeting_data, step)

    async def _manual_completion_required(
        self,
        ctx: SkillContext,
        state: "_MeetingSkillState",
        snapshot: ToolResult,
        reason: str,
        message: str,
        resume_point: str,
        meeting_data: dict[str, Any],
        step: int,
        error: dict[str, str] | None = None,
        previous_safe_checkpoint: str = "SNAPSHOT_MAIN_WINDOW",
    ) -> None:
        meeting_data["need_user_action"] = True
        meeting_data["current_state"] = reason
        response = await build_manual_completion_required(ctx, reason=reason, message=message, resume_point=resume_point, previous_safe_checkpoint=previous_safe_checkpoint, snapshot=snapshot, error=error)
        if not response:
            await ctx.reporter.send_task_complete("failed", "等待用户手动完成超时", self._observation(ctx, snapshot, meeting_data, {"code": "TIMEOUT", "internal_code": "MANUAL_COMPLETION_TIMEOUT", "detail": message, "suggestion": "请重新发起任务，或在电脑端手动完成"}), total_steps=step)
            return
        if response.get("selected_option") == "cancel":
            await ctx.reporter.send_task_complete("cancelled", "用户已取消加入腾讯会议", self._observation(ctx, snapshot, meeting_data, {"code": "USER_CANCELLED", "detail": "用户取消任务", "suggestion": "如需继续请重新发起任务"}), total_steps=step)
            return
        await self._verify_manual_completion(
            ctx,
            state,
            meeting_data,
            step,
            known_window_handle=latest_snapshot_window_handle(snapshot),
        )

    async def _verify_manual_completion(
        self,
        ctx: SkillContext,
        state: "_MeetingSkillState",
        meeting_data: dict[str, Any],
        step: int,
        known_window_handle: int | None = None,
    ) -> None:
        await state.step(step, "验证手动完成结果", "running", "正在验证是否已进入腾讯会议或等候室")
        if known_window_handle:
            verify = await state.tool(
                "verify_meeting_entered",
                verify_meeting_entered(window_handle=known_window_handle, timeout_ms=7000),
            )
            state_name = verify.data.get("meeting_state") or ("TIMEOUT" if verify.status == "timeout" else "UNKNOWN")
            if state_name in {"JOINED", "WAITING_ROOM", "PRE_MEETING_SETTING"}:
                await self._complete_manual_verification(ctx, state, verify, meeting_data, step, state_name)
                return
            if verify.error and verify.error.get("code") == "WINDOW_HANDLE_INVALID":
                meeting_data["manual_verify_direct"] = {
                    "attempted": True,
                    "window_handle": known_window_handle,
                    "status": "window_handle_invalid",
                }
            else:
                meeting_data["manual_verify_direct"] = {
                    "attempted": True,
                    "window_handle": known_window_handle,
                    "status": verify.status,
                    "meeting_state": state_name,
                }
            if state_name in {"TIMEOUT", "UNKNOWN"}:
                meeting_data["manual_verify_reacquire_required"] = True
                await state.step(step, "验证手动完成结果", "running", "已知窗口未能确认结果，正在重新定位腾讯会议窗口")
        try:
            ready = await state.tool("ensure_tencent_meeting_ready", asyncio.wait_for(ensure_tencent_meeting_ready(timeout_ms=10000), timeout=12))
        except asyncio.TimeoutError:
            ready = ToolResult(
                "timeout",
                "验证手动完成时未找到腾讯会议窗口",
                data={},
                error={
                    "code": "MEETING_WINDOW_NOT_FOUND_AFTER_MANUAL_COMPLETION",
                    "internal_code": "MEETING_WINDOW_REACQUIRE_TIMEOUT",
                    "detail": "用户手动处理后 12 秒内未能重新定位腾讯会议窗口",
                    "suggestion": "请确认腾讯会议窗口已打开并处于前台后重新发起任务",
                },
            )
        if ready.status != "success":
            meeting_data["manual_verify_reacquired"] = {
                "attempted": True,
                "window_handle": None,
                "status": ready.status,
                "error": ready.error,
            }
            await state.step(step, "重新定位腾讯会议窗口", "warning", ready.message, snapshot=ready)
            ready_error = ready.error or {}
            await self._complete_manual_attestation_unverified(
                ctx,
                state,
                ready,
                meeting_data,
                step,
                ready_error.get("internal_code") or ready_error.get("code") or "REACQUIRE_WINDOW_FAILED",
                "用户已确认手动完成入会，但 Agent 重新定位腾讯会议窗口失败；任务按用户确认完成但未验证结束。",
            )
            return
        handle = ready.data.get("window_handle")
        verify = await state.tool("verify_meeting_entered", verify_meeting_entered(window_handle=handle, timeout_ms=5000))
        state_name = verify.data.get("meeting_state") or ("TIMEOUT" if verify.status == "timeout" else "UNKNOWN")
        if state_name in {"JOINED", "WAITING_ROOM", "PRE_MEETING_SETTING"}:
            await self._complete_manual_verification(ctx, state, verify, meeting_data, step, state_name)
            return
        if state_name in {"TIMEOUT", "UNKNOWN"}:
            meeting_data["manual_verify_reacquired"] = {
                "attempted": True,
                "window_handle": handle,
                "status": verify.status,
                "meeting_state": state_name,
            }
            await self._complete_manual_attestation_unverified(
                ctx,
                state,
                verify,
                meeting_data,
                step,
                "REACQUIRED_VERIFY_TIMEOUT" if state_name == "TIMEOUT" else "REACQUIRED_VERIFY_UNKNOWN",
                "用户已确认手动完成入会，但 Agent 重新定位腾讯会议窗口后仍未得到明确结构化状态；任务按用户确认完成但未验证结束。",
            )
            return
        error = {
            "code": "MANUAL_COMPLETION_NOT_VERIFIED",
            "internal_code": state_name,
            "detail": "用户确认手动完成后，Agent 未检测到会议中、等候室或会前设置页",
            "suggestion": "请在电脑端手动完成入会，或重新发起任务",
        }
        meeting_data["current_state"] = "MANUAL_COMPLETION_NOT_VERIFIED"
        meeting_data["entered_meeting"] = False
        meeting_data["need_user_action"] = True
        await state.step(step, "验证手动完成结果", "failed", "未能验证手动入会成功", snapshot=verify)
        await ctx.reporter.send_task_complete("failed", "未能验证手动入会成功", self._observation(ctx, verify, meeting_data, error), total_steps=step)

    async def _complete_manual_verification(
        self,
        ctx: SkillContext,
        state: "_MeetingSkillState",
        verify: ToolResult,
        meeting_data: dict[str, Any],
        step: int,
        state_name: str,
    ) -> None:
        meeting_data["current_state"] = state_name
        meeting_data["entered_meeting"] = state_name in {"JOINED", "WAITING_ROOM"}
        meeting_data["need_user_action"] = state_name == "PRE_MEETING_SETTING"
        await state.step(step, "验证手动完成结果", "done", verify.message, snapshot=verify)
        message = "已验证用户手动完成入会" if state_name in {"JOINED", "WAITING_ROOM"} else "已验证用户进入会前设置页，需要用户继续确认音视频设置"
        await ctx.reporter.send_task_complete("success", message, self._observation(ctx, verify, meeting_data, None), total_steps=step)

    async def _complete_manual_attestation_unverified(
        self,
        ctx: SkillContext,
        state: "_MeetingSkillState",
        verify: ToolResult,
        meeting_data: dict[str, Any],
        step: int,
        internal_code: str,
        detail: str,
    ) -> None:
        meeting_data["current_state"] = "MANUAL_COMPLETION_USER_CONFIRMED_UNVERIFIED"
        meeting_data["entered_meeting"] = False
        meeting_data["need_user_action"] = False
        meeting_data["user_attested_completion"] = True
        meeting_data["verification_status"] = "user_confirmed_unverified"
        await state.step(step, "验证手动完成结果", "done", "用户已确认手动完成，自动验证受桌面控件限制未能完成", snapshot=verify)
        observation = self._observation(
            ctx,
            verify,
            meeting_data,
            {
                "code": "MANUAL_COMPLETION_USER_CONFIRMED_UNVERIFIED",
                "internal_code": internal_code,
                "detail": detail,
                "suggestion": "Phase 6 不使用截图/OCR/坐标继续确认；如需强验证，请使用腾讯会议控件探测或重新发起任务",
            },
        )
        await ctx.reporter.send_task_complete("partial_success", "用户已确认手动完成入会，但 Agent 未能自动验证结果", observation, total_steps=step)

    async def _resume_after_human(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, resume_point: str, meeting_data: dict[str, Any], step: int) -> None:
        meeting_code = str(ctx.params.get("meeting_code") or "").strip()
        display_name = sanitize_display_name(ctx.params.get("display_name"))
        if resume_point == "VERIFY_MANUAL_COMPLETION":
            await self._verify_manual_completion(
                ctx,
                state,
                meeting_data,
                step,
                known_window_handle=latest_snapshot_window_handle(snapshot),
            )
            return

        known_window_handle = latest_snapshot_window_handle(snapshot)
        if known_window_handle:
            verify_direct = await state.tool(
                "verify_meeting_entered",
                verify_meeting_entered(window_handle=known_window_handle, timeout_ms=5000),
            )
            direct_state = verify_direct.data.get("meeting_state") or ("TIMEOUT" if verify_direct.status == "timeout" else "UNKNOWN")
            if direct_state in {"JOINED", "WAITING_ROOM", "PRE_MEETING_SETTING"}:
                await self._complete_manual_verification(ctx, state, verify_direct, meeting_data, step, direct_state)
                return
            meeting_data["resume_direct_verify"] = {
                "attempted": True,
                "window_handle": known_window_handle,
                "status": verify_direct.status,
                "meeting_state": direct_state,
            }

        await state.step(step, "继续执行", "running", "已收到人工确认，正在重新定位腾讯会议窗口")
        try:
            ready = await state.tool("ensure_tencent_meeting_ready", asyncio.wait_for(ensure_tencent_meeting_ready(timeout_ms=10000), timeout=12))
        except asyncio.TimeoutError:
            ready = ToolResult(
                "timeout",
                "继续执行后重新查找腾讯会议窗口超时",
                data={},
                error={
                    "code": "MEETING_WINDOW_NOT_FOUND_AFTER_CONTINUE",
                    "internal_code": "MEETING_WINDOW_REACQUIRE_TIMEOUT",
                    "detail": "人工确认后 12 秒内未能重新定位腾讯会议窗口",
                    "suggestion": "请确认腾讯会议窗口已打开并处于前台后再次点击继续，或取消任务",
                },
            )
        await state.step(step, "重新定位腾讯会议窗口", "done" if ready.status == "success" else "failed", ready.message)
        if ready.status != "success":
            await self._resume_failed(ctx, state, ready, meeting_data, ready.error.get("code", "MEETING_WINDOW_CLOSED") if ready.error else "MEETING_WINDOW_CLOSED", "继续执行后未找到可用的腾讯会议窗口", resume_point, step)
            return

        handle = ready.data.get("window_handle")
        await state.step(step, "人工处理后重新 snapshot", "running", "正在获取最新腾讯会议窗口截图")
        try:
            resumed = await state.tool("desktop_snapshot", asyncio.wait_for(snapshot_tencent_meeting(handle, include_screenshot=True), timeout=20))
        except asyncio.TimeoutError:
            resumed = ToolResult(
                "timeout",
                "继续执行后重新识别腾讯会议窗口超时",
                data={"desktop": {"window_handle": handle}},
                error={
                    "code": "TIMEOUT",
                    "internal_code": "RESUME_SNAPSHOT_TIMEOUT",
                    "detail": "人工确认后 desktop_snapshot 超过 20 秒",
                    "suggestion": "请确认腾讯会议窗口已稳定后再次点击继续，或取消任务",
                },
            )
        await state.step(step, "人工处理后重新 snapshot", "done" if resumed.status == "success" else "failed", resumed.message, snapshot=resumed)
        if resumed.error and resumed.error.get("code") == "WINDOW_HANDLE_INVALID":
            await self._resume_failed(ctx, state, resumed, meeting_data, "MEETING_WINDOW_HANDLE_INVALID", "继续执行后腾讯会议窗口句柄已失效", resume_point, step)
            return
        if await self._fail_if_needed(ctx, state, resumed, meeting_data, step):
            return
        handle = latest_snapshot_window_handle(resumed, handle)

        verify_after_human = await state.tool("verify_meeting_entered", verify_meeting_entered(window_handle=handle, timeout_ms=3000))
        state_name = verify_after_human.data.get("meeting_state") or ("TIMEOUT" if verify_after_human.status == "timeout" else "UNKNOWN")
        if state_name in {"JOINED", "WAITING_ROOM", "PRE_MEETING_SETTING"}:
            meeting_data["current_state"] = state_name
            meeting_data["entered_meeting"] = state_name in {"JOINED", "WAITING_ROOM"}
            meeting_data["need_user_action"] = state_name == "PRE_MEETING_SETTING"
            message = "用户处理后已检测到腾讯会议会议中或等候室" if state_name in {"JOINED", "WAITING_ROOM"} else "用户处理后已进入会前设置页，需要用户继续确认音视频设置"
            await ctx.reporter.send_task_complete("success", message, self._observation(ctx, verify_after_human, meeting_data, None), total_steps=step)
            return
        if state_name in {"MEETING_PASSWORD_REQUIRED", "LOGIN_REQUIRED", "PERMISSION_REQUIRED"} and resume_point != "AFTER_PERMISSION_CONFIRM":
            await self._need_human(ctx, state, verify_after_human, state_name, verify_after_human.message, "AFTER_PERMISSION_CONFIRM", meeting_data, step, error=verify_after_human.error)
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
                        handle = latest_snapshot_window_handle(resumed, handle)
                        input_ref = select_edit_ref_by_keywords(resumed.data, MEETING_CODE_INPUT_KEYWORDS)
            if not input_ref:
                if detect_cef_like_surface(resumed.data):
                    error = {
                        "code": "MEETING_CODE_INPUT_NOT_EXPOSED",
                        "internal_code": "MEETING_CODE_INPUT_NOT_EXPOSED",
                        "detail": "继续执行后腾讯会议仍只暴露黑盒窗口，未发现会议码输入框",
                        "suggestion": "请用户手动完成入会；Agent 仅验证最终是否进入会议/等候室",
                    }
                    await self._manual_completion_required(ctx, state, resumed, "MEETING_CODE_INPUT_NOT_EXPOSED", "继续执行后仍无法识别会议码输入框。Phase 6 无法继续自动操作该黑盒界面，请在电脑端手动完成入会后点击验证结果。", "VERIFY_MANUAL_COMPLETION", meeting_data, step, error=error)
                    return
                await self._resume_failed(ctx, state, resumed, meeting_data, "MEETING_CODE_INPUT_NOT_FOUND", "继续执行后仍未找到会议码输入框", resume_point, step)
                return
            if not meeting_code:
                await self._resume_failed(ctx, state, resumed, meeting_data, "MISSING_MEETING_CODE", "继续执行时缺少会议码，无法恢复入会流程", resume_point, step)
                return
            typed = await state.tool(
                "desktop_type_ref",
                desktop_type_ref(input_ref["ref"], input_ref["snapshot_id"], meeting_code, clear=True, app_name="tencent_meeting", input_purpose="meeting_code"),
            )
            if await self._fail_if_needed(ctx, state, typed, meeting_data, step):
                return
            after_type = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
            handle = latest_snapshot_window_handle(after_type, handle)
            name_ref = select_display_name_input_ref(after_type.data)
            if name_ref:
                current_value = str(name_ref.get("value") or "").strip()
                if display_name:
                    typed_name = await state.tool("desktop_type_ref", desktop_type_ref(name_ref["ref"], name_ref["snapshot_id"], display_name, clear=True, app_name="tencent_meeting", input_purpose="display_name"))
                    if await self._fail_if_needed(ctx, state, typed_name, meeting_data, step):
                        return
                elif not current_value:
                    await self._resume_failed(ctx, state, after_type, meeting_data, "DISPLAY_NAME_INPUT_REQUIRED", "继续执行后检测到入会名称为空", "AFTER_DISPLAY_NAME_INPUT", step)
                    return
            after_name = await state.tool("desktop_snapshot", snapshot_tencent_meeting(handle, include_screenshot=True))
            handle = latest_snapshot_window_handle(after_name, handle)
            if detect_pre_meeting_settings(after_name.data):
                final_join = select_interactable_ref_by_keywords(after_name.data, FINAL_JOIN_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
                if not final_join:
                    await self._resume_failed(ctx, state, after_name, meeting_data, "PRE_MEETING_SETTING_UNRESOLVED", "继续执行后检测到会前设置页，但未找到最终加入按钮", "AFTER_PRE_MEETING_SETTING", step)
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

        await self._resume_failed(ctx, state, resumed, meeting_data, "UNKNOWN_RESUME_POINT", f"不支持的恢复点：{resume_point}", "SNAPSHOT_MAIN_WINDOW", step)

    async def _click_final_join_or_fail(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, handle: int | None, meeting_data: dict[str, Any], step: int) -> None:
        final_join = select_interactable_ref_by_keywords(snapshot.data, FINAL_JOIN_KEYWORDS, preferred_control_types={"Button", "ListItem", "Pane"})
        if not final_join:
            await self._resume_failed(ctx, state, snapshot, meeting_data, "CONFIRM_JOIN_NOT_FOUND", "继续执行后仍未找到最终加入按钮", "AFTER_TYPE_MEETING_CODE", step)
            return
        allow_inferred = final_join.get("candidate_source") == "control_tree_inferred"
        clicked = await state.tool("desktop_click_ref", desktop_click_ref(final_join["ref"], final_join["snapshot_id"], allow_inferred=allow_inferred))
        if await self._fail_if_needed(ctx, state, clicked, meeting_data, step):
            return
        await asyncio.sleep(2)
        await self._verify_join_result(ctx, state, handle, meeting_data)

    async def _resume_failed(self, ctx: SkillContext, state: "_MeetingSkillState", snapshot: ToolResult, meeting_data: dict[str, Any], code: str, message: str, resume_point: str, step: int) -> None:
        meeting_data["current_state"] = code
        meeting_data["entered_meeting"] = False
        meeting_data["need_user_action"] = True
        if state.resume_continue_count < 2:
            error = {"code": code, "internal_code": code, "detail": message, "suggestion": "请在电脑端确认腾讯会议当前界面后再次点击继续，或取消任务"}
            await self._need_human(ctx, state, snapshot, code, message, resume_point, meeting_data, step, error=error)
            return
        error = {"code": "RESUME_FAILED", "internal_code": code, "detail": message, "suggestion": "连续 2 次继续执行后仍无法恢复，请重新发起任务或在电脑端手动完成"}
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
        self.resume_continue_count = 0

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
