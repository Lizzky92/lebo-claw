from __future__ import annotations

import asyncio
import platform
import subprocess
import time
from typing import Any

from tools.desktop.desktop_security import get_allowed_app
from tools.desktop.desktop_security import resolve_app_executables
from tools.tool_result import ToolResult


def _now_ms() -> int:
    return int(time.time() * 1000)


def _duration_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def _require_windows() -> dict[str, str] | None:
    if platform.system().lower() != "windows":
        return {
            "code": "DESKTOP_BACKEND_FAILED",
            "internal_code": "DESKTOP_BACKEND_INIT_FAILED",
            "detail": f"当前系统为 {platform.system()}，Desktop Tools 必须在 Windows 环境运行",
            "suggestion": "请在 Windows Agent 上验证 Phase 5 桌面自动化",
        }
    return None


def _import_pywinauto():
    try:
        from pywinauto import Application, Desktop  # type: ignore
    except Exception as exc:
        raise RuntimeError(f"pywinauto import failed: {exc!r}") from exc
    return Application, Desktop


def _window_info(wrapper: Any) -> dict[str, Any]:
    try:
        rect = wrapper.rectangle()
        bbox = {"x": rect.left, "y": rect.top, "w": rect.width(), "h": rect.height()}
    except Exception:
        bbox = None
    try:
        process_id = wrapper.process_id()
    except Exception:
        process_id = None
    try:
        class_name = wrapper.class_name()
    except Exception:
        class_name = None
    try:
        title = wrapper.window_text()
    except Exception:
        title = ""
    try:
        handle = int(wrapper.handle)
    except Exception:
        handle = 0
    return {
        "title": title,
        "handle": handle,
        "process_id": process_id,
        "class_name": class_name,
        "visible": _safe_bool(wrapper, "is_visible"),
        "enabled": _safe_bool(wrapper, "is_enabled"),
        "bounding_box": bbox,
    }


def _safe_bool(wrapper: Any, method_name: str) -> bool:
    try:
        return bool(getattr(wrapper, method_name)())
    except Exception:
        return False


