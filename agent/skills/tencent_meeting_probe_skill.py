from __future__ import annotations

from typing import Any

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.desktop.desktop_tools import desktop_activate_window, desktop_launch_app, desktop_wait_for_window
from tools.desktop.desktop_snapshot import desktop_snapshot
from tools.tool_result import ToolResult


MEETING_CANDIDATE_PATTERNS = {
    "join_meeting": {
        "name_contains": ["加入会议", "Join Meeting"],
        "weak_name_contains": ["加入", "Join"],
        "control_types": ["Button"],
        "exclude_name_contains": ["加入群", "加入群组", "Join Group", "Join Team"],
    },
    "quick_meeting": {
        "name_contains": ["快速会议", "快速开会", "Quick Meeting", "New Meeting"],
        "weak_name_contains": ["快速", "Quick"],
        "control_types": ["Button"],
        "exclude_name_contains": [],
    },
    "schedule_meeting": {
        "name_contains": ["预定会议", "预约会议", "Schedule Meeting", "Schedule"],
        "weak_name_contains": ["预定", "预约", "Schedule"],
        "control_types": ["Button"],
        "exclude_name_contains": [],
    },
    "meeting_code_input": {
        "name_contains": ["会议号", "会议码", "Meeting ID", "Meeting Code", "Meeting Number"],
        "weak_name_contains": ["会议", "ID", "Code"],
        "control_types": ["Edit", "ComboBox"],
        "exclude_name_contains": ["验证码", "Verification Code", "Password", "密码"],
    },
    "display_name_input": {
        "name_contains": ["您的名称", "显示名称", "Name", "Display Name"],
        "weak_name_contains": ["名称", "Name"],
        "control_types": ["Edit"],
        "exclude_name_contains": ["会议名称", "Meeting Name", "Password", "密码"],
    },
}


