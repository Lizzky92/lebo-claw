from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import urlparse

from tools.browser.browser_security import current_url_error
from tools.browser.browser_session import browser_session
from tools.browser.browser_tools import browser_click_ref
from tools.tool_result import ToolResult


async def verify_page_loaded() -> ToolResult:
    try:
        await browser_session.ensure_started()
        page = browser_session.page
        if page is None or page.is_closed():
            return _page_closed_result()

        url_error = current_url_error(page.url)
        if url_error:
            print(f"[browser] DOMAIN_NOT_ALLOWED {url_error['detail']}")
            return ToolResult(status="failed", message="当前页面不在浏览器白名单内", error=url_error)

        ready_state = await page.evaluate("document.readyState")
        if ready_state in {"interactive", "complete"}:
            print("[browser] browser_verify result=page_loaded")
            return ToolResult(
                status="success",
                message="页面已加载",
                data={"url": page.url, "ready_state": ready_state},
            )

        return ToolResult(
            status="failed",
            message="页面尚未加载完成",
            data={"url": page.url, "ready_state": ready_state},
            error={
                "code": "BROWSER_VERIFY_FAILED",
                "detail": f"document.readyState={ready_state}",
                "suggestion": "请稍后重新验证页面加载状态",
            },
        )
    except Exception as exc:
        return _verify_error(exc)


async def verify_url_contains(text: str) -> ToolResult:
    try:
        await browser_session.ensure_started()
        page = browser_session.page
        if page is None or page.is_closed():
            return _page_closed_result()

        url_error = current_url_error(page.url)
        if url_error:
            print(f"[browser] DOMAIN_NOT_ALLOWED {url_error['detail']}")
            return ToolResult(status="failed", message="当前页面不在浏览器白名单内", error=url_error)

        if text and text in page.url:
            print(f"[browser] browser_verify result=url_contains text={text}")
            return ToolResult(
                status="success",
                message="URL 验证成功",
                data={"url": page.url, "contains": text},
            )

        return ToolResult(
            status="failed",
            message="URL 未包含指定文本",
            data={"url": page.url, "contains": text},
            error={
                "code": "BROWSER_VERIFY_FAILED",
                "detail": f"text={text} not in url={page.url}",
                "suggestion": "请重新 snapshot 检查当前页面是否已发生预期跳转",
            },
        )
    except Exception as exc:
        return _verify_error(exc)


async def verify_title_exists() -> ToolResult:
    try:
        await browser_session.ensure_started()
        page = browser_session.page
        if page is None or page.is_closed():
            return _page_closed_result()

        url_error = current_url_error(page.url)
        if url_error:
            print(f"[browser] DOMAIN_NOT_ALLOWED {url_error['detail']}")
            return ToolResult(status="failed", message="当前页面不在浏览器白名单内", error=url_error)

        title = await page.title()
        if title:
            print("[browser] browser_verify result=title_exists")
            return ToolResult(status="success", message="页面标题存在", data={"url": page.url, "title": title})

        return ToolResult(
            status="failed",
            message="页面标题为空",
            data={"url": page.url, "title": title},
            error={
                "code": "BROWSER_VERIFY_FAILED",
                "detail": "page.title() returned empty string",
                "suggestion": "请重新 snapshot 检查页面状态",
            },
        )
    except Exception as exc:
        return _verify_error(exc)


