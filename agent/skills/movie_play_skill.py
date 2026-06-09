from __future__ import annotations

import asyncio
import base64
import time
from typing import Any
from urllib.parse import quote_plus

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.browser.browser_security import current_url_error
from tools.browser.browser_session import browser_session
from tools.browser.browser_tools import browser_click_ref, browser_open, browser_press_key, browser_snapshot, browser_type_ref
from tools.browser.browser_verify import browser_try_play_video
from tools.tool_result import ToolResult


DEFAULT_KEYWORD = "热门电影预告片"
TOTAL_STEPS = 10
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
        data["before_search_url"] = before_search_url
        press_result = await state.tool("browser_press_key", browser_press_key("Enter"))
        if await self._fail_or_break(ctx, state, press_result, data, 4, internal_code="SEARCH_TRIGGER_FAILED"):
            return
        await asyncio.sleep(3)
        if self._domain_error():
            await self._complete_internal_error(ctx, state, "DOMAIN_REDIRECT_BLOCKED", "搜索后跳转到了非白名单域名", data, {}, 4)
            return
        state.checkpoint = "SEARCH_SUBMITTED"
        await state.step(4, "尝试 Enter 搜索", "done", "已发送 Enter 触发搜索")

        search_url = self._current_url()
        data["search_url_after_enter"] = search_url
        if self._is_search_result_url(search_url):
            await state.step(5, "校验搜索结果页", "done", f"已进入搜索结果页：{search_url}")
        else:
            data["enter_failed"] = {
                "before_search_url": before_search_url,
                "after_enter_url": search_url,
            }
            print(f"[movie_play] enter_failed {data['enter_failed']}")
            await state.step(5, "校验搜索结果页", "warning", "Enter 后页面未跳转，尝试点击搜索按钮")
            button_snapshot = await state.tool("browser_snapshot", browser_snapshot())
            if await self._maybe_circuit_break(ctx, state, data):
                return
            if button_snapshot.status != "success":
                await self._complete_failed(ctx, state, button_snapshot, data, 5)
                return
            state.current_snapshot_id = button_snapshot.data.get("snapshot_id")
            search_button_ref = self._find_search_button_ref(button_snapshot.data, search_ref)
            if search_button_ref:
                click_search_result = await state.tool(
                    "browser_click_ref",
                    browser_click_ref(search_button_ref["ref"], search_button_ref["snapshot_id"]),
                )
                if await self._maybe_circuit_break(ctx, state, data):
                    return
                if click_search_result.status == "success":
                    await asyncio.sleep(3)
                    if self._domain_error():
                        await self._complete_internal_error(ctx, state, "DOMAIN_REDIRECT_BLOCKED", "点击搜索按钮后跳转到了非白名单域名", data, {}, 5)
                        return
                    search_url = self._current_url()
                    data["search_url_after_button"] = search_url
                else:
                    data["button_click_failed"] = {
                        "message": click_search_result.message,
                        "error": click_search_result.error,
                    }
                    print(f"[movie_play] button_click_failed {data['button_click_failed']}")
            else:
                data["button_click_skipped"] = {
                    "reason": "reliable_search_button_not_found",
                    "detail": self._search_failure_detail(button_snapshot.data),
                }
                print(f"[movie_play] button_click_skipped {data['button_click_skipped']}")

            if self._is_search_result_url(search_url):
                await state.step(6, "点击搜索按钮", "done", f"已通过搜索按钮进入搜索结果页：{search_url}")
            else:
                fallback_url = "https://search.bilibili.com/all?keyword=" + quote_plus(keyword)
                fallback = {
                    "type": "search_url_fallback",
                    "reason": "search_navigation_failed",
                    "url": fallback_url,
                    "after_enter_url": data.get("search_url_after_enter"),
                    "after_button_url": data.get("search_url_after_button") or self._current_url(),
                }
                data["fallbacks"].append(fallback)
                data["search_url_fallback_used"] = fallback
                print(f"[movie_play] search_url_fallback_used {fallback}")
                await state.step(6, "搜索按钮未生效，使用 URL fallback", "warning", "Enter 和搜索按钮均未触发跳转，使用搜索结果页 URL 兜底")
                fallback_open = await state.tool("browser_open", browser_open(fallback_url))
                if await self._fail_or_break(ctx, state, fallback_open, data, 6):
                    return
                search_url = fallback_open.data.get("url") or self._current_url()

        if not self._is_search_result_url(search_url):
            data["search_navigation_detail"] = {
                "before_search_url": before_search_url,
                "current_url": search_url,
                "fallbacks": data["fallbacks"],
            }
            await self._complete_internal_error(ctx, state, "SEARCH_TRIGGER_FAILED", "未能进入 B 站搜索结果页", data, data["search_navigation_detail"], 6)
            return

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
        video_ref = self._find_first_video_ref(result_snapshot.data)
        if not video_ref:
            await self._complete_internal_error(
                ctx,
                state,
                "VIDEO_RESULT_NOT_FOUND",
                "未找到第一个安全视频结果",
                data,
                self._search_failure_detail(result_snapshot.data),
                7,
            )
            return
        state.checkpoint = "SEARCH_RESULT_PAGE_LOADED"
        await self._capture_thumbnail(state, data, "search_results_page")
        await state.step(7, "识别搜索结果", "done", f"已选择视频结果 ref={video_ref['ref']}")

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
        active_page_url = click_result.data.get("active_page_url") or click_result.data.get("url") or self._current_url()
        data["video_click"] = click_result.data
        data["active_page_url_after_click"] = active_page_url
        state.checkpoint = "VIDEO_RESULT_CLICKED"
        await state.step(8, "打开视频页面", "done", f"已点击第一个相关视频，当前页面：{active_page_url}")

        video_snapshot = await state.tool("browser_snapshot", browser_snapshot())
        if await self._maybe_circuit_break(ctx, state, data):
            return
        snapshot_url = (video_snapshot.data or {}).get("url") or self._current_url()
        active_page_url = snapshot_url or active_page_url
        data["active_page_url_after_snapshot"] = active_page_url
        if not self._is_video_url(active_page_url):
            await asyncio.sleep(2)
            video_snapshot = await state.tool("browser_snapshot", browser_snapshot())
            if await self._maybe_circuit_break(ctx, state, data):
                return
            snapshot_url = (video_snapshot.data or {}).get("url") or self._current_url()
            active_page_url = snapshot_url or active_page_url
            data["active_page_url_after_retry_snapshot"] = active_page_url
        if not self._is_video_url(active_page_url):
            detail = {
                **(video_snapshot.data or {}),
                "active_page_url": active_page_url,
                "click_result": click_result.data,
                "detail": "点击结果后未切换到视频详情页",
            }
            await self._complete_internal_error(ctx, state, "VIDEO_PAGE_LOAD_TIMEOUT", "点击结果后未切换到视频详情页", data, detail, 7)
            return
        data["video_url"] = active_page_url
        if video_snapshot.status == "success":
            state.current_snapshot_id = video_snapshot.data.get("snapshot_id")
            data["video_title"] = video_snapshot.data.get("title")
        else:
            data["video_snapshot_error"] = {
                "status": video_snapshot.status,
                "message": video_snapshot.message,
                "error": video_snapshot.error,
            }
        state.checkpoint = "VIDEO_PAGE_LOADED"
        await self._capture_thumbnail(state, data, "video_page")
        if video_snapshot.status != "success":
            await state.step(9, "识别视频页", "warning", "已进入视频页，但 snapshot 失败；按视频 URL 成功标准继续")
            observation = ctx.reporter.build_observation(
                data=data,
                error=video_snapshot.error,
                screenshot_thumbnail=state.screenshot_thumbnail,
                screenshot_unavailable_reason=state.screenshot_unavailable_reason,
            )
            await ctx.reporter.send_task_complete(
                status="success",
                message="已打开视频页，可能需要用户手动播放或登录",
                final_observation=observation,
                total_steps=state.step_updates,
            )
            return
        await state.step(9, "识别视频页", "done", "已进入视频页并生成 snapshot")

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
            await state.step(10, "任务完成", "done", play_result.message)
            observation = ctx.reporter.build_observation(
                data=data,
                screenshot_thumbnail=state.screenshot_thumbnail,
                screenshot_unavailable_reason=state.screenshot_unavailable_reason,
            )
            await ctx.reporter.send_task_complete(
                status="success",
                message="已打开视频页，可能需要用户手动播放或登录",
                final_observation=observation,
                total_steps=state.step_updates,
            )
            return

        await state.step(10, "任务完成", "warning", "已打开视频页，可能需要用户手动播放或登录")
        observation = ctx.reporter.build_observation(
            data=data,
            error=play_result.error,
            screenshot_thumbnail=state.screenshot_thumbnail,
            screenshot_unavailable_reason=state.screenshot_unavailable_reason,
        )
        await ctx.reporter.send_task_complete(
            status="success",
            message="已打开视频页，可能需要用户手动播放或登录",
            final_observation=observation,
            total_steps=state.step_updates,
        )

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
        await self._capture_thumbnail(state, data, "failure_page")
        observation = ctx.reporter.build_observation(
            data=data,
            error=error,
            screenshot_thumbnail=state.screenshot_thumbnail,
            screenshot_unavailable_reason=state.screenshot_unavailable_reason,
        )
        await state.step(total_steps, "Movie_Play_Skill 失败", "failed", message)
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
        await self._capture_thumbnail(state, data, "failure_page")
        observation = ctx.reporter.build_observation(
            data={**data, **(result.data or {})},
            error=result.error,
            screenshot_thumbnail=state.screenshot_thumbnail,
            screenshot_unavailable_reason=state.screenshot_unavailable_reason,
        )
        await state.step(total_steps, "Movie_Play_Skill 失败", "failed", result.message)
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
        await self._capture_thumbnail(state, data, "failure_page")
        observation = ctx.reporter.build_observation(
            data=data,
            error=error,
            screenshot_thumbnail=state.screenshot_thumbnail,
            screenshot_unavailable_reason=state.screenshot_unavailable_reason,
        )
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
        candidates = []
        for item in snapshot_data.get("refs_preview") or []:
            role = str(item.get("role") or "").lower()
            haystack = " ".join(str(item.get(key) or "") for key in ("role", "name", "text", "element_type")).lower()
            if item.get("is_password"):
                continue
            if role not in {"searchbox", "textbox"}:
                continue
            if item.get("visible") and item.get("enabled") and item.get("editable") and item.get("interactable"):
                box = item.get("bounding_box") or {}
                score = 0
                if any(token in haystack for token in ("搜索", "search", "bilibili")):
                    score += 4
                if int(box.get("y") or 9999) <= 180:
                    score += 2
                if role == "searchbox":
                    score += 1
                candidates.append((score, item))
        if not candidates:
            return None
        candidates.sort(key=lambda pair: pair[0], reverse=True)
        return candidates[0][1]

    def _find_search_button_ref(
        self,
        snapshot_data: dict[str, Any],
        search_ref: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        refs = snapshot_data.get("refs_preview") or []
        explicit_matches: list[tuple[int, dict[str, Any]]] = []
        excluded_tokens = (
            "account",
            "big",
            "大会员",
            "会员购",
            "下载客户端",
            "下载",
            "登录",
            "支付",
            "广告",
            "app.bilibili.com",
            "account.bilibili.com",
        )

        for index, item in enumerate(refs):
            role = str(item.get("role") or "").lower()
            label_haystack = " ".join(str(item.get(key) or "") for key in ("name", "text")).lower()
            full_haystack = " ".join(str(item.get(key) or "") for key in ("name", "text", "href")).lower()
            if role != "button":
                continue
            if not item.get("visible") or not item.get("enabled") or not item.get("interactable"):
                continue
            if any(blocked in full_haystack for blocked in excluded_tokens):
                continue

            box = item.get("bounding_box") or {}
            y = int(box.get("y") or 9999)
            score = 0
            if "搜索" in label_haystack or "search" in label_haystack:
                score += 10
            if y <= 180:
                score += 2
            if score >= 10:
                explicit_matches.append((score - index, item))

        if explicit_matches:
            explicit_matches.sort(key=lambda pair: pair[0], reverse=True)
            return explicit_matches[0][1]
        return None

    def _find_first_video_ref(self, snapshot_data: dict[str, Any]) -> dict[str, Any] | None:
        excluded_hrefs = (
            "account.bilibili.com",
            "space.bilibili.com",
            "show.bilibili.com",
            "app.bilibili.com",
            "live.bilibili.com",
            "manga.bilibili.com",
            "game.bilibili.com",
        )
        excluded_tokens = (
            "客服",
            "顶部",
            "分页",
            "大会员",
            "下载客户端",
            "广告",
            "登录",
            "支付",
        )
        video_candidates: list[tuple[int, int, dict[str, Any]]] = []
        bangumi_candidates: list[tuple[int, int, dict[str, Any]]] = []
        for index, item in enumerate(snapshot_data.get("refs_preview") or []):
            role = str(item.get("role") or "").lower()
            href = str(item.get("href") or "")
            name = str(item.get("name") or "")
            text = str(item.get("text") or "")
            haystack = " ".join((name, text, href)).lower()
            if role != "link":
                continue
            if not item.get("visible") or not item.get("enabled") or not item.get("interactable"):
                continue
            href_lower = href.lower()
            if any(token in href_lower for token in excluded_hrefs):
                continue
            if any(token in haystack for token in excluded_tokens):
                continue
            if "/video/" in href_lower or "bv" in href_lower:
                video_candidates.append((self._score_video_candidate(item), -index, item))
            elif "/bangumi/play" in href_lower:
                bangumi_candidates.append((self._score_video_candidate(item), -index, item))

        if video_candidates:
            video_candidates.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
            return video_candidates[0][2]
        if bangumi_candidates:
            bangumi_candidates.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
            return bangumi_candidates[0][2]
        return None

    def _search_failure_detail(self, snapshot_data: dict[str, Any]) -> dict[str, Any]:
        refs_preview = snapshot_data.get("refs_preview") or []
        sample_refs = []
        for item in refs_preview:
            role = str(item.get("role") or "").lower()
            if role not in {"link", "button", "clickable"} or not item.get("visible"):
                continue
            sample_refs.append(
                {
                    "ref": item.get("ref"),
                    "role": item.get("role"),
                    "name": item.get("name"),
                    "text": item.get("text"),
                    "href": item.get("href"),
                    "visible": item.get("visible"),
                    "enabled": item.get("enabled"),
                    "interactable": item.get("interactable"),
                }
            )
            if len(sample_refs) >= 10:
                break
        return {
            "current_url": snapshot_data.get("url") or self._current_url(),
            "page_title": snapshot_data.get("title"),
            "ref_count": snapshot_data.get("ref_count", len(refs_preview)),
            "sample_refs": sample_refs,
        }

    def _is_search_result_url(self, url: str) -> bool:
        normalized = (url or "").lower()
        return "search.bilibili.com" in normalized and (
            "keyword=" in normalized or "/all?" in normalized or "/video?" in normalized
        )

    def _is_video_url(self, url: str) -> bool:
        normalized = (url or "").lower()
        return "/video/" in normalized or "/bv" in normalized or "bv" in normalized or "/bangumi/play" in normalized

    def _score_video_candidate(self, item: dict[str, Any]) -> int:
        name = str(item.get("name") or "")
        text = str(item.get("text") or "")
        label = (name or text).strip()
        label_lower = label.lower()
        score = 0
        if name.strip():
            score += 8
        if 6 <= len(label) <= 80:
            score += 8
        if any(token in label_lower for token in ("播放", "弹幕", "时长", "观看", "view", "views")):
            score -= 6
        if any(char in label for char in ("《", "》", "：", "！", "?", "？", "-", "_")):
            score += 2
        if len(label) <= 5:
            score -= 8
        box = item.get("bounding_box") or {}
        if int(box.get("w") or 0) >= 120:
            score += 2
        return score

    def _horizontal_distance(self, left_box: dict[str, Any], right_box: dict[str, Any]) -> int:
        left_x = int(left_box.get("x") or 0)
        left_w = int(left_box.get("w") or left_box.get("width") or 0)
        right_x = int(right_box.get("x") or 0)
        return abs(right_x - (left_x + left_w))

    def _extract_keyword(self, keyword: str) -> str:
        cleaned = str(keyword or "").strip()
        return cleaned[:80] or DEFAULT_KEYWORD

    def _current_url(self) -> str:
        page = browser_session.page
        return page.url if page is not None and not page.is_closed() else ""

    def _domain_error(self) -> dict[str, str] | None:
        return current_url_error(self._current_url())

    async def _capture_thumbnail(self, state: "_MovieState", data: dict[str, Any], label: str) -> None:
        page = browser_session.page
        if page is None or page.is_closed():
            state.screenshot_thumbnail = None
            state.screenshot_unavailable_reason = "browser_page_closed"
            data["screenshot_unavailable_reason"] = state.screenshot_unavailable_reason
            return

        try:
            for quality in (60, 45, 35):
                image_bytes = await page.screenshot(type="jpeg", quality=quality, full_page=False, timeout=3000)
                encoded = base64.b64encode(image_bytes).decode("ascii")
                thumbnail = f"data:image/jpeg;base64,{encoded}"
                if len(thumbnail) <= 100 * 1024:
                    state.screenshot_thumbnail = thumbnail
                    state.screenshot_unavailable_reason = None
                    data.setdefault("screenshot_capture_points", []).append(
                        {"label": label, "quality": quality, "base64_size": len(thumbnail)}
                    )
                    data.pop("screenshot_unavailable_reason", None)
                    return

            state.screenshot_thumbnail = None
            state.screenshot_unavailable_reason = "screenshot_exceeds_100kb"
            data["screenshot_unavailable_reason"] = state.screenshot_unavailable_reason
        except Exception as exc:
            state.screenshot_thumbnail = None
            state.screenshot_unavailable_reason = repr(exc)
            data["screenshot_unavailable_reason"] = state.screenshot_unavailable_reason
            print(f"[movie_play] screenshot_unavailable label={label} reason={exc!r}")


class _MovieState:
    def __init__(self, ctx: SkillContext) -> None:
        self.ctx = ctx
        self.tool_calls = 0
        self.step_updates = 0
        self.current_snapshot_id: str | None = None
        self.checkpoint = "INIT"
        self.last_tool_name: str | None = None
        self.consecutive_failures = 0
        self.screenshot_thumbnail: str | None = None
        self.screenshot_unavailable_reason: str | None = None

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
            screenshot_thumbnail=self.screenshot_thumbnail,
            screenshot_unavailable_reason=self.screenshot_unavailable_reason,
        )


def _map_error(internal_code: str, detail: str) -> dict[str, str]:
    standard_code, suggestion = ERROR_MAP.get(internal_code, ("ELEMENT_NOT_INTERACTABLE", "请重新识别页面后重试"))
    return {
        "code": standard_code,
        "detail": f"{detail} (internal: {internal_code})",
        "internal_code": internal_code,
        "suggestion": suggestion,
    }
