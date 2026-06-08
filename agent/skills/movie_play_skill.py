from __future__ import annotations

import asyncio
import time
from typing import Any

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.browser.browser_security import current_url_error
from tools.browser.browser_session import browser_session
from tools.browser.browser_tools import browser_click_ref, browser_open, browser_press_key, browser_snapshot, browser_type_ref
from tools.browser.browser_verify import browser_try_play_video
from tools.tool_result import ToolResult


DEFAULT_KEYWORD = "热门电影预告片"
TOTAL_STEPS = 8
MAX_TOOL_CALLS = 15
HUMAN_CONFIRMATION_TIMEOUT_MS = 300000

ERROR_MAP = {
    "SEARCH_BOX_NOT_FOUND": ("ELEMENT_NOT_FOUND", "请检查 B 站页面是否改版，或稍后重试"),
    "SEARCH_BOX_NOT_EDITABLE": ("ELEMENT_NOT_INTERACTABLE", "请重新识别搜索框后重试"),
    "SEARCH_TRIGGER_FAILED": ("ELEMENT_NOT_INTERACTABLE", "请重新识别页面后点击搜索按钮或重试 Enter"),
    "VIDEO_RESULT_NOT_FOUND": ("NO_SEARCH_RESULT", "未找到相关视频结果，请尝试修改搜索词"),
    "VIDEO_RESULT_NOT_INTERACTABLE": ("ELEMENT_NOT_INTERACTABLE", "请重新识别搜索结果页后重试"),
    "VIDEO_PAGE_LOAD_TIMEOUT": ("TIMEOUT", "视频页加载较慢，请稍后重试"),
    "DOMAIN_REDIRECT_BLOCKED": ("DOMAIN_NOT_ALLOWED", "页面跳转到了非白名单域名"),
    "MOVIE_CIRCUIT_BREAKER": ("CIRCUIT_BREAKER", "请用户确认是否继续，或取消任务"),
    "MAX_MOVIE_STEPS_EXCEEDED": ("MAX_STEPS_EXCEEDED", "请用户确认是否继续，或取消任务"),
}


