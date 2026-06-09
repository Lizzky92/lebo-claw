from __future__ import annotations

import asyncio
from contextlib import suppress

from tools.browser.browser_security import (
    current_url_error,
    validate_input_text,
    validate_key,
    validate_url,
)
from tools.browser.browser_session import browser_session
from tools.browser.browser_snapshot import take_browser_snapshot
from tools.tool_result import ToolResult


async def browser_open(url: str) -> ToolResult:
    url_error = validate_url(url)
    if url_error:
        print(f"[browser] DOMAIN_NOT_ALLOWED {url_error['detail']}" if url_error["code"] == "DOMAIN_NOT_ALLOWED" else f"[browser] URL_INVALID {url_error['detail']}")
        return ToolResult(status="failed", message="浏览器 URL 不允许或不合法", error=url_error)

    try:
        await browser_session.ensure_started()
        page = browser_session.page
        if page is None or page.is_closed():
            return _page_closed_result()

        print(f"[browser] browser_open url={url}")
        await page.goto(url, wait_until="domcontentloaded", timeout=15000)
        final_url = page.url
        print(f"[browser] browser_open final_url={final_url}")
        final_url_error = current_url_error(final_url)
        if final_url_error:
            print(f"[browser] DOMAIN_NOT_ALLOWED {final_url_error['detail']}")
            return ToolResult(
                status="failed",
                message="页面跳转到了非白名单域名",
                data={"url": final_url, "title": await page.title()},
                error=final_url_error,
            )

        return ToolResult(
            status="success",
            message=f"已打开 {final_url}",
            data={"url": final_url, "title": await page.title()},
        )
    except Exception as exc:
        return ToolResult(
            status="error",
            message="打开浏览器页面失败",
            error={
                "code": "BROWSER_GOTO_FAILED",
                "detail": repr(exc),
                "suggestion": "请确认 Playwright Chromium 已安装，且目标白名单页面可访问",
            },
        )


async def browser_snapshot() -> ToolResult:
    return await take_browser_snapshot(browser_session)


async def browser_click_ref(ref: str, snapshot_id: str) -> ToolResult:
    try:
        await browser_session.ensure_started()
        page = browser_session.page
        if page is None or page.is_closed():
            return _page_closed_result()

        url_error = current_url_error(page.url)
        if url_error:
            print(f"[browser] DOMAIN_NOT_ALLOWED {url_error['detail']}")
            return ToolResult(status="failed", message="当前页面不在浏览器白名单内", error=url_error)

        print(f"[browser] browser_click_ref ref={ref} snapshot_id={snapshot_id}")
        browser_ref, ref_error = browser_session.ref_store.get_ref(ref, snapshot_id)
        if ref_error:
            if ref_error["code"] == "REF_EXPIRED":
                print(f"[browser] REF_EXPIRED {ref_error['detail']}")
            return ToolResult(status="failed", message="Browser ref 不可用", error=ref_error)

        if browser_ref is None or not browser_ref.locator or not browser_ref.interactable:
            return ToolResult(
                status="failed",
                message="Browser ref 不可交互",
                error={
                    "code": "REF_NOT_INTERACTABLE",
                    "detail": f"ref={ref} interactable={getattr(browser_ref, 'interactable', None)}",
                    "suggestion": "请重新执行 browser_snapshot 并选择 visible/enabled/interactable 的 ref",
                },
            )

        old_page_url = page.url
        clicked_href = browser_ref.href
        clicked_name = browser_ref.name
        clicked_text = browser_ref.text
        context = browser_session.context

        popup_task = asyncio.create_task(page.wait_for_event("popup", timeout=5000))
        context_page_task = (
            asyncio.create_task(context.wait_for_event("page", timeout=5000))
            if context is not None
            else None
        )
        try:
            await browser_ref.locator.click(timeout=5000)

            new_page = await _wait_for_new_page(page, popup_task, context_page_task)
            if new_page is not None and not new_page.is_closed():
                with suppress(Exception):
                    await new_page.wait_for_load_state("domcontentloaded", timeout=8000)
                browser_session.set_active_page(new_page)
            else:
                with suppress(Exception):
                    await page.wait_for_load_state("domcontentloaded", timeout=3000)
                if page.url == old_page_url:
                    with suppress(Exception):
                        await page.wait_for_url(lambda url: url != old_page_url, timeout=3000)
        finally:
            _cancel_task(popup_task)
            if context_page_task is not None:
                _cancel_task(context_page_task)

        active_page = browser_session.page if browser_session.page is not None else page
        active_page_url = active_page.url if active_page and not active_page.is_closed() else None
        active_page_title = ""
        if active_page and not active_page.is_closed():
            with suppress(Exception):
                active_page_title = await active_page.title()
        return ToolResult(
            status="success",
            message="已点击 Browser ref",
            data={
                "ref": ref,
                "snapshot_id": snapshot_id,
                "url": active_page_url,
                "opened_new_page": active_page is not page,
                "clicked_ref": ref,
                "clicked_href": clicked_href,
                "clicked_name": clicked_name,
                "clicked_text": clicked_text,
                "old_page_url": old_page_url,
                "active_page_url": active_page_url,
                "active_page_title": active_page_title,
            },
        )
    except Exception as exc:
        return ToolResult(
            status="error",
            message="点击 Browser ref 失败",
            error={
                "code": "REF_NOT_INTERACTABLE",
                "detail": repr(exc),
                "suggestion": "请重新 browser_snapshot 后选择可交互 ref",
            },
        )