async def browser_try_play_video(
    snapshot_id: str,
    allow_muted_fallback: bool = False,
    allow_muted_fallback_reason: str | None = None,
) -> ToolResult:
    try:
        await browser_session.ensure_started()
        page = browser_session.page
        if page is None or page.is_closed():
            return _page_closed_result()

        domain_error = _bilibili_video_domain_error(page.url)
        if domain_error:
            return ToolResult(status="failed", message="当前页面不允许执行视频播放验证", error=domain_error)

        if snapshot_id != browser_session.ref_store.current_snapshot_id:
            return _play_failed(
                "视频播放 ref 已过期",
                "VIDEO_PLAY_FAILED_NOT_INTERACTABLE",
                "ELEMENT_NOT_INTERACTABLE",
                {
                    "url": page.url,
                    "snapshot_id": snapshot_id,
                    "current_snapshot_id": browser_session.ref_store.current_snapshot_id,
                    "failure_reason": "snapshot_expired",
                },
                "请重新 browser_snapshot 后再尝试播放",
            )

        login_probe = await _detect_login_required(page)
        if login_probe.get("login_required"):
            return _play_failed(
                "视频播放需要登录或被登录弹窗阻挡",
                "VIDEO_PLAY_FAILED_LOGIN_REQUIRED",
                "LOGIN_REQUIRED",
                {"url": page.url, **login_probe, "failure_reason": "login_required"},
                "请用户手动处理登录弹窗后继续",
            )

        click_data = await _click_play_button_ref(snapshot_id)
        probe_before = await _find_video_probe(page, action="probe")
        if not probe_before.get("has_video"):
            probe_before["play_button_click"] = click_data
            return _play_failed(
                "页面未找到 video 元素",
                "VIDEO_PLAY_FAILED_VIDEO_NOT_FOUND",
                "ELEMENT_NOT_FOUND",
                {**probe_before, "url": page.url, "muted_fallback_used": False, "failure_reason": "video_not_found"},
                "请重新识别页面结构后重试一次",
            )

        play_probe = await _find_video_probe(page, action="play")
        play_probe["play_button_click"] = click_data

        if play_probe.get("play_rejection_name") == "NotAllowedError":
            if allow_muted_fallback and allow_muted_fallback_reason:
                muted_probe = await _find_video_probe(page, action="muted_play")
                muted_probe["play_button_click"] = click_data
                muted_probe["allow_muted_fallback_reason"] = allow_muted_fallback_reason
                muted_probe["muted_fallback_used"] = True
                return await _verify_playback_growth(
                    page,
                    muted_probe,
                    success_message="已以静音方式尝试播放，可能需要用户手动取消静音",
                )

            play_probe["muted_fallback_used"] = False
            return _play_failed(
                "浏览器自动播放策略阻止 video.play()",
                "VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED",
                "PERMISSION_DENIED",
                {**play_probe, "url": page.url, "failure_reason": "autoplay_blocked"},
                "请用户在电脑端手动点击播放按钮后继续",
            )

        play_probe["muted_fallback_used"] = False
        return await _verify_playback_growth(page, play_probe, success_message="视频已开始播放")
    except Exception as exc:
        return _play_failed(
            "视频播放验证失败",
            "VIDEO_PLAY_FAILED_TIMEOUT",
            "TIMEOUT",
            {"failure_reason": "try_play_exception", "detail": repr(exc)},
            "请稍后重新执行播放验证",
        )


async def _click_play_button_ref(snapshot_id: str) -> dict[str, Any]:
    for browser_ref in list(browser_session.ref_store.refs.values()):
        if browser_ref.snapshot_id != snapshot_id or not browser_ref.interactable:
            continue
        haystack = " ".join(
            str(value or "")
            for value in (browser_ref.role, browser_ref.name, browser_ref.text, browser_ref.element_type)
        ).lower()
        if _looks_like_sensitive_control(haystack):
            continue
        if "播放" not in haystack and "play" not in haystack:
            continue
        result = await browser_click_ref(browser_ref.ref, snapshot_id)
        return {
            "attempted": True,
            "ref": browser_ref.ref,
            "status": result.status,
            "message": result.message,
            "error": result.error,
        }
    return {"attempted": False, "reason": "play_button_ref_not_found"}


async def _find_video_probe(page: Any, action: str) -> dict[str, Any]:
    frame_results: list[dict[str, Any]] = []
    frames = [page.main_frame] + [frame for frame in page.frames if frame != page.main_frame]
    for index, frame in enumerate(frames):
        frame_source = "main_frame" if index == 0 else f"child_frame_{index}"
        try:
            result = await _probe_video_in_frame(frame, frame_source, action)
            frame_results.append(result)
            if result.get("has_video"):
                result["frame_probe_results"] = frame_results
                return result
        except Exception as exc:
            frame_results.append(
                {
                    "frame_source": frame_source,
                    "has_video": False,
                    "skipped": True,
                    "skip_reason": repr(exc)[:200],
                }
            )
    return {"has_video": False, "frame_source": None, "frame_probe_results": frame_results}


