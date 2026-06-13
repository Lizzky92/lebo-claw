from __future__ import annotations

import asyncio
import time
from typing import Any

from skills.base import BaseSkill
from skills.context import SkillContext
from skills.meeting_common import snapshot_tencent_meeting
from tools.desktop.desktop_snapshot import desktop_snapshot
from tools.desktop.desktop_tools import (
    desktop_activate_window,
    desktop_launch_app,
    desktop_list_windows,
)
from tools.tool_result import ToolResult


TENCENT_MEETING_WINDOW_TITLE_KEYWORDS = [
    "腾讯会议",
    "Tencent Meeting",
    "WeMeet",
    "VooV Meeting",
]

LOGIN_KEYWORDS = [
    "登录",
    "请登录",
    "扫码登录",
    "微信登录",
    "账号登录",
    "手机号登录",
    "验证码登录",
    "Login",
    "Sign in",
    "QR Code",
    "Scan",
]

PERMISSION_KEYWORDS = [
    "麦克风权限",
    "摄像头权限",
    "屏幕录制权限",
    "权限",
    "Permission",
    "Microphone",
    "Camera",
]

MEETING_CANDIDATE_PATTERNS = {
    "join_meeting": {
        "name_contains": ["加入会议", "Join Meeting"],
        "weak_name_contains": ["加入", "Join"],
        "control_types": ["Button"],
        "exclude_name_contains": ["加入群", "加入团队", "Join Group", "Join Team"],
    },
    "quick_meeting": {
        "name_contains": ["快速会议", "Quick Meeting", "Start Meeting"],
        "weak_name_contains": ["快速", "Quick", "Start"],
        "control_types": ["Button"],
        "exclude_name_contains": ["快速设置", "Quick Settings"],
    },
    "schedule_meeting": {
        "name_contains": ["预定会议", "预约会议", "Schedule Meeting", "Schedule"],
        "weak_name_contains": ["预定", "预约", "Schedule"],
        "control_types": ["Button"],
        "exclude_name_contains": [],
    },
    "meeting_code_input": {
        "name_contains": ["会议号", "会议码", "Meeting ID", "Meeting Code"],
        "weak_name_contains": ["会议", "Meeting"],
        "control_types": ["Edit", "ComboBox"],
        "exclude_name_contains": ["验证码", "Verification Code", "Password", "密码", "OTP"],
    },
    "display_name_input": {
        "name_contains": ["您的名称", "入会名称", "姓名", "Name", "Display Name"],
        "weak_name_contains": ["名称", "Name"],
        "control_types": ["Edit", "ComboBox"],
        "exclude_name_contains": ["账号", "Account", "Password", "密码"],
    },
}

HUMAN_CONFIRMATION_TIMEOUT_MS = 120000
WINDOW_CHROME_NAME_TOKENS = (
    "最小化",
    "最大化",
    "还原",
    "关闭",
    "minimize",
    "maximize",
    "restore",
    "close",
)
WINDOW_CHROME_CONTROL_TYPES = {"Button", "TitleBar", "MenuBar", "Window"}
CANDIDATE_EMPTY_REASON = (
    "已识别腾讯会议窗口，但未发现加入会议/快速会议/预约会议/会议号等业务候选控件；"
    "可能是 Qt/CEF/Chromium 渲染未暴露给 UIA/Win32"
)