class DesktopSession:
    def launch_app(self, app_name: str, *, skip_existing_check: bool = False) -> ToolResult:
        start = time.perf_counter()
        platform_error = _require_windows()
        if platform_error:
            return ToolResult("failed", "当前平台不是 Windows，无法启动桌面应用", error=platform_error, duration_ms=_duration_ms(start))

        config = get_allowed_app(app_name)
        if not config:
            return ToolResult(
                "failed",
                "应用不在桌面白名单中",
                error={
                    "code": "APP_NOT_ALLOWED",
                    "internal_code": "APP_NOT_ALLOWED",
                    "detail": f"app_name={app_name!r} 未被允许",
                    "suggestion": "Phase 5 仅支持 notepad / calc / mspaint / tencent_meeting",
                },
                duration_ms=_duration_ms(start),
            )

        if not skip_existing_check:
            attached = self._find_existing_app_window(config)
            if attached:
                return ToolResult(
                    "success",
                    f"已发现并复用应用窗口：{config['display_name']}",
                    data={"app_name": app_name, "launched": False, "attached_window": attached},
                    duration_ms=_duration_ms(start),
                )

        executables = resolve_app_executables(app_name)
        last_error = None
        for executable in executables:
            try:
                process = subprocess.Popen([executable], shell=False)
                return ToolResult(
                    "success",
                    f"已启动或唤起应用：{config['display_name']}",
                    data={"app_name": app_name, "launched": True, "process_id": process.pid, "executable": executable},
                    duration_ms=_duration_ms(start),
                )
            except FileNotFoundError as exc:
                last_error = repr(exc)
            except Exception as exc:
                last_error = repr(exc)

        return ToolResult(
            "failed",
            f"未找到或无法启动应用：{config['display_name']}",
            error={
                "code": "APP_NOT_FOUND",
                "internal_code": "APP_LAUNCH_FAILED",
                "detail": last_error or "未找到已存在窗口，且所有 exe_candidates / Registry 路径均不可用",
                "suggestion": "请确认白名单应用已安装，并可从当前 Windows 用户会话启动",
            },
            duration_ms=_duration_ms(start),
        )

    def _find_existing_app_window(self, config: dict[str, Any]) -> dict[str, Any] | None:
        result = self.list_windows()
        if result.status != "success":
            return None
        keywords = config.get("title_keywords") or []
        for window in result.data.get("windows") or []:
            title = window.get("title") or ""
            if any(keyword in title for keyword in keywords):
                return window
        return None

    def list_windows(self, backend: str = "uia") -> ToolResult:
        start = time.perf_counter()
        platform_error = _require_windows()
        if platform_error:
            return ToolResult("failed", "当前平台不是 Windows，无法枚举桌面窗口", error=platform_error, duration_ms=_duration_ms(start))
        try:
            _, Desktop = _import_pywinauto()
            windows = []
            for window in Desktop(backend=backend).windows(visible_only=True):
                info = _window_info(window)
                if info["title"]:
                    windows.append(info)
            return ToolResult("success", "已枚举可见桌面窗口", data={"windows": windows}, duration_ms=_duration_ms(start))
        except Exception as exc:
            return ToolResult(
                "failed",
                "枚举桌面窗口失败",
                error={
                    "code": "ELEMENT_NOT_FOUND",
                    "internal_code": "DESKTOP_BACKEND_INIT_FAILED",
                    "detail": repr(exc),
                    "suggestion": "请确认 pywinauto / UIAutomation 可用",
                },
                duration_ms=_duration_ms(start),
            )

    async def wait_for_window(self, title_contains: str, timeout_ms: int = 15000) -> ToolResult:
        start = time.perf_counter()
        timeout_ms = min(max(timeout_ms, 500), 30000)
        deadline = time.perf_counter() + timeout_ms / 1000
        while time.perf_counter() < deadline:
            result = await asyncio.to_thread(self.list_windows)
            if result.status == "success":
                for window in result.data.get("windows") or []:
                    if title_contains in (window.get("title") or ""):
                        return ToolResult(
                            "success",
                            f"已找到窗口：{window['title']}",
                            data={"window_title": window["title"], "window_handle": window["handle"], "window": window},
                            duration_ms=_duration_ms(start),
                        )
            else:
                return result
            await asyncio.sleep(0.5)
        return ToolResult(
            "timeout",
            f"等待窗口超时：{title_contains}",
            error={
                "code": "TIMEOUT",
                "internal_code": "WINDOW_WAIT_TIMEOUT",
                "detail": f"{timeout_ms}ms 内未找到 title_contains={title_contains!r} 的窗口",
                "suggestion": "请确认应用已启动，或使用 desktop_list_windows 查看当前窗口",
            },
            duration_ms=_duration_ms(start),
        )

    def get_window(self, window_handle: int | None = None, title_contains: str | None = None, backend: str = "uia") -> tuple[Any | None, dict[str, str] | None]:
        platform_error = _require_windows()
        if platform_error:
            return None, platform_error
        try:
            _, Desktop = _import_pywinauto()
            desktop = Desktop(backend=backend)
            if window_handle:
                return desktop.window(handle=int(window_handle)), None
            if title_contains:
                for window in desktop.windows(visible_only=True):
                    if title_contains in (window.window_text() or ""):
                        return window, None
            return None, {
                "code": "ELEMENT_NOT_FOUND",
                "internal_code": "WINDOW_NOT_FOUND",
                "detail": "未找到目标窗口",
                "suggestion": "请先 desktop_wait_for_window",
            }
        except Exception as exc:
            return None, {
                "code": "ELEMENT_NOT_FOUND",
                "internal_code": "WINDOW_NOT_FOUND",
                "detail": repr(exc),
                "suggestion": "请检查窗口句柄或标题是否有效",
            }

    def activate_window(self, window_handle: int | None = None, title_contains: str | None = None) -> ToolResult:
        start = time.perf_counter()
        window, error = self.get_window(window_handle=window_handle, title_contains=title_contains)
        if error:
            return ToolResult("failed", "未找到需要激活的窗口", error=error, duration_ms=_duration_ms(start))
        try:
            window.set_focus()
            info = _window_info(window)
            return ToolResult("success", f"已激活窗口：{info['title']}", data=info, duration_ms=_duration_ms(start))
        except Exception as exc:
            return ToolResult(
                "failed",
                "窗口无法激活",
                error={
                    "code": "ELEMENT_NOT_INTERACTABLE",
                    "internal_code": "WINDOW_ACTIVATE_FAILED",
                    "detail": repr(exc),
                    "suggestion": "请确认目标窗口未以更高权限运行，且当前桌面会话可交互",
                },
                duration_ms=_duration_ms(start),
            )


desktop_session = DesktopSession()