async def browser_type_ref(ref: str, snapshot_id: str, text: str, clear: bool = True) -> ToolResult:
    text_error = validate_input_text(text)
    if text_error:
        return ToolResult(status="failed", message="输入文本过长", error=text_error)

    try:
        await browser_session.ensure_started()
        page = browser_session.page
        if page is None or page.is_closed():
            return _page_closed_result()

        url_error = current_url_error(page.url)
        if url_error:
            print(f"[browser] DOMAIN_NOT_ALLOWED {url_error['detail']}")
            return ToolResult(status="failed", message="当前页面不在浏览器白名单内", error=url_error)

        print(f"[browser] browser_type_ref ref={ref} snapshot_id={snapshot_id} text_length={len(text or '')}")
        browser_ref, ref_error = browser_session.ref_store.get_ref(ref, snapshot_id)
        if ref_error:
            if ref_error["code"] == "REF_EXPIRED":
                print(f"[browser] REF_EXPIRED {ref_error['detail']}")
            return ToolResult(status="failed", message="Browser ref 不可用", error=ref_error)

        if browser_ref is None or not browser_ref.locator or not browser_ref.interactable:
            return ToolResult(
                status="failed",
                message="Browser ref 不可交互",
                error={
                    "code": "REF_NOT_INTERACTABLE",
                    "detail": f"ref={ref} interactable={getattr(browser_ref, 'interactable', None)}",
                    "suggestion": "请重新执行 browser_snapshot 并选择可交互 ref",
                },
            )

        if not browser_ref.editable:
            return ToolResult(
                status="failed",
                message="Browser ref 不可输入",
                error={
                    "code": "REF_NOT_EDITABLE",
                    "detail": f"ref={ref} editable={browser_ref.editable}",
                    "suggestion": "请选择 editable=true 的输入框 ref",
                },
            )

        if browser_ref.is_password:
            print(f"[browser] PASSWORD_INPUT_BLOCKED ref={ref}")
            return ToolResult(
                status="failed",
                message="禁止向密码字段输入",
                error={
                    "code": "PASSWORD_INPUT_BLOCKED",
                    "detail": f"ref={ref} is password field",
                    "suggestion": "请用户手动处理登录或密码输入",
                },
            )

        if clear:
            await browser_ref.locator.fill(text or "", timeout=5000)
        else:
            await browser_ref.locator.type(text or "", timeout=5000)

        return ToolResult(
            status="success",
            message="已向 Browser ref 输入文本",
            data={"ref": ref, "snapshot_id": snapshot_id, "text_length": len(text or "")},
        )
    except Exception as exc:
        return ToolResult(
            status="error",
            message="向 Browser ref 输入文本失败",
            error={
                "code": "REF_NOT_EDITABLE",
                "detail": repr(exc),
                "suggestion": "请重新 browser_snapshot 后选择可输入 ref",
            },
        )


async def browser_press_key(key: str) -> ToolResult:
    key_error = validate_key(key)
    if key_error:
        return ToolResult(status="failed", message="按键不在白名单中", error=key_error)

    try:
        await browser_session.ensure_started()
        page = browser_session.page
        if page is None or page.is_closed():
            return _page_closed_result()

        url_error = current_url_error(page.url)
        if url_error:
            print(f"[browser] DOMAIN_NOT_ALLOWED {url_error['detail']}")
            return ToolResult(status="failed", message="当前页面不在浏览器白名单内", error=url_error)

        print(f"[browser] browser_press_key key={key}")
        await page.keyboard.press(key)
        return ToolResult(status="success", message=f"已发送按键：{key}", data={"key": key})
    except Exception as exc:
        return ToolResult(
            status="error",
            message="发送浏览器按键失败",
            error={
                "code": "KEY_NOT_ALLOWED",
                "detail": repr(exc),
                "suggestion": "请确认页面处于可操作状态后重试",
            },
        )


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


async def _wait_for_new_page(page, popup_task: asyncio.Task, context_page_task: asyncio.Task | None):
    tasks = [popup_task]
    if context_page_task is not None:
        tasks.append(context_page_task)

    deadline = asyncio.get_running_loop().time() + 5
    pending = set(tasks)
    while pending:
        timeout = max(0, deadline - asyncio.get_running_loop().time())
        if timeout <= 0:
            return None
        done, pending = await asyncio.wait(pending, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
        if not done:
            return None
        for task in done:
            try:
                new_page = task.result()
            except Exception:
                continue
            if new_page is not None and new_page is not page:
                return new_page
    return None


def _cancel_task(task: asyncio.Task) -> None:
    if not task.done():
        task.cancel()
