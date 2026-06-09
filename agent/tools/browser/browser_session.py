from __future__ import annotations

from typing import Any

from tools.browser.browser_refs import BrowserRefStore


class BrowserSession:
    def __init__(self) -> None:
        self.playwright: Any = None
        self.browser: Any = None
        self.context: Any = None
        self.page: Any = None
        self.active_page: Any = None
        self.current_page: Any = None
        self.ref_store = BrowserRefStore()
        self.restart_fail_count = 0

    def set_active_page(self, page: Any) -> None:
        self.page = page
        self.active_page = page
        self.current_page = page

    async def ensure_started(self) -> None:
        if self.playwright is None or self.browser is None or self.context is None or self.page is None:
            await self._start()
            return

        try:
            if self.page.is_closed():
                raise RuntimeError("page closed")
            _ = self.page.url
        except Exception:
            await self._restart()

    async def _start(self) -> None:
        print("[browser] browser_start")
        try:
            from playwright.async_api import async_playwright

            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(headless=False)
            self.context = await self.browser.new_context()
            self.set_active_page(await self.context.new_page())
            self.restart_fail_count = 0
        except Exception:
            await self.close()
            raise

    async def _restart(self) -> None:
        print("[browser] browser_restart")
        if self.restart_fail_count >= 3:
            raise RuntimeError("BROWSER_RESTART_FAILED")

        await self._close_resources()
        self.ref_store.clear()

        try:
            await self._start()
            self.restart_fail_count = 0
        except Exception:
            self.restart_fail_count += 1
            raise

    async def close(self) -> None:
        await self._close_resources()
        self.ref_store.clear()

    async def _close_resources(self) -> None:
        try:
            if self.page and not self.page.is_closed():
                await self.page.close()
        except Exception as exc:
            print(f"[browser] browser_close_page_failed: {exc}")

        try:
            if self.context:
                await self.context.close()
        except Exception as exc:
            print(f"[browser] browser_close_context_failed: {exc}")

        try:
            if self.browser:
                await self.browser.close()
        except Exception as exc:
            print(f"[browser] browser_close_browser_failed: {exc}")

        try:
            if self.playwright:
                await self.playwright.stop()
        except Exception as exc:
            print(f"[browser] browser_stop_playwright_failed: {exc}")

        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.active_page = None
        self.current_page = None


browser_session = BrowserSession()