class TencentMeetingProbeSkill(BaseSkill):
    name = "TencentMeetingProbeSkill"

    async def run(self, ctx: SkillContext) -> None:
        total = 5

        listed = await self._step(ctx, 1, total, "枚举桌面窗口", "正在查找已打开的腾讯会议窗口", asyncio.to_thread(desktop_list_windows))
        if listed.status != "success":
            if await self._fail(ctx, listed, 1):
                return

        window = self._find_meeting_window(listed.data if listed.status == "success" else {})
        if not window:
            launch = await self._step(ctx, 2, total, "启动腾讯会议", "未发现已打开窗口，正在尝试启动腾讯会议", asyncio.to_thread(desktop_launch_app, "tencent_meeting"))
            if await self._fail(ctx, launch, 2):
                return
            wait = await self._wait_for_meeting_window(ctx, 3, total)
            if await self._fail(ctx, wait, 3):
                return
            window = wait.data.get("window") or {"title": wait.data.get("window_title"), "handle": wait.data.get("window_handle")}
        else:
            await ctx.reporter.send_step_update(
                step_index=2,
                step_name="复用腾讯会议窗口",
                status="done",
                message=f"已发现已打开窗口：{window.get('title')}",
                progress={"current_step": 2, "estimated_total_steps": total, "percentage": 40},
            )
            await ctx.reporter.send_step_update(
                step_index=3,
                step_name="等待腾讯会议窗口",
                status="done",
                message="已通过窗口枚举完成等待",
                progress={"current_step": 3, "estimated_total_steps": total, "percentage": 60},
            )

        handle = window.get("handle")
        activate = await self._step(ctx, 4, total, "激活腾讯会议窗口", "正在激活腾讯会议窗口", asyncio.to_thread(desktop_activate_window, window_handle=handle))
        if await self._fail(ctx, activate, 4):
            return

        snapshot = await self._step(ctx, 5, total, "腾讯会议 snapshot", "正在获取腾讯会议控件摘要", snapshot_tencent_meeting(handle, include_screenshot=True))
        if await self._fail(ctx, snapshot, 5):
            return

        human_reason = self._detect_human_blocker(snapshot.data)
        if human_reason:
            resumed = await self._request_human_then_snapshot(ctx, snapshot, handle, human_reason, total)
            if resumed is None:
                return
            snapshot = resumed

        final_snapshot, data = await self._build_probe_data(ctx, snapshot, handle)
        desktop = data.get("desktop") or {}
        observation = ctx.reporter.build_observation(
            data=data,
            screenshot_thumbnail=final_snapshot.observation.get("screenshot_thumbnail"),
        )
        observation["level"] = "full"
        observation["active_window_title"] = desktop.get("window_title")

        candidate_count = desktop.get("candidate_count", 0)
        if candidate_count:
            message = f"腾讯会议窗口识别完成，发现会议候选控件 {candidate_count} 个；ProbeSkill 只观察，不点击、不输入、不加入会议"
        elif desktop.get("summary", {}).get("cef_like_surface_detected"):
            message = "已识别腾讯会议窗口，但内部按钮疑似由 Qt/CEF/Chromium 渲染，UIA/Win32 未暴露可结构化识别的会议候选控件。"
        else:
            message = "已完成腾讯会议窗口探测，但未发现可结构化识别的会议候选控件"
        await ctx.reporter.send_task_complete(
            status="success",
            message=message,
            final_observation=observation,
            total_steps=total,
        )

    async def _build_probe_data(self, ctx: SkillContext, snapshot: ToolResult, handle: int | None) -> tuple[ToolResult, dict[str, Any]]:
        data = dict(snapshot.data)
        desktop = data.setdefault("desktop", {})
        desktop["meeting_candidates"] = self._meeting_candidates(desktop)
        desktop["candidate_count"] = len(desktop["meeting_candidates"])
        desktop["phase_boundary"] = "Phase 6 已支持加入和创建腾讯会议；预约会议将在后续阶段实现。"

        if self._business_controls_not_exposed(desktop) and desktop.get("backend") == "uia":
            win32_snapshot = await asyncio.to_thread(desktop_snapshot, window_handle=handle, include_screenshot=True, backend="win32")
            if win32_snapshot.status == "success":
                data = dict(win32_snapshot.data)
                desktop = data.setdefault("desktop", {})
                desktop.setdefault("fallbacks", []).append(
                    {"from": "uia", "to": "win32", "reason": "meeting_candidates empty or CEF-like surface", "source": "TencentMeetingProbeSkill"}
                )
                desktop["meeting_candidates"] = self._meeting_candidates(desktop)
                desktop["candidate_count"] = len(desktop["meeting_candidates"])
                desktop["phase_boundary"] = "Phase 6 已支持加入和创建腾讯会议；预约会议将在后续阶段实现。"
                snapshot = win32_snapshot

        desktop["summary"] = self._summary(desktop)
        if desktop["summary"].get("business_controls_not_exposed") and not desktop["meeting_candidates"]:
            desktop["warning"] = {
                "code": "CEF_LIKE_SURFACE_DETECTED" if desktop["summary"].get("cef_like_surface_detected") else "MEETING_CANDIDATES_EMPTY",
                "detail": CANDIDATE_EMPTY_REASON,
                "suggestion": "如需继续操作，请使用：加入腾讯会议，会议码123456；或：创建腾讯会议。",
            }
        return snapshot, data

    def _meeting_candidates(self, desktop: dict[str, Any]) -> list[dict[str, Any]]:
        controls = desktop.get("controls") or []
        candidates: list[dict[str, Any]] = []
        seen_refs: set[str] = set()
        for control in controls:
            ref = str(control.get("ref") or "")
            if ref in seen_refs:
                continue
            for candidate_type, pattern in MEETING_CANDIDATE_PATTERNS.items():
                matched = self._match_candidate(control, candidate_type, pattern)
                if matched:
                    candidates.append(matched)
                    seen_refs.add(ref)
                    break
        rank = {"high": 0, "medium": 1, "low": 2}
        type_rank = {"join_meeting": 0, "quick_meeting": 1, "schedule_meeting": 2, "meeting_code_input": 3, "display_name_input": 4}
        candidates.sort(key=lambda item: (rank.get(item["confidence"], 9), type_rank.get(item["candidate_type"], 9), 0 if item.get("auto_id") else 1))
        return candidates[:20]

    def _match_candidate(self, control: dict[str, Any], candidate_type: str, pattern: dict[str, Any]) -> dict[str, Any] | None:
        name = str(control.get("name") or "")
        control_type = str(control.get("control_type") or "")
        excludes = pattern["exclude_name_contains"]
        if any(token and token.lower() in name.lower() for token in excludes):
            return None
        if control.get("is_password") and candidate_type in {"meeting_code_input", "display_name_input"}:
            return None
        if control_type not in pattern["control_types"]:
            return None

        confidence = None
        matched_rule = None
        for token in pattern["name_contains"]:
            if token.lower() in name.lower():
                confidence = "high"
                matched_rule = f"candidate_type={candidate_type}; name_contains={token!r}; control_type={control_type}"
                break
        if not confidence:
            for token in pattern["weak_name_contains"]:
                if token.lower() in name.lower():
                    confidence = "medium"
                    matched_rule = f"candidate_type={candidate_type}; weak_name_contains={token!r}; control_type={control_type}"
                    break
        if not confidence:
            return None

        return {
            "candidate_type": candidate_type,
            "ref": control.get("ref"),
            "snapshot_id": control.get("snapshot_id"),
            "name": name,
            "control_type": control_type,
            "auto_id": control.get("auto_id"),
            "class_name": control.get("class_name"),
            "enabled": bool(control.get("enabled")),
            "visible": bool(control.get("visible")),
            "interactable": bool(control.get("interactable")),
            "editable": bool(control.get("editable")),
            "is_password": bool(control.get("is_password")),
            "confidence": confidence,
            "matched_rule": matched_rule,
            "exclude_checked": True,
            "source": control.get("source"),
            "bounding_box": control.get("bounding_box"),
        }

    async def _wait_for_meeting_window(self, ctx: SkillContext, index: int, total: int) -> ToolResult:
        timeout_ms = 15000
        interval_ms = 500
        start = time.perf_counter()
        deadline = start + timeout_ms / 1000
        attempt = 0
        keywords = list(TENCENT_MEETING_WINDOW_TITLE_KEYWORDS)

        await ctx.reporter.send_step_update(
            step_index=index,
            step_name="等待腾讯会议窗口",
            status="running",
            message="正在轮询窗口标题：腾讯会议 / Tencent Meeting / WeMeet / VooV Meeting",
            progress={"current_step": index, "estimated_total_steps": total, "percentage": int(index / total * 100)},
            detail={"attempt": attempt, "checked_keywords": keywords, "matched_keyword": None},
        )

        while time.perf_counter() < deadline:
            attempt += 1
            listed = await asyncio.to_thread(desktop_list_windows)
            if listed.status == "success":
                window = self._find_meeting_window(listed.data)
                if window:
                    matched_keyword = self._matched_window_keyword(window)
                    duration_ms = int((time.perf_counter() - start) * 1000)
                    result = ToolResult(
                        "success",
                        f"已发现腾讯会议窗口：{window.get('title')}",
                        data={
                            "window": window,
                            "window_title": window.get("title"),
                            "window_handle": window.get("handle"),
                            "matched_keyword": matched_keyword,
                            "attempt": attempt,
                            "checked_keywords": keywords,
                        },
                        duration_ms=duration_ms,
                    )
                    await ctx.reporter.send_step_update(
                        step_index=index,
                        step_name="等待腾讯会议窗口",
                        status="done",
                        message=result.message,
                        progress={"current_step": index, "estimated_total_steps": total, "percentage": int(index / total * 100)},
                        detail={"attempt": attempt, "matched_keyword": matched_keyword, "checked_keywords": keywords},
                    )
                    return result
            # Keep polling cooperative so the Agent heartbeat and mobile WebSocket can continue while this async Skill waits.
            await asyncio.sleep(interval_ms / 1000)

        duration_ms = int((time.perf_counter() - start) * 1000)
        result = ToolResult(
            "timeout",
            "等待腾讯会议窗口超时，已检查所有腾讯会议窗口标题关键词",
            data={"matched": False, "checked_keywords": keywords, "attempt": attempt, "timeout_ms": timeout_ms},
            error={
                "code": "TIMEOUT",
                "internal_code": "TENCENT_MEETING_WINDOW_NOT_FOUND",
                "detail": f"已轮询所有标题关键词：{' / '.join(keywords)}",
                "suggestion": "请确认腾讯会议已安装且可正常启动，再重新发起控件探测",
            },
            duration_ms=duration_ms,
        )
        await ctx.reporter.send_step_update(
            step_index=index,
            step_name="等待腾讯会议窗口",
            status="failed",
            message=result.message,
            progress={"current_step": index, "estimated_total_steps": total, "percentage": int(index / total * 100)},
            detail={"attempt": attempt, "checked_keywords": keywords, "matched_keyword": None, "timeout_ms": timeout_ms},
        )
        return result

    def _find_meeting_window(self, data: dict[str, Any]) -> dict[str, Any] | None:
        for window in data.get("windows") or []:
            title = str(window.get("title") or "")
            title_lower = title.lower()
            if any(keyword.lower() in title_lower for keyword in TENCENT_MEETING_WINDOW_TITLE_KEYWORDS):
                return window
        return None

    def _matched_window_keyword(self, window: dict[str, Any]) -> str | None:
        title = str(window.get("title") or "")
        title_lower = title.lower()
        for keyword in TENCENT_MEETING_WINDOW_TITLE_KEYWORDS:
            if keyword.lower() in title_lower:
                return keyword
        return None

    def _detect_human_blocker(self, snapshot_data: dict[str, Any]) -> dict[str, str] | None:
        controls = (snapshot_data.get("desktop") or {}).get("controls") or []
        for control in controls:
            haystack = " ".join(str(control.get(key) or "") for key in ("name", "auto_id", "class_name"))
            if any(token.lower() in haystack.lower() for token in LOGIN_KEYWORDS):
                return {
                    "code": "LOGIN_REQUIRED",
                    "internal_code": "TENCENT_MEETING_LOGIN_REQUIRED",
                    "detail": "snapshot 中检测到登录/扫码控件",
                    "suggestion": "请用户手动登录后点击继续",
                }
            if any(token.lower() in haystack.lower() for token in PERMISSION_KEYWORDS):
                return {
                    "code": "PERMISSION_DENIED",
                    "internal_code": "PERMISSION_REQUIRED",
                    "detail": "snapshot 中检测到权限相关控件",
                    "suggestion": "请用户手动处理权限后点击继续",
                }
        return None

    def _cef_like_surface(self, desktop: dict[str, Any]) -> bool:
        return self._business_controls_not_exposed(desktop) and self._interactable_controls_are_window_chrome_only(desktop)

    def _business_controls_not_exposed(self, desktop: dict[str, Any]) -> bool:
        controls = desktop.get("controls") or []
        if desktop.get("meeting_candidates"):
            return False
        return not any(self._looks_like_meeting_business_control(control) for control in controls)

    def _looks_like_meeting_business_control(self, control: dict[str, Any]) -> bool:
        for candidate_type, pattern in MEETING_CANDIDATE_PATTERNS.items():
            if self._match_candidate(control, candidate_type, pattern):
                return True
        return False

    def _interactable_controls_are_window_chrome_only(self, desktop: dict[str, Any]) -> bool:
        controls = desktop.get("controls") or []
        interactable_controls = [control for control in controls if control.get("interactable") is True]
        if not interactable_controls:
            return True
        return all(self._is_window_chrome_control(control) for control in interactable_controls)

    def _is_window_chrome_control(self, control: dict[str, Any]) -> bool:
        name = str(control.get("name") or "").strip().lower()
        control_type = str(control.get("control_type") or "")
        class_name = str(control.get("class_name") or "").lower()
        if any(token in name for token in WINDOW_CHROME_NAME_TOKENS):
            return True
        if control_type in WINDOW_CHROME_CONTROL_TYPES and ("titlebar" in class_name or "caption" in class_name):
            return True
        return False

    def _summary(self, desktop: dict[str, Any]) -> dict[str, Any]:
        controls = desktop.get("controls") or []
        candidates = desktop.get("meeting_candidates") or []
        fallbacks = desktop.get("fallbacks") or []
        uia_fallback_attempted = any(item.get("from") == "uia" for item in fallbacks)
        win32_fallback_attempted = any(item.get("to") == "win32" for item in fallbacks) or desktop.get("backend") == "win32"
        business_controls_not_exposed = self._business_controls_not_exposed(desktop)
        cef_like = self._cef_like_surface(desktop)
        summary = {
            "backend": desktop.get("backend"),
            "snapshot_id": desktop.get("snapshot_id"),
            "current_page": desktop.get("current_page"),
            "ref_count": desktop.get("ref_count", len(controls)),
            "controls_count": len(controls),
            "controls_truncated": bool(desktop.get("controls_truncated")),
            "fallbacks_count": len(fallbacks),
            "candidate_count": len(candidates),
            "candidate_types": sorted({candidate.get("candidate_type") for candidate in candidates if candidate.get("candidate_type")}),
            "login_required": False,
            "permission_required": False,
            "uia_fallback_attempted": uia_fallback_attempted,
            "win32_fallback_attempted": win32_fallback_attempted,
            "business_controls_not_exposed": business_controls_not_exposed,
            "cef_like_surface_detected": cef_like and not candidates,
            "class_names": sorted({str(control.get("class_name") or "") for control in controls if control.get("class_name")}),
        }
        retry = desktop.get("snapshot_retry") or {}
        if retry:
            summary.update(retry)
        if not candidates and business_controls_not_exposed:
            summary["candidate_empty_reason"] = CANDIDATE_EMPTY_REASON
        return summary

    async def _step(self, ctx: SkillContext, index: int, total: int, name: str, message: str, result_or_coro) -> ToolResult:
        await ctx.reporter.send_step_update(
            step_index=index,
            step_name=name,
            status="running",
            message=message,
            progress={"current_step": index, "estimated_total_steps": total, "percentage": int(index / total * 100)},
        )
        result = await result_or_coro if hasattr(result_or_coro, "__await__") else result_or_coro
        await ctx.reporter.send_step_update(
            step_index=index,
            step_name=name,
            status="done" if result.status == "success" else "failed",
            message=result.message,
            screenshot_thumbnail=result.observation.get("screenshot_thumbnail"),
            progress={"current_step": index, "estimated_total_steps": total, "percentage": int(index / total * 100)},
        )
        return result

    async def _fail(self, ctx: SkillContext, result: ToolResult, total_steps: int) -> bool:
        if result.status == "success":
            return False
        observation = ctx.reporter.build_observation(
            data=result.data,
            error=result.error,
            screenshot_thumbnail=result.observation.get("screenshot_thumbnail"),
        )
        observation["level"] = "full"
        await ctx.reporter.send_task_complete(
            status="failed",
            message=result.message,
            final_observation=observation,
            total_steps=total_steps,
        )
        return True

    async def _request_human_then_snapshot(
        self,
        ctx: SkillContext,
        snapshot: ToolResult,
        handle: int | None,
        reason: dict[str, str],
        total: int,
    ) -> ToolResult | None:
        desktop = snapshot.data.get("desktop") or {}
        observation = ctx.reporter.build_observation(
            data=snapshot.data,
            error=reason,
            screenshot_thumbnail=snapshot.observation.get("screenshot_thumbnail"),
        )
        observation["level"] = "full"
        observation["active_window_title"] = desktop.get("window_title")
        await ctx.reporter.websocket_client.send_json(
            {
                "type": "human_confirmation_required",
                "task_id": ctx.task_id,
                "skill_name": ctx.skill_name,
                "message": "检测到腾讯会议需要登录/扫码/权限处理，请在电脑端手动处理后继续",
                "reason": reason,
                "resume_point": {
                    "skill_name": ctx.skill_name,
                    "step": "after_login_or_permission_check",
                    "snapshot_id": desktop.get("snapshot_id"),
                },
                "timeout_ms": HUMAN_CONFIRMATION_TIMEOUT_MS,
                "options": [
                    {"id": "continue", "label": "我已处理，继续执行"},
                    {"id": "cancel", "label": "取消任务"},
                ],
                "observation": observation,
            }
        )
        response = await ctx.agent_core.wait_for_human_response(ctx.task_id, timeout_seconds=HUMAN_CONFIRMATION_TIMEOUT_MS / 1000)
        if not response:
            timeout_error = {
                "code": "TIMEOUT",
                "internal_code": "HUMAN_CONFIRMATION_TIMEOUT",
                "detail": "等待用户处理登录/权限超时",
                "suggestion": "请重新发起探测，并先在电脑端完成登录或权限处理",
            }
            observation["error"] = timeout_error
            await ctx.reporter.send_task_complete("failed", "等待用户处理登录/权限超时", observation, total_steps=5)
            return None
        if response.get("selected_option") == "cancel":
            await ctx.reporter.send_task_complete("cancelled", "用户已取消腾讯会议窗口探测", observation, total_steps=5)
            return None
        resumed = await self._step(ctx, 5, total, "人工处理后重新 snapshot", "正在重新获取腾讯会议窗口控件摘要", snapshot_tencent_meeting(handle, include_screenshot=True))
        if await self._fail(ctx, resumed, 5):
            return None
        return resumed
