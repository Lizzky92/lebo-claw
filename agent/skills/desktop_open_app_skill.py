from __future__ import annotations

from typing import Any

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.desktop.desktop_security import get_allowed_app
from tools.desktop.desktop_tools import desktop_activate_window, desktop_launch_app, desktop_wait_for_window
from tools.desktop.desktop_snapshot import desktop_snapshot
from tools.tool_result import ToolResult


class DesktopOpenAppSkill(BaseSkill):
    name = "DesktopOpenAppSkill"

    async def run(self, ctx: SkillContext) -> None:
        app_name = ctx.params.get("app_name") or "notepad"
        config = get_allowed_app(app_name)
        total = 4
        if not config:
            error = {
                "code": "APP_NOT_ALLOWED",
                "internal_code": "APP_NOT_ALLOWED",
                "detail": f"app_name={app_name!r} 未在白名单中",
                "suggestion": "Phase 5 仅支持 notepad / calc / mspaint / tencent_meeting",
            }
            await ctx.reporter.send_task_complete(
                status="failed",
                message="应用不在桌面白名单中",
                final_observation=ctx.reporter.build_observation(error=error),
                total_steps=0,
            )
            return

        launch = await self._step(ctx, 1, total, "启动应用", f"正在启动或激活 {config['display_name']}", desktop_launch_app(app_name))
        if await self._fail(ctx, launch, 1):
            return

        wait = await self._wait_for_any_window(ctx, 2, total, config["display_name"], config["title_keywords"])
        if await self._fail(ctx, wait, 2):
            return

        handle = wait.data.get("window_handle")
        activate = await self._step(ctx, 3, total, "激活窗口", "正在激活目标窗口", desktop_activate_window(window_handle=handle))
        if await self._fail(ctx, activate, 3):
            return

        snapshot = await self._step(
            ctx,
            4,
            total,
            "桌面 snapshot",
            "正在获取 desktop_snapshot 和 ref_map",
            desktop_snapshot(window_handle=handle, include_screenshot=True),
        )
        if await self._fail(ctx, snapshot, 4):
            return

        desktop = snapshot.data.get("desktop") or {}
        desktop["summary"] = desktop_summary(desktop)
        observation = ctx.reporter.build_observation(
            data=snapshot.data,
            screenshot_thumbnail=snapshot.observation.get("screenshot_thumbnail"),
        )
        observation["level"] = "full"
        observation["active_window_title"] = desktop.get("window_title")
        await ctx.reporter.send_task_complete(
            status="success",
            message=f"已完成 {config['display_name']} 窗口识别",
            final_observation=observation,
            total_steps=total,
        )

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

    async def _wait_for_any_window(self, ctx: SkillContext, index: int, total: int, display_name: str, title_keywords: list[str]) -> ToolResult:
        last_result = None
        for keyword in title_keywords:
            last_result = await self._step(
                ctx,
                index,
                total,
                "等待窗口",
                f"正在等待 {display_name} 窗口出现：{keyword}",
                desktop_wait_for_window(keyword, timeout_ms=15000 if keyword == title_keywords[0] else 5000),
            )
            if last_result.status == "success":
                return last_result
        assert last_result is not None
        return last_result


def desktop_data(result: ToolResult) -> dict[str, Any]:
    return result.data.get("desktop") or {}


def desktop_summary(desktop: dict[str, Any]) -> dict[str, Any]:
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
