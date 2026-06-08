from __future__ import annotations

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.browser.browser_tools import browser_open, browser_snapshot
from tools.browser.browser_verify import verify_page_loaded
from tools.tool_result import ToolResult


class BrowserOpenSkill(BaseSkill):
    name = "BrowserOpenSkill"

    async def run(self, ctx: SkillContext) -> None:
        url = ctx.params.get("url") or "https://www.bilibili.com"

        await ctx.reporter.send_step_update(
            step_index=1,
            step_name="启动浏览器",
            status="running",
            message=f"正在打开 {url}",
            progress={"current_step": 1, "estimated_total_steps": 3, "percentage": 20},
        )
        open_result = await browser_open(url)
        if await self._complete_if_failed(ctx, open_result, total_steps=1):
            return

        await ctx.reporter.send_step_update(
            step_index=1,
            step_name="启动浏览器",
            status="done",
            message=open_result.message,
            progress={"current_step": 1, "estimated_total_steps": 3, "percentage": 33},
        )

        await ctx.reporter.send_step_update(
            step_index=2,
            step_name="验证页面加载",
            status="running",
            message="正在验证页面加载状态",
            progress={"current_step": 2, "estimated_total_steps": 3, "percentage": 55},
        )
        verify_result = await verify_page_loaded()
        if await self._complete_if_failed(ctx, verify_result, total_steps=2):
            return

        await ctx.reporter.send_step_update(
            step_index=2,
            step_name="验证页面加载",
            status="done",
            message=verify_result.message,
            progress={"current_step": 2, "estimated_total_steps": 3, "percentage": 66},
        )

        await ctx.reporter.send_step_update(
            step_index=3,
            step_name="获取页面结构",
            status="running",
            message="正在生成 browser_snapshot",
            progress={"current_step": 3, "estimated_total_steps": 3, "percentage": 85},
        )
        snapshot_result = await browser_snapshot()
        if await self._complete_if_failed(ctx, snapshot_result, total_steps=3):
            return

        await ctx.reporter.send_step_update(
            step_index=3,
            step_name="获取页面结构",
            status="done",
            message=f"已获取页面结构，ref_count={snapshot_result.data.get('ref_count', 0)}",
            progress={"current_step": 3, "estimated_total_steps": 3, "percentage": 100},
        )
        observation = ctx.reporter.build_observation(data=snapshot_result.data)
        await ctx.reporter.send_task_complete(
            status="success",
            message="浏览器页面已打开并完成结构化观察",
            final_observation=observation,
            total_steps=3,
        )

    async def _complete_if_failed(
        self, ctx: SkillContext, result: ToolResult, total_steps: int
    ) -> bool:
        if result.status == "success":
            return False
        await ctx.reporter.send_step_update(
            step_index=total_steps,
            step_name="浏览器操作失败",
            status="failed",
            message=result.message,
        )
        observation = ctx.reporter.build_observation(data=result.data, error=result.error)
        await ctx.reporter.send_task_complete(
            status="failed",
            message=result.message,
            final_observation=observation,
            total_steps=total_steps,
        )
        return True

