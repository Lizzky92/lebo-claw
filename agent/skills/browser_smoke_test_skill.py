from __future__ import annotations

import asyncio
from typing import Any

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.browser.browser_session import browser_session
from tools.browser.browser_tools import browser_open, browser_press_key, browser_snapshot, browser_type_ref
from tools.browser.browser_verify import verify_page_loaded, verify_url_contains
from tools.tool_result import ToolResult


class BrowserSmokeTestSkill(BaseSkill):
    name = "BrowserSmokeTestSkill"

    async def run(self, ctx: SkillContext) -> None:
        url = ctx.params.get("url") or "https://www.bilibili.com"
        keyword = ctx.params.get("keyword") or "热门电影预告片"
        total = 9

        open_result = await self._run_tool_step(
            ctx, 1, total, "打开 B 站", f"正在打开 {url}", browser_open(url)
        )
        if await self._complete_if_failed(ctx, open_result, 1):
            return

        verify_result = await self._run_tool_step(
            ctx, 2, total, "验证页面加载", "正在验证页面加载状态", verify_page_loaded()
        )
        if await self._complete_if_failed(ctx, verify_result, 2):
            return

        snapshot_result = await self._run_tool_step(
            ctx, 3, total, "首页 snapshot", "正在获取首页 browser_snapshot", browser_snapshot()
        )
        if await self._complete_if_failed(ctx, snapshot_result, 3):
            return

        await ctx.reporter.send_step_update(
            step_index=4,
            step_name="查找搜索框 ref",
            status="running",
            message="正在按 V2.3 可交互优先级选择搜索框 ref",
            progress={"current_step": 4, "estimated_total_steps": total, "percentage": 44},
        )
        search_ref = self._find_searchbox_ref(snapshot_result.data)
        if not search_ref:
            error = {
                "code": "SEARCH_BOX_NOT_FOUND",
                "detail": "未找到 visible/enabled/editable/interactable 的搜索框 ref",
                "suggestion": "请检查 refs_preview，或在 Phase 4 按需引入受控文本降级",
            }
            observation = ctx.reporter.build_observation(data=snapshot_result.data, error=error)
            await ctx.reporter.send_step_update(
                step_index=4,
                step_name="查找搜索框 ref",
                status="failed",
                message="未找到可交互搜索框 ref",
            )
            await ctx.reporter.send_task_complete(
                status="failed",
                message="Browser Smoke Test 未找到搜索框",
                final_observation=observation,
                total_steps=4,
            )
            return

        await ctx.reporter.send_step_update(
            step_index=4,
            step_name="查找搜索框 ref",
            status="done",
            message=f"已选择搜索框 ref={search_ref['ref']} source={search_ref.get('source')}",
            progress={"current_step": 4, "estimated_total_steps": total, "percentage": 44},
        )

        type_result = await self._run_tool_step(
            ctx,
            5,
            total,
            "输入关键词",
            f"正在输入关键词：{keyword}",
            browser_type_ref(search_ref["ref"], search_ref["snapshot_id"], keyword),
        )
        if await self._complete_if_failed(ctx, type_result, 5):
            return

        before_search_url = getattr(browser_session.page, "url", "")
        press_result = await self._run_tool_step(
            ctx, 6, total, "发送 Enter", "正在发送 Enter 触发搜索", browser_press_key("Enter")
        )
        if await self._complete_if_failed(ctx, press_result, 6):
            return

        await ctx.reporter.send_step_update(
            step_index=7,
            step_name="等待搜索结果",
            status="running",
            message="等待搜索结果页加载",
            progress={"current_step": 7, "estimated_total_steps": total, "percentage": 77},
        )
        await asyncio.sleep(2)
        await ctx.reporter.send_step_update(
            step_index=7,
            step_name="等待搜索结果",
            status="done",
            message="已等待搜索结果页加载",
            progress={"current_step": 7, "estimated_total_steps": total, "percentage": 77},
        )

        verify_warning = await self._verify_search_triggered(ctx, before_search_url, keyword)
        result_snapshot = await self._run_tool_step(
            ctx, 9, total, "结果页 snapshot", "正在获取搜索后 browser_snapshot", browser_snapshot()
        )
        if await self._complete_if_failed(ctx, result_snapshot, 9):
            return

        if verify_warning and not self._snapshot_contains_keyword(result_snapshot.data, keyword):
            await ctx.reporter.send_step_update(
                step_index=8,
                step_name="验证搜索触发",
                status="warning",
                message="已输入关键词并回车，但未确认搜索结果页 URL 变化，请查看 snapshot。",
                progress={"current_step": 8, "estimated_total_steps": total, "percentage": 88},
            )

        final_data = dict(result_snapshot.data)
        final_data["keyword"] = keyword
        final_data["before_search_url"] = before_search_url
        observation = ctx.reporter.build_observation(data=final_data)
        await ctx.reporter.send_task_complete(
            status="success",
            message="Browser Smoke Test 已完成搜索框输入、Enter 和结果页 snapshot",
            final_observation=observation,
            total_steps=total,
        )

    async def _run_tool_step(
        self,
        ctx: SkillContext,
        step_index: int,
        total_steps: int,
        step_name: str,
        start_message: str,
        tool_coro,
    ) -> ToolResult:
        await ctx.reporter.send_step_update(
            step_index=step_index,
            step_name=step_name,
            status="running",
            message=start_message,
            progress={
                "current_step": step_index,
                "estimated_total_steps": total_steps,
                "percentage": int(step_index / total_steps * 100),
            },
        )
        result = await tool_coro
        status = "done" if result.status == "success" else "failed"
        await ctx.reporter.send_step_update(
            step_index=step_index,
            step_name=step_name,
            status=status,
            message=result.message,
            progress={
                "current_step": step_index,
                "estimated_total_steps": total_steps,
                "percentage": int(step_index / total_steps * 100),
            },
        )
        return result

    async def _complete_if_failed(
        self, ctx: SkillContext, result: ToolResult, total_steps: int
    ) -> bool:
        if result.status == "success":
            return False
        observation = ctx.reporter.build_observation(data=result.data, error=result.error)
        await ctx.reporter.send_task_complete(
            status="failed",
            message=result.message,
            final_observation=observation,
            total_steps=total_steps,
        )
        return True

    def _find_searchbox_ref(self, snapshot_data: dict[str, Any]) -> dict[str, Any] | None:
        refs = snapshot_data.get("refs_preview") or []
        priority_sources = ("merged", "dom", "accessibility")

        for source in priority_sources:
            for item in refs:
                if item.get("source") != source:
                    continue
                if not self._is_searchbox_candidate(item):
                    continue
                if item.get("visible") and item.get("enabled") and item.get("editable") and item.get("interactable"):
                    return item
        return None

    def _is_searchbox_candidate(self, item: dict[str, Any]) -> bool:
        role = str(item.get("role") or "").lower()
        name = str(item.get("name") or "").lower()
        text = str(item.get("text") or "").lower()
        element_type = str(item.get("element_type") or "").lower()
        haystack = f"{role} {name} {text} {element_type}"
        return (
            role == "searchbox"
            or "搜索" in haystack
            or "search" in haystack
            or "nav-search-input" in haystack
        )

    async def _verify_search_triggered(
        self, ctx: SkillContext, before_search_url: str, keyword: str
    ) -> bool:
        verify_result = await verify_url_contains("keyword=")
        current_url = getattr(browser_session.page, "url", "")
        if verify_result.status == "success" or current_url != before_search_url:
            await ctx.reporter.send_step_update(
                step_index=8,
                step_name="验证搜索触发",
                status="done",
                message="已确认搜索触发",
                progress={"current_step": 8, "estimated_total_steps": 9, "percentage": 88},
            )
            return False

        try:
            title = await browser_session.page.title()
        except Exception:
            title = ""
        if keyword in title:
            await ctx.reporter.send_step_update(
                step_index=8,
                step_name="验证搜索触发",
                status="done",
                message="已通过页面标题确认搜索触发",
                progress={"current_step": 8, "estimated_total_steps": 9, "percentage": 88},
            )
            return False
        return True

    def _snapshot_contains_keyword(self, snapshot_data: dict[str, Any], keyword: str) -> bool:
        title = snapshot_data.get("title") or ""
        if keyword in title:
            return True
        for item in snapshot_data.get("refs_preview") or []:
            if keyword in str(item.get("name") or "") or keyword in str(item.get("text") or ""):
                return True
        return False
