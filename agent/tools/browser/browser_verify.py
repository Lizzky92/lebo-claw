from __future__ import annotations

from tools.browser.browser_security import current_url_error
from tools.browser.browser_session import browser_session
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