class MoviePlaySkill(BaseSkill):
    name = "Movie_Play_Skill"

    async def run(self, ctx: SkillContext) -> None:
        state = _MovieState(ctx)
        keyword = self._extract_keyword(ctx.params.get("keyword") or DEFAULT_KEYWORD)
        data: dict[str, Any] = {
            "site": "bilibili",
            "keyword": keyword,
            "fallbacks": [],
            "allow_muted_fallback": False,
        }

        open_result = await state.tool("browser_open", browser_open("https://www.bilibili.com"))
        if await self._fail_or_break(ctx, state, open_result, data, 1):
            return
        data.update({"home_url": open_result.data.get("url")})
        state.checkpoint = "BILIBILI_HOME_OPENED"
        await state.step(1, "打开 B 站", "done", "已打开 B 站首页")

        home_snapshot = await self._snapshot_with_retry(state, "首页 snapshot", "SEARCH_BOX_NOT_FOUND")
        if await self._maybe_circuit_break(ctx, state, data):
            return
        if home_snapshot.status != "success":
            await self._complete_failed(ctx, state, home_snapshot, data, 2)
            return
        state.current_snapshot_id = home_snapshot.data.get("snapshot_id")
        data["home_snapshot_id"] = state.current_snapshot_id
        search_ref = self._find_searchbox_ref(home_snapshot.data)
        if not search_ref:
            retry_snapshot = await self._snapshot_with_retry(state, "重试首页 snapshot", "SEARCH_BOX_NOT_FOUND", retry=False)
            if await self._maybe_circuit_break(ctx, state, data):
                return
            if retry_snapshot.status == "success":
                state.current_snapshot_id = retry_snapshot.data.get("snapshot_id")
                search_ref = self._find_searchbox_ref(retry_snapshot.data)
                home_snapshot = retry_snapshot
        if not search_ref:
            await self._complete_internal_error(ctx, state, "SEARCH_BOX_NOT_FOUND", "搜索框未找到", data, home_snapshot.data, 2)
            return
        state.checkpoint = "HOME_SNAPSHOT_READY"
        await state.step(2, "识别首页", "done", f"已识别搜索框 ref={search_ref['ref']}")

        type_result = await state.tool(
            "browser_type_ref",
            browser_type_ref(search_ref["ref"], search_ref["snapshot_id"], keyword),
        )
        if await self._maybe_circuit_break(ctx, state, data):
            return
        if type_result.status != "success":
            retry_snapshot = await state.tool("browser_snapshot", browser_snapshot())
            if await self._maybe_circuit_break(ctx, state, data):
                return
            if retry_snapshot.status == "success":
                state.current_snapshot_id = retry_snapshot.data.get("snapshot_id")
                search_ref = self._find_searchbox_ref(retry_snapshot.data)
                if search_ref:
                    type_result = await state.tool(
                        "browser_type_ref",
                        browser_type_ref(search_ref["ref"], search_ref["snapshot_id"], keyword),
                    )
                    if await self._maybe_circuit_break(ctx, state, data):
                        return
        if type_result.status != "success":
            await self._complete_internal_error(ctx, state, "SEARCH_BOX_NOT_EDITABLE", "搜索框不可输入", data, type_result.data, 3)
            return
        await state.step(3, "输入搜索词", "done", f"已输入“{keyword}”")

        before_search_url = self._current_url()
        press_result = await state.tool("browser_press_key", browser_press_key("Enter"))
        if await self._fail_or_break(ctx, state, press_result, data, 4, internal_code="SEARCH_TRIGGER_FAILED"):
            return
        await asyncio.sleep(2)
        if self._domain_error():
            await self._complete_internal_error(ctx, state, "DOMAIN_REDIRECT_BLOCKED", "搜索后跳转到了非白名单域名", data, {}, 4)
            return
        state.checkpoint = "SEARCH_SUBMITTED"
        await state.step(4, "触发搜索", "done", "已发送 Enter 触发搜索")

        result_snapshot = await state.tool("browser_snapshot", browser_snapshot())
        if await self._maybe_circuit_break(ctx, state, data):
            return
        if result_snapshot.status != "success":
            await asyncio.sleep(1)
            result_snapshot = await state.tool("browser_snapshot", browser_snapshot())
            if await self._maybe_circuit_break(ctx, state, data):
                return
        if result_snapshot.status != "success":
            await self._complete_failed(ctx, state, result_snapshot, data, 5)
            return
        state.current_snapshot_id = result_snapshot.data.get("snapshot_id")
        data["search_url"] = result_snapshot.data.get("url") or self._current_url()
        data["before_search_url"] = before_search_url
        video_ref = self._find_first_video_ref(result_snapshot.data)
        if not video_ref:
            await self._complete_internal_error(ctx, state, "VIDEO_RESULT_NOT_FOUND", "未找到第一个安全视频结果", data, result_snapshot.data, 5)
            return
        state.checkpoint = "SEARCH_RESULT_PAGE_LOADED"
        await state.step(5, "识别搜索结果", "done", f"已选择视频结果 ref={video_ref['ref']}")

        click_result = await state.tool(
            "browser_click_ref",
            browser_click_ref(video_ref["ref"], video_ref["snapshot_id"]),
        )
        if await self._maybe_circuit_break(ctx, state, data):
            return
        if click_result.status != "success":
            retry_snapshot = await state.tool("browser_snapshot", browser_snapshot())
            if await self._maybe_circuit_break(ctx, state, data):
                return
            if retry_snapshot.status == "success":
                state.current_snapshot_id = retry_snapshot.data.get("snapshot_id")
                video_ref = self._find_first_video_ref(retry_snapshot.data)
                if video_ref:
                    click_result = await state.tool(
                        "browser_click_ref",
                        browser_click_ref(video_ref["ref"], video_ref["snapshot_id"]),
                    )
                    if await self._maybe_circuit_break(ctx, state, data):
                        return
        if click_result.status != "success":
            await self._complete_internal_error(ctx, state, "VIDEO_RESULT_NOT_INTERACTABLE", "视频结果不可点击", data, click_result.data, 6)
            return
        await asyncio.sleep(3)
        if self._domain_error():
            await self._complete_internal_error(ctx, state, "DOMAIN_REDIRECT_BLOCKED", "点击视频后跳转到了非白名单域名", data, click_result.data, 6)
            return
        state.checkpoint = "VIDEO_RESULT_CLICKED"
        await state.step(6, "点击视频结果", "done", "已点击第一个相关视频")

        video_snapshot = await state.tool("browser_snapshot", browser_snapshot())
        if await self._maybe_circuit_break(ctx, state, data):
            return
        if video_snapshot.status != "success" or "/video/" not in self._current_url():
            await asyncio.sleep(2)
            video_snapshot = await state.tool("browser_snapshot", browser_snapshot())
            if await self._maybe_circuit_break(ctx, state, data):
                return
        if video_snapshot.status != "success" or "/video/" not in self._current_url():
            await self._complete_internal_error(ctx, state, "VIDEO_PAGE_LOAD_TIMEOUT", "视频页未在预期时间内加载", data, video_snapshot.data, 7)
            return
        state.current_snapshot_id = video_snapshot.data.get("snapshot_id")
        data["video_url"] = video_snapshot.data.get("url") or self._current_url()
        data["video_title"] = video_snapshot.data.get("title")
        state.checkpoint = "VIDEO_PAGE_LOADED"
        await state.step(7, "识别视频页", "done", "已进入视频页并生成 snapshot")

        play_result = await state.tool(
            "browser_try_play_video",
            browser_try_play_video(state.current_snapshot_id, allow_muted_fallback=False),
        )
        if await self._maybe_circuit_break(ctx, state, data):
            return
        if play_result.status != "success" and (play_result.error or {}).get("internal_code") in {
            "VIDEO_PLAY_FAILED_NOT_INTERACTABLE",
            "VIDEO_PLAY_FAILED_VIDEO_NOT_FOUND",
            "VIDEO_PLAY_FAILED_TIMEOUT",
        }:
            retry_snapshot = await state.tool("browser_snapshot", browser_snapshot())
            if await self._maybe_circuit_break(ctx, state, data):
                return
            if retry_snapshot.status == "success":
                state.current_snapshot_id = retry_snapshot.data.get("snapshot_id")
                play_result = await state.tool(
                    "browser_try_play_video",
                    browser_try_play_video(state.current_snapshot_id, allow_muted_fallback=False),
                )
                if await self._maybe_circuit_break(ctx, state, data):
                    return
        data["playback"] = play_result.data
        state.checkpoint = "PLAYBACK_ATTEMPTED"
        if play_result.status == "success":
            await state.step(8, "尝试播放并验证", "done", play_result.message)
            observation = ctx.reporter.build_observation(data=data)
            await ctx.reporter.send_task_complete(
                status="success",
                message="已搜索并播放相关视频",
                final_observation=observation,
                total_steps=state.step_updates,
            )
            return

        internal_code = (play_result.error or {}).get("internal_code")
        if internal_code in {"VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED", "VIDEO_PLAY_FAILED_LOGIN_REQUIRED"}:
            await state.step(8, "尝试播放并验证", "warning", play_result.message)
            resume_point = "AFTER_PERMISSION_POPUP" if internal_code == "VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED" else "AFTER_LOGIN_POPUP"
            human_response = await self._human_confirmation(ctx, state, play_result.error or {}, resume_point)
            if not human_response or human_response.get("selected_option") == "cancel":
                observation = ctx.reporter.build_observation(data=data, error=play_result.error)
                await ctx.reporter.send_task_complete(
                    status="failed",
                    message="任务已取消或人工确认超时",
                    final_observation=observation,
                    total_steps=state.step_updates,
                )
                return
            retry_snapshot = await state.tool("browser_snapshot", browser_snapshot())
            if await self._maybe_circuit_break(ctx, state, data):
                return
            if retry_snapshot.status == "success":
                state.current_snapshot_id = retry_snapshot.data.get("snapshot_id")
                play_result = await state.tool(
                    "browser_try_play_video",
                    browser_try_play_video(state.current_snapshot_id, allow_muted_fallback=False),
                )
                if await self._maybe_circuit_break(ctx, state, data):
                    return
                data["playback"] = play_result.data
                observation = ctx.reporter.build_observation(data=data, error=None if play_result.status == "success" else play_result.error)
                await ctx.reporter.send_task_complete(
                    status="success" if play_result.status == "success" else "failed",
                    message=play_result.message,
                    final_observation=observation,
                    total_steps=state.step_updates,
                )
                return
            await self._complete_failed(ctx, state, retry_snapshot, data, 8)
            return

        await self._complete_failed(ctx, state, play_result, data, 8)

    async def _snapshot_with_retry(
        self, state: "_MovieState", tool_label: str, internal_code: str, retry: bool = True
    ) -> ToolResult:
        result = await state.tool("browser_snapshot", browser_snapshot())
        if result.status != "success" and retry:
            await asyncio.sleep(1)
            result = await state.tool("browser_snapshot", browser_snapshot())
        if result.status != "success":
            result.error = _map_error(internal_code, tool_label)
        return result

    async def _fail_or_break(
        self,
        ctx: SkillContext,
        state: "_MovieState",
        result: ToolResult,
        data: dict[str, Any],
        total_steps: int,
        internal_code: str | None = None,
    ) -> bool:
        if await self._maybe_circuit_break(ctx, state, data):
            return True
        if result.status == "success":
            return False
        if internal_code:
            result.error = _map_error(internal_code, result.message)
        await self._complete_failed(ctx, state, result, data, total_steps)
        return True

    async def _complete_internal_error(
        self,
        ctx: SkillContext,
        state: "_MovieState",
        internal_code: str,
        message: str,
        data: dict[str, Any],
        extra_data: dict[str, Any],
        total_steps: int,
    ) -> None:
        error = _map_error(internal_code, message)
        data.update({"last_data": extra_data})
        observation = ctx.reporter.build_observation(data=data, error=error)
        await ctx.reporter.send_step_update(total_steps, "Movie_Play_Skill 失败", "failed", message)
        state.step_updates += 1
        await ctx.reporter.send_task_complete(
            status="failed",
            message=message,
            final_observation=observation,
            total_steps=state.step_updates,
        )

    async def _complete_failed(
        self,
        ctx: SkillContext,
        state: "_MovieState",
        result: ToolResult,
        data: dict[str, Any],
        total_steps: int,
    ) -> None:
        observation = ctx.reporter.build_observation(data={**data, **(result.data or {})}, error=result.error)
        await ctx.reporter.send_step_update(total_steps, "Movie_Play_Skill 失败", "failed", result.message)
        state.step_updates += 1
        await ctx.reporter.send_task_complete(
            status="failed",
            message=result.message,
            final_observation=observation,
            total_steps=state.step_updates,
        )

    async def _maybe_circuit_break(self, ctx: SkillContext, state: "_MovieState", data: dict[str, Any]) -> bool:
        if state.tool_calls <= MAX_TOOL_CALLS and state.consecutive_failures < 3:
            return False
        reason = "MAX_MOVIE_STEPS_EXCEEDED" if state.tool_calls > MAX_TOOL_CALLS else "MOVIE_CIRCUIT_BREAKER"
        error = _map_error(reason, "Movie_Play_Skill 触发硬熔断")
        payload = {
            "type": "circuit_breaker",
            "task_id": ctx.task_id,
            "skill_name": ctx.skill_name,
            "reason": reason,
            "message": "执行步骤过多或连续失败，已暂停并等待用户确认",
            "last_error": error,
            "pause_context": {
                "resume_point": "AFTER_CIRCUIT_BREAKER",
                "previous_safe_checkpoint": state.checkpoint,
                "current_url": self._current_url(),
                "snapshot_id": state.current_snapshot_id,
            },
            "timestamp": int(time.time() * 1000),
        }
        await ctx.reporter.websocket_client.send_json(payload)
        await self._human_confirmation(ctx, state, error, "AFTER_CIRCUIT_BREAKER")
        observation = ctx.reporter.build_observation(data=data, error=error)
        await ctx.reporter.send_task_complete(
            status="failed",
            message="任务触发熔断，已停止自动执行",
            final_observation=observation,
            total_steps=state.step_updates,
        )
        return True

    async def _human_confirmation(
        self,
        ctx: SkillContext,
        state: "_MovieState",
        error: dict[str, Any],
        resume_point: str,
    ) -> dict[str, Any] | None:
        payload = {
            "type": "human_confirmation_required",
            "task_id": ctx.task_id,
            "skill_name": ctx.skill_name,
            "reason": error.get("code"),
            "message": error.get("suggestion") or "请在电脑端处理后点击继续",
            "pause_context": {
                "resume_point": resume_point,
                "previous_safe_checkpoint": state.checkpoint,
                "current_url": self._current_url(),
                "snapshot_id": state.current_snapshot_id,
                "last_error": error,
            },
            "options": [
                {"id": "continue", "label": "我已处理，继续执行"},
                {"id": "cancel", "label": "取消任务"},
            ],
            "timeout_ms": HUMAN_CONFIRMATION_TIMEOUT_MS,
            "timestamp": int(time.time() * 1000),
        }
        await ctx.reporter.websocket_client.send_json(payload)
        return await ctx.agent_core.wait_for_human_response(
            ctx.task_id,
            timeout_seconds=HUMAN_CONFIRMATION_TIMEOUT_MS / 1000,
        )

    def _find_searchbox_ref(self, snapshot_data: dict[str, Any]) -> dict[str, Any] | None:
        for item in snapshot_data.get("refs_preview") or []:
            role = str(item.get("role") or "").lower()
            haystack = " ".join(str(item.get(key) or "") for key in ("role", "name", "text", "element_type")).lower()
            if item.get("is_password"):
                continue
            if role not in {"searchbox", "textbox"} and not any(token in haystack for token in ("搜索", "search", "bilibili")):
                continue
            if item.get("visible") and item.get("enabled") and item.get("editable") and item.get("interactable"):
                return item
        return None

    def _find_first_video_ref(self, snapshot_data: dict[str, Any]) -> dict[str, Any] | None:
        excluded = ("广告", "直播", "番剧", "会员购", "登录", "下载", "app", "支付", "评论", "弹幕")
        for item in snapshot_data.get("refs_preview") or []:
            role = str(item.get("role") or "").lower()
            href = str(item.get("href") or "")
            haystack = " ".join(str(item.get(key) or "") for key in ("name", "text", "href")).lower()
            if role not in {"link", "button"}:
                continue
            if not item.get("visible") or not item.get("enabled") or not item.get("interactable"):
                continue
            if any(token in haystack for token in excluded):
                continue
            if "/video/" in href or "/video/" in haystack or "bv" in href.lower():
                return item
        return None

    def _extract_keyword(self, keyword: str) -> str:
        cleaned = str(keyword or "").strip()
        return cleaned[:80] or DEFAULT_KEYWORD

    def _current_url(self) -> str:
        page = browser_session.page
        return page.url if page is not None and not page.is_closed() else ""

    def _domain_error(self) -> dict[str, str] | None:
        return current_url_error(self._current_url())