async def _probe_video_in_frame(frame: Any, frame_source: str, action: str) -> dict[str, Any]:
    script = """
    async ({ action, frameSource }) => {
      const video = document.querySelector('video');
      if (!video) {
        return { has_video: false, frame_source: frameSource };
      }

      const before = Number(video.currentTime || 0);
      let playRejectionName = null;
      let playRejectionMessage = null;
      let mutedFallbackUsed = false;

      if (action === 'play' || action === 'muted_play') {
        try {
          if (action === 'muted_play') {
            video.muted = true;
            video.setAttribute('playsinline', '');
            mutedFallbackUsed = true;
          }
          const playResult = video.play();
          if (playResult && typeof playResult.then === 'function') {
            await playResult;
          }
        } catch (error) {
          playRejectionName = error && error.name ? error.name : 'UnknownError';
          playRejectionMessage = error && error.message ? error.message : String(error);
        }
      }

      return {
        has_video: true,
        frame_source: frameSource,
        current_time_before: before,
        current_time_after: Number(video.currentTime || 0),
        paused: Boolean(video.paused),
        ready_state: Number(video.readyState || 0),
        muted: Boolean(video.muted),
        muted_fallback_used: mutedFallbackUsed,
        play_rejection_name: playRejectionName,
        play_rejection_message: playRejectionMessage,
      };
    }
    """
    return await frame.evaluate(script, {"action": action, "frameSource": frame_source})


async def _verify_playback_growth(page: Any, play_probe: dict[str, Any], success_message: str) -> ToolResult:
    before = float(play_probe.get("current_time_before") or 0)
    await asyncio.sleep(2)
    after_probe = await _find_video_probe(page, action="probe")
    after = float(after_probe.get("current_time_after") or after_probe.get("current_time_before") or 0)
    data = {
        **play_probe,
        "current_time_before": before,
        "current_time_after": after,
        "ready_state": after_probe.get("ready_state", play_probe.get("ready_state")),
        "is_playing": bool(
            after > before + 0.5
            or (after > 0 and after_probe.get("paused") is False and int(after_probe.get("ready_state") or 0) >= 2)
        ),
        "verification_method": "currentTime_growth",
        "url": page.url,
        "failure_reason": None,
    }
    if data["is_playing"]:
        return ToolResult(status="success", message=success_message, data=data)

    data["failure_reason"] = "playback_timeout"
    return _play_failed(
        "视频 currentTime 未在观察窗口内增长",
        "VIDEO_PLAY_FAILED_TIMEOUT",
        "TIMEOUT",
        data,
        "请重新尝试播放验证；若页面要求手动操作，请请求用户确认",
    )


async def _detect_login_required(page: Any) -> dict[str, Any]:
    try:
        text = await page.locator("body").inner_text(timeout=1000)
    except Exception:
        return {"login_required": False}
    markers = ("扫码登录", "密码登录", "手机登录", "请先登录", "登录后观看")
    blocking_words = ("请先登录", "需要登录", "登录后观看", "登录后播放")
    normalized = text[:3000]
    return {
        "login_required": any(word in normalized for word in blocking_words),
        "login_markers": [word for word in markers if word in normalized][:5],
    }


def _play_failed(
    message: str,
    internal_code: str,
    standard_code: str,
    data: dict[str, Any],
    suggestion: str,
) -> ToolResult:
    return ToolResult(
        status="failed",
        message=message,
        data=data,
        error={
            "code": standard_code,
            "detail": f"{message} (internal: {internal_code})",
            "internal_code": internal_code,
            "suggestion": suggestion,
        },
    )


def _bilibili_video_domain_error(url: str) -> dict[str, str] | None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme in {"http", "https"} and host in {"www.bilibili.com", "m.bilibili.com"}:
        return None
    return {
        "code": "DOMAIN_NOT_ALLOWED",
        "detail": f"current_url={url} 不允许执行 browser_try_play_video",
        "suggestion": "请确认视频页位于 www.bilibili.com 或 m.bilibili.com",
    }


def _looks_like_sensitive_control(haystack: str) -> bool:
    return any(token in haystack for token in ("登录", "login", "支付", "pay", "投币", "评论", "弹幕", "关注"))


def _page_closed_result() -> ToolResult:
    return ToolResult(
        status="failed",
        message="浏览器页面已关闭",
        error={
            "code": "BROWSER_PAGE_CLOSED",
            "detail": "page is closed",
            "suggestion": "请重新执行 browser_open 启动受控浏览器页面",
        },
    )


def _verify_error(exc: Exception) -> ToolResult:
    return ToolResult(
        status="error",
        message="浏览器基础验证失败",
        error={
            "code": "BROWSER_VERIFY_FAILED",
            "detail": repr(exc),
            "suggestion": "请检查页面是否仍在白名单域名内并重新执行验证",
        },
    )