class TencentMeetingProbeSkill(BaseSkill):
    name = "TencentMeetingProbeSkill"

    async def run(self, ctx: SkillContext) -> None:
        total = 5
        launch = await self._step(ctx, 1, total, "启动腾讯会议", "正在启动或激活腾讯会议", desktop_launch_app("tencent_meeting"))
        if await self._fail(ctx, launch, 1):
            return

        wait = await self._step(ctx, 2, total, "等待腾讯会议窗口", "正在等待腾讯会议窗口出现", desktop_wait_for_window("腾讯会议", 15000))
        if wait.status != "success":
            wait = await self._step(ctx, 2, total, "等待 Tencent Meeting 窗口", "正在使用英文标题重试窗口识别", desktop_wait_for_window("Tencent Meeting", 5000))
        if await self._fail(ctx, wait, 2):
            return

        handle = wait.data.get("window_handle")
        activate = await self._step(ctx, 3, total, "激活腾讯会议窗口", "正在激活腾讯会议窗口", desktop_activate_window(window_handle=handle))
        if await self._fail(ctx, activate, 3):
            return

        snapshot = await self._step(ctx, 4, total, "腾讯会议 snapshot", "正在获取腾讯会议控件摘要", desktop_snapshot(window_handle=handle, include_screenshot=True))
        if await self._fail(ctx, snapshot, 4):
            return
        if self._needs_human_login(snapshot.data):
            resumed_snapshot = await self._request_human_then_snapshot(ctx, snapshot, handle, total)
            if resumed_snapshot is None:
                return
            snapshot = resumed_snapshot

        await ctx.reporter.send_step_update(
            step_index=5,
            step_name="提取候选控件",
            status="running",
            message="正在按 Phase 5 规则识别会议候选控件，仅观察不操作",
            progress={"current_step": 5, "estimated_total_steps": total, "percentage": 100},
        )
        data = dict(snapshot.data)
        desktop = data.setdefault("desktop", {})
        desktop["meeting_candidates"] = self._meeting_candidates(desktop)
        desktop["phase_boundary"] = "Phase 5 仅识别控件，Phase 6 才会加入或创建腾讯会议"
        await ctx.reporter.send_step_update(
            step_index=5,
            step_name="提取候选控件",
            status="done",
            message=f"已识别候选控件 {len(desktop['meeting_candidates'])} 个；未点击、未输入、未加入会议",
            progress={"current_step": 5, "estimated_total_steps": total, "percentage": 100},
        )

        observation = ctx.reporter.build_observation(
            data=data,
            screenshot_thumbnail=snapshot.observation.get("screenshot_thumbnail"),
        )
        observation["level"] = "full"
        observation["active_window_title"] = desktop.get("window_title")
        await ctx.reporter.send_task_complete(
            status="success",
            message="腾讯会议窗口识别完成；Phase 5 不执行加入或创建会议",
            final_observation=observation,
            total_steps=total,
        )

    def _meeting_candidates(self, desktop: dict[str, Any]) -> list[dict[str, Any]]:
        controls = desktop.get("controls") or []
        candidates = []
        for control in controls:
            for candidate_type, pattern in MEETING_CANDIDATE_PATTERNS.items():
                matched = self._match_candidate(control, candidate_type, pattern)
                if matched:
                    candidates.append(matched)
        rank = {"high": 0, "medium": 1, "low": 2}
        type_rank = {"join_meeting": 0, "quick_meeting": 1, "meeting_code_input": 2}
        candidates.sort(
            key=lambda item: (
                rank.get(item["confidence"], 9),
                type_rank.get(item["candidate_type"], 9),
                0 if item.get("automation_id") else 1,
            )
        )
        return candidates[:20]

    def _match_candidate(self, control: dict[str, Any], candidate_type: str, pattern: dict[str, Any]) -> dict[str, Any] | None:
        name = str(control.get("name") or "")
        control_type = str(control.get("control_type") or "")
        if any(token and token.lower() in name.lower() for token in pattern["exclude_name_contains"]):
            return None
        if control.get("is_password") and candidate_type == "meeting_code_input":
            return None
        type_match = control_type in pattern["control_types"]
        if not type_match:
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
        bbox = control.get("bounding_box") or None
        if bbox:
            bbox = {"x": bbox.get("x"), "y": bbox.get("y"), "width": bbox.get("w"), "height": bbox.get("h")}
        return {
            "candidate_type": candidate_type,
            "ref": control.get("ref"),
            "snapshot_id": control.get("snapshot_id"),
            "name": name,
            "control_type": control_type,
            "automation_id": control.get("auto_id"),
            "class_name": control.get("class_name"),
            "confidence": confidence,
            "matched_rule": matched_rule,
            "exclude_checked": True,
            "source": control.get("source"),
            "bounding_box": bbox,
        }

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

    def _needs_human_login(self, snapshot_data: dict[str, Any]) -> bool:
        controls = (snapshot_data.get("desktop") or {}).get("controls") or []
        tokens = ("登录", "扫码", "二维码", "权限", "Login", "Sign in", "QR")
        for control in controls:
            haystack = " ".join(str(control.get(key) or "") for key in ("name", "auto_id", "class_name"))
            if any(token.lower() in haystack.lower() for token in tokens):
                return True
        return False

    async def _request_human_then_snapshot(self, ctx: SkillContext, snapshot: ToolResult, handle: int, total: int) -> ToolResult | None:
        desktop = snapshot.data.get("desktop") or {}
        error = {
            "code": "LOGIN_REQUIRED",
            "detail": "检测到腾讯会议可能需要登录、扫码或权限处理",
            "suggestion": "请用户在电脑端完成处理后点击继续",
        }
        observation = ctx.reporter.build_observation(
            data=snapshot.data,
            error=error,
            screenshot_thumbnail=snapshot.observation.get("screenshot_thumbnail"),
        )
        observation["level"] = "full"
        observation["active_window_title"] = desktop.get("window_title")
        await ctx.reporter.websocket_client.send_json(
            {
                "type": "human_confirmation_required",
                "task_id": ctx.task_id,
                "skill_name": ctx.skill_name,
                "reason": "LOGIN_REQUIRED",
                "message": "检测到腾讯会议需要登录、扫码或权限处理，请在电脑端完成后点击继续",
                "options": [
                    {"id": "continue", "label": "我已处理，继续执行"},
                    {"id": "cancel", "label": "取消任务"},
                ],
                "resume_point": "after_login_snapshot",
                "timeout_ms": 300000,
                "observation": observation,
                "pause_context": {
                    "resume_point": "after_login_snapshot",
                    "last_error": error,
                    "desktop": {
                        "snapshot_id": desktop.get("snapshot_id"),
                        "window_title": desktop.get("window_title"),
                    },
                },
            }
        )
        response = await ctx.agent_core.wait_for_human_response(ctx.task_id, timeout_seconds=300)
        if not response or response.get("selected_option") == "cancel":
            await ctx.reporter.send_task_complete(
                status="failed",
                message="腾讯会议窗口识别已取消或等待人工确认超时",
                final_observation=observation,
                total_steps=4,
            )
            return None
        resumed = await self._step(ctx, 4, total, "人工处理后重新 snapshot", "正在重新获取腾讯会议窗口控件摘要", desktop_snapshot(window_handle=handle, include_screenshot=True))
        if await self._fail(ctx, resumed, 4):
            return None
        return resumed
