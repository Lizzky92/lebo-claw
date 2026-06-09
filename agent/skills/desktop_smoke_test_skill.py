from __future__ import annotations

from typing import Any

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.desktop.desktop_tools import (
    desktop_activate_window,
    desktop_get_text_ref,
    desktop_launch_app,
    desktop_type_ref,
    desktop_wait_for_window,
)
from tools.desktop.desktop_snapshot import desktop_snapshot
from tools.tool_result import ToolResult


SMOKE_TEXT = "LEBO CLAW desktop smoke test"


class DesktopSmokeTestSkill(BaseSkill):
    name = "DesktopSmokeTestSkill"

    async def run(self, ctx: SkillContext) -> None:
        text = SMOKE_TEXT
        total = 8

        launch = await self._step(ctx, 1, total, "启动记事本", "正在启动或激活记事本", desktop_launch_app("notepad"))
        if await self._fail(ctx, launch, 1):
            return

        wait = await self._step(ctx, 2, total, "等待记事本窗口", "正在等待记事本窗口出现", desktop_wait_for_window("记事本", 15000))
        if wait.status != "success":
            wait = await self._step(ctx, 2, total, "等待 Notepad 窗口", "正在使用英文标题重试窗口识别", desktop_wait_for_window("Notepad", 5000))
        if await self._fail(ctx, wait, 2):
            return

        handle = wait.data.get("window_handle")
        activate = await self._step(ctx, 3, total, "激活记事本", "正在激活记事本窗口", desktop_activate_window(window_handle=handle))
        if await self._fail(ctx, activate, 3):
            return

        first_snapshot = await self._step(ctx, 4, total, "首次桌面 snapshot", "正在生成 desktop ref_map", desktop_snapshot(window_handle=handle, include_screenshot=True))
        if await self._fail(ctx, first_snapshot, 4):
            return

        await ctx.reporter.send_step_update(
            step_index=5,
            step_name="选择可编辑 ref",
            status="running",
            message="正在从 snapshot.controls 选择记事本主编辑区",
            progress={"current_step": 5, "estimated_total_steps": total, "percentage": 62},
        )
        edit_ref = self._select_edit_ref(first_snapshot.data)
        if not edit_ref:
            error = {
                "code": "ELEMENT_NOT_FOUND",
                "internal_code": "REF_NOT_EDITABLE",
                "detail": "未找到 visible/enabled/editable/interactable 的 Edit 控件",
                "suggestion": "请确认当前窗口为记事本，并使用 desktop_print_control_identifiers 调试",
            }
            observation = ctx.reporter.build_observation(
                data=first_snapshot.data,
                error=error,
                screenshot_thumbnail=first_snapshot.observation.get("screenshot_thumbnail"),
            )
            observation["level"] = "full"
            await ctx.reporter.send_step_update(5, "选择可编辑 ref", "failed", "未找到可编辑 ref")
            await ctx.reporter.send_task_complete("failed", "桌面自动化测试未找到可编辑控件", observation, total_steps=5)
            return
        await ctx.reporter.send_step_update(
            step_index=5,
            step_name="选择可编辑 ref",
            status="done",
            message=f"已选择可编辑 ref={edit_ref['ref']}",
            progress={"current_step": 5, "estimated_total_steps": total, "percentage": 62},
        )

        type_result = await self._step(
            ctx,
            6,
            total,
            "输入测试文本",
            "正在通过 desktop_type_ref 输入固定测试文本",
            desktop_type_ref(edit_ref["ref"], edit_ref["snapshot_id"], text, clear=False, app_name="notepad"),
        )
        if await self._fail(ctx, type_result, 6):
            return

        text_result = await self._step(
            ctx,
            7,
            total,
            "读取输入文本",
            "正在通过 desktop_get_text_ref 读取文本",
            desktop_get_text_ref(edit_ref["ref"], edit_ref["snapshot_id"]),
        )
        if await self._fail(ctx, text_result, 7):
            return

        final_snapshot = await self._step(ctx, 8, total, "最终桌面 snapshot", "正在重新生成 desktop_snapshot", desktop_snapshot(window_handle=handle, include_screenshot=True))
        if await self._fail(ctx, final_snapshot, 8):
            return

        final_data = dict(final_snapshot.data)
        final_data["typed_text"] = text
        final_data["read_text"] = text_result.data.get("text")
        desktop = final_data.get("desktop") or {}
        desktop["summary"] = self._summary(desktop)
        observation = ctx.reporter.build_observation(
            data=final_data,
            screenshot_thumbnail=final_snapshot.observation.get("screenshot_thumbnail"),
        )
        observation["level"] = "full"
        observation["active_window_title"] = desktop.get("window_title")
        await ctx.reporter.send_task_complete(
            status="success",
            message="桌面自动化链路验证完成",
            final_observation=observation,
            total_steps=total,
        )

    def _select_edit_ref(self, snapshot_data: dict[str, Any]) -> dict[str, Any] | None:
        controls = (snapshot_data.get("desktop") or {}).get("controls") or []
        candidates = []
        for control in controls:
            haystack = " ".join(str(control.get(key) or "") for key in ("name", "auto_id", "class_name")).lower()
            if any(token in haystack for token in ("password", "密码", "验证码", "otp", "phone", "手机号")):
                continue
            if not (control.get("visible") and control.get("enabled") and control.get("editable") and control.get("interactable")):
                continue
            if control.get("is_password"):
                continue
            if control.get("control_type") != "Edit" and not control.get("editable"):
                continue
            bbox = control.get("bounding_box") or {}
            area = int(bbox.get("w") or bbox.get("width") or 0) * int(bbox.get("h") or bbox.get("height") or 0)
            candidates.append((area, control))
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1] if candidates else None

    def _summary(self, desktop: dict[str, Any]) -> dict[str, Any]:
        controls = desktop.get("controls") or []
        return {
            "backend": desktop.get("backend"),
            "snapshot_id": desktop.get("snapshot_id"),
            "ref_count": desktop.get("ref_count", len(controls)),
            "controls_count": len(controls),
            "controls_truncated": bool(desktop.get("controls_truncated")),
            "fallbacks_count": len(desktop.get("fallbacks") or []),
            "editable_refs_count": sum(1 for control in controls if control.get("editable")),
            "interactable_refs_count": sum(1 for control in controls if control.get("interactable")),
            "password_refs_count": sum(1 for control in controls if control.get("is_password")),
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
