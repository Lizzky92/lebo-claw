from __future__ import annotations

from urllib.parse import urlparse
import webbrowser

from tools.tool_result import ToolResult


def system_open_url(url: str) -> ToolResult:
    if not url:
        return ToolResult(
            status="failed",
            message="缺少 URL",
            error={
                "code": "URL_MISSING",
                "detail": "params.url 为空",
                "suggestion": "请在 skill_call.params.url 中提供 http/https URL",
            },
        )

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ToolResult(
            status="failed",
            message="URL 不合法",
            error={
                "code": "URL_INVALID",
                "detail": f"url={url}",
                "suggestion": "Phase 2 仅允许 http 或 https URL",
            },
        )

    try:
        opened = webbrowser.open(url, new=2, autoraise=True)
        if not opened:
            return ToolResult(
                status="failed",
                message="默认浏览器打开失败",
                error={
                    "code": "URL_OPEN_FAILED",
                    "detail": f"webbrowser.open 返回 False, url={url}",
                    "suggestion": "请检查 Windows 默认浏览器设置",
                },
            )

        return ToolResult(
            status="success",
            message=f"已发起打开网页：{url}",
            data={"url": url},
        )
    except Exception as exc:
        return ToolResult(
            status="error",
            message="打开网页时发生异常",
            error={
                "code": "URL_OPEN_FAILED",
                "detail": repr(exc),
                "suggestion": "请检查系统默认浏览器是否可用",
            },
        )