class _MovieState:
    def __init__(self, ctx: SkillContext) -> None:
        self.ctx = ctx
        self.tool_calls = 0
        self.step_updates = 0
        self.current_snapshot_id: str | None = None
        self.checkpoint = "INIT"
        self.last_tool_name: str | None = None
        self.consecutive_failures = 0

    async def tool(self, tool_name: str, coro) -> ToolResult:
        self.tool_calls += 1
        result = await coro
        if result.status == "success":
            self.consecutive_failures = 0
        elif self.last_tool_name == tool_name:
            self.consecutive_failures += 1
        else:
            self.consecutive_failures = 1
        self.last_tool_name = tool_name
        return result

    async def step(self, step_index: int, step_name: str, status: str, message: str) -> None:
        self.step_updates += 1
        await self.ctx.reporter.send_step_update(
            step_index=step_index,
            step_name=step_name,
            status=status,
            message=message,
            progress={
                "current_step": step_index,
                "estimated_total_steps": TOTAL_STEPS,
                "percentage": int(step_index / TOTAL_STEPS * 100),
            },
        )


def _map_error(internal_code: str, detail: str) -> dict[str, str]:
    standard_code, suggestion = ERROR_MAP.get(internal_code, ("ELEMENT_NOT_INTERACTABLE", "请重新识别页面后重试"))
    return {
        "code": standard_code,
        "detail": f"{detail} (internal: {internal_code})",
        "internal_code": internal_code,
        "suggestion": suggestion,
    }
