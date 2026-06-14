from __future__ import annotations

import asyncio
import re
import time
from typing import Any, Callable

from skills.context import SkillContext
from tools.desktop.desktop_snapshot import desktop_snapshot
from tools.desktop.desktop_tools import (
    desktop_activate_window,
    desktop_launch_app,
    desktop_list_windows,
)
from tools.tool_result import ToolResult


TENCENT_MEETING_WINDOW_TITLE_KEYWORDS = [
    "腾讯会议",
    "Tencent Meeting",
    "WeMeet",
    "VooV Meeting",
]

LOGIN_KEYWORDS = [
    "登录",
    "请登录",
    "扫码登录",
    "微信登录",
    "账号登录",
    "手机号登录",
    "验证码登录",
    "Login",
    "Sign in",
    "QR Code",
    "Scan",
]

PERMISSION_KEYWORDS = [
    "麦克风权限",
    "摄像头权限",
    "屏幕录制权限",
    "权限",
    "Permission",
    "Microphone",
    "Camera",
]
URL_SCHEME_PROTOCOL_DIALOG_KEYWORDS = [
    "需要使用新应用以打开此",
    "在 Microsoft Store 中查找应用",
    "始终使用此应用",
    "wemeetapp 链接",
]

JOIN_ENTRY_KEYWORDS = ["加入会议", "加入", "Join Meeting", "Join"]
MEETING_CODE_INPUT_KEYWORDS = ["会议号", "会议码", "会议 ID", "会议ID", "Meeting ID", "Meeting Code"]
DISPLAY_NAME_INPUT_KEYWORDS = ["您的名称", "显示名称", "入会名称", "会议昵称", "Name", "Display Name", "Your Name"]
PRE_MEETING_SETTING_KEYWORDS = ["入会开启麦克风", "入会开启摄像头", "音频", "视频", "麦克风", "摄像头", "Join Audio", "Microphone", "Camera"]
FINAL_JOIN_KEYWORDS = ["加入会议", "进入会议", "加入", "Join", "Join Meeting", "Enter Meeting", "Start"]
CREATE_ENTRY_KEYWORDS = ["快速会议", "创建会议", "发起会议", "立即会议", "New Meeting", "Start Meeting", "Quick Meeting"]
EXCLUDE_CREATE_ENTRY_KEYWORDS = ["预约", "预定", "Schedule", "取消", "关闭", "Cancel", "Close"]
EXCLUDE_COMMON_ACTION_KEYWORDS = ["取消", "关闭", "返回", "Cancel", "Close", "Back"]
SENSITIVE_INPUT_EXCLUDES = ["密码", "验证码", "手机号", "Password", "Verification Code", "OTP", "Phone"]

HUMAN_CONFIRMATION_TIMEOUT_MS = 300000
MIN_MEETING_SCREENSHOT_THUMBNAIL_CHARS = 5000
WINDOW_CHROME_NAME_TOKENS = ("最小化", "最大化", "还原", "关闭", "minimize", "maximize", "restore", "close")
WINDOW_CHROME_CONTROL_TYPES = {"Button", "TitleBar", "MenuBar", "Window"}
INTERACTABLE_CONTROL_TYPES = {"Button", "ListItem", "Pane", "MenuItem", "TabItem"}

PHASE6_AUTOMATION_POLICY = "phase6_deterministic_skill_no_local_planner"
DESKTOP_LIST_WINDOWS_TIMEOUT_MS = 3000
DESKTOP_LAUNCH_APP_TIMEOUT_MS = 5000
DESKTOP_ACTIVATE_WINDOW_TIMEOUT_MS = 3000
DESKTOP_WAIT_WINDOW_POLL_TIMEOUT_MS = 3000
DESKTOP_SNAPSHOT_TIMEOUT_MS = 5000
MEETING_READY_DEFAULT_TIMEOUT_MS = 15000
MEETING_WINDOW_LOADING_TOKENS = (
    "qapplication.wemeet://page/loading",
    "page/loading",
    "loading",
)


def extract_meeting_code(text: str | None) -> str | None:
    raw = text or ""
    patterns = (
        r"(?:会议码|会议号|腾讯会议号|会议\s*ID|meeting\s*(?:id|code))\s*(?:是|为)?\s*[：:\-]?\s*([0-9][0-9\s\-]{2,30}[0-9])",
        r"(?:加入会议|加入腾讯会议|进入腾讯会议|参加腾讯会议)\s*[，,：:\s]*([0-9][0-9\s\-]{2,30}[0-9])",
    )
    for pattern in patterns:
        match = re.search(pattern, raw, re.IGNORECASE)
        if match:
            digits = re.sub(r"\D+", "", match.group(1))
            return digits or None
    if re.fullmatch(r"[0-9][0-9\s\-]{2,30}[0-9]", raw.strip()):
        return re.sub(r"\D+", "", raw)
    return None


def validate_meeting_code(code: str | None) -> tuple[bool, str | None]:
    digits = (code or "").strip()
    if not re.fullmatch(r"\d+", digits):
        return False, None
    if len(digits) < 4 or len(digits) > 15:
        return False, None
    if len(digits) <= 5:
        return True, "MEETING_CODE_TOO_SHORT"
    if len(digits) >= 13:
        return True, "MEETING_CODE_TOO_LONG"
    return True, None


def mask_meeting_code(code: str | None) -> str:
    digits = re.sub(r"\D+", "", code or "")
    return f"<meeting_code:{len(digits)} digits>" if digits else ""


def sanitize_display_name(name: str | None) -> str | None:
    text = (name or "").strip()
    if not text or len(text) > 50:
        return None
    return text if re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9 .\-()（）]{1,50}", text) else None


async def ensure_tencent_meeting_ready(
    timeout_ms: int = 15000,
    exclude_window_handles: set[int] | None = None,
    launch_if_missing: bool = True,
) -> ToolResult:
    listed = await list_desktop_windows_with_backend_fallback(
        timeout_internal_code="DESKTOP_LIST_WINDOWS_TIMEOUT",
        timeout_message="枚举桌面窗口超时",
        timeout_detail="desktop_list_windows 超过 Phase 6 局部超时预算",
        timeout_suggestion="请确认 Windows 桌面会话可交互；云端应展示最后 observation 并允许用户重试或人工处理",
    )
    if listed.status != "success":
        return listed
    window = find_meeting_window(listed.data, exclude_window_handles=exclude_window_handles)
    if not window:
        if not launch_if_missing:
            return ToolResult(
                "failed",
                "未找到可替代的腾讯会议窗口",
                data={"excluded_window_handles": sorted(exclude_window_handles or set())},
                error={
                    "code": "WINDOW_NOT_FOUND",
                    "internal_code": "TENCENT_MEETING_ALTERNATIVE_WINDOW_NOT_FOUND",
                    "detail": "重新枚举腾讯会议窗口时排除异常壳窗口后，没有找到其他候选窗口",
                    "suggestion": "继续使用当前 observation 进入受控降级或人工确认",
                },
            )
        launch = await run_desktop_tool_with_timeout(
            "desktop_launch_app",
            desktop_launch_app,
            "tencent_meeting",
            timeout_ms=DESKTOP_LAUNCH_APP_TIMEOUT_MS,
            timeout_internal_code="TENCENT_MEETING_LAUNCH_TIMEOUT",
            timeout_message="启动腾讯会议超时",
            timeout_detail="desktop_launch_app('tencent_meeting') 超过 Phase 6 局部超时预算",
            timeout_suggestion="请确认腾讯会议已安装且当前用户会话可启动；不要继续自动重试，应请求人工确认或失败",
            skip_existing_check=True,
        )
        if launch.status != "success":
            return launch
        waited = await wait_for_meeting_window(timeout_ms=timeout_ms, exclude_window_handles=exclude_window_handles)
        if waited.status != "success":
            return waited
        window = waited.data.get("window")
    handle = window.get("handle") if window else None
    activated = await run_desktop_tool_with_timeout(
        "desktop_activate_window",
        desktop_activate_window,
        timeout_ms=DESKTOP_ACTIVATE_WINDOW_TIMEOUT_MS,
        timeout_internal_code="TENCENT_MEETING_ACTIVATE_TIMEOUT",
        timeout_message="激活腾讯会议窗口超时",
        timeout_detail="desktop_activate_window 超过 Phase 6 局部超时预算",
        timeout_suggestion="请确认目标窗口未被系统权限或弹窗遮挡",
        window_handle=handle,
    )
    if activated.status != "success":
        return activated
    return ToolResult(
        "success",
        f"已准备腾讯会议窗口：{window.get('title') if window else ''}",
        data={
            "window": window,
            "window_title": (window or {}).get("title"),
            "window_handle": handle,
            "window_selection": (window or {}).get("selection"),
        },
    )


async def wait_for_meeting_window(timeout_ms: int = 15000, exclude_window_handles: set[int] | None = None) -> ToolResult:
    start = time.perf_counter()
    timeout_ms = min(max(timeout_ms, 1000), MEETING_READY_DEFAULT_TIMEOUT_MS)
    deadline = start + timeout_ms / 1000
    attempts = 0
    while time.perf_counter() < deadline:
        attempts += 1
        listed = await list_desktop_windows_with_backend_fallback(
            timeout_ms=DESKTOP_WAIT_WINDOW_POLL_TIMEOUT_MS,
            timeout_internal_code="DESKTOP_LIST_WINDOWS_TIMEOUT",
            timeout_message="等待腾讯会议窗口时枚举桌面窗口超时",
            timeout_detail="等待腾讯会议窗口期间 desktop_list_windows 单次轮询超过局部预算",
            timeout_suggestion="请确认 Windows UIAutomation 可用；不要无限重试",
        )
        if listed.status == "success":
            window = find_meeting_window(listed.data, exclude_window_handles=exclude_window_handles)
            if window:
                return ToolResult(
                    "success",
                    f"已发现腾讯会议窗口：{window.get('title')}",
                    data={
                        "window": window,
                        "window_title": window.get("title"),
                        "window_handle": window.get("handle"),
                        "window_selection": window.get("selection"),
                        "attempts": attempts,
                    },
                    duration_ms=int((time.perf_counter() - start) * 1000),
                )
        else:
            listed.duration_ms = int((time.perf_counter() - start) * 1000)
            return listed
        await asyncio.sleep(0.5)
    return ToolResult(
        "timeout",
        "等待腾讯会议窗口超时",
        data={"checked_keywords": TENCENT_MEETING_WINDOW_TITLE_KEYWORDS, "attempts": attempts},
        error={
            "code": "WINDOW_NOT_FOUND",
            "internal_code": "TENCENT_MEETING_WINDOW_NOT_FOUND",
            "detail": "未找到腾讯会议 / Tencent Meeting / WeMeet / VooV Meeting 窗口",
            "suggestion": "请确认腾讯会议已安装并能正常启动",
        },
        duration_ms=int((time.perf_counter() - start) * 1000),
    )


async def list_desktop_windows_with_backend_fallback(
    *,
    timeout_ms: int = DESKTOP_LIST_WINDOWS_TIMEOUT_MS,
    timeout_internal_code: str = "DESKTOP_LIST_WINDOWS_TIMEOUT",
    timeout_message: str = "枚举桌面窗口超时",
    timeout_detail: str = "desktop_list_windows 超过 Phase 6 局部超时预算",
    timeout_suggestion: str = "请确认 Windows 桌面会话可交互；云端应展示最后 observation 并允许用户重试或人工处理",
) -> ToolResult:
    first = await run_desktop_tool_with_timeout(
        "desktop_list_windows",
        desktop_list_windows,
        timeout_ms=timeout_ms,
        timeout_internal_code=timeout_internal_code,
        timeout_message=timeout_message,
        timeout_detail=timeout_detail,
        timeout_suggestion=timeout_suggestion,
        backend="uia",
    )
    if first.status == "success":
        return first

    fallback = await run_desktop_tool_with_timeout(
        "desktop_list_windows_win32",
        desktop_list_windows,
        timeout_ms=timeout_ms,
        timeout_internal_code="DESKTOP_LIST_WINDOWS_WIN32_TIMEOUT",
        timeout_message="Win32 枚举桌面窗口超时",
        timeout_detail="UIA 枚举窗口失败或超时后，Win32 backend 兜底仍超过 Phase 6 局部预算",
        timeout_suggestion="请确认 Windows 桌面会话可交互；如用户已确认完成，应按未验证完成收口，不要继续无限重试",
        backend="win32",
    )
    fallback.data.setdefault("window_list_fallback", _window_list_fallback_summary(first, fallback, "win32"))
    if fallback.status == "success":
        return fallback

    first.data.setdefault("window_list_fallback", _window_list_fallback_summary(first, fallback, "win32"))
    return first


def _window_list_fallback_summary(first: ToolResult, fallback: ToolResult, fallback_backend: str) -> dict[str, Any]:
    return {
        "attempted": True,
        "from": "uia",
        "to": fallback_backend,
        "first_status": first.status,
        "first_error": first.error,
        "fallback_status": fallback.status,
        "fallback_error": fallback.error,
    }


async def run_desktop_tool_with_timeout(
    tool_name: str,
    func: Callable[..., ToolResult],
    *args: Any,
    timeout_ms: int,
    timeout_code: str = "TIMEOUT",
    timeout_internal_code: str | None = None,
    timeout_message: str | None = None,
    timeout_detail: str | None = None,
    timeout_suggestion: str | None = None,
    **kwargs: Any,
) -> ToolResult:
    start = time.perf_counter()
    try:
        result = await asyncio.wait_for(asyncio.to_thread(func, *args, **kwargs), timeout=max(timeout_ms, 1) / 1000)
    except asyncio.TimeoutError:
        duration_ms = int((time.perf_counter() - start) * 1000)
        return ToolResult(
            "timeout",
            timeout_message or f"{tool_name} 执行超时",
            data={
                "desktop_tool_runtime": {
                    "tool_name": tool_name,
                    "timeout_ms": timeout_ms,
                    "duration_ms": duration_ms,
                    "timed_out": True,
                    "background_thread_may_continue": True,
                    "automation_policy": PHASE6_AUTOMATION_POLICY,
                }
            },
            error={
                "code": timeout_code,
                "internal_code": timeout_internal_code or f"{tool_name.upper()}_TIMEOUT",
                "detail": timeout_detail or f"{tool_name} exceeded {timeout_ms}ms local timeout",
                "suggestion": timeout_suggestion or "请停止自动重试，向用户展示当前状态并请求人工确认或重新发起任务",
            },
            duration_ms=duration_ms,
        )
    except Exception as exc:
        duration_ms = int((time.perf_counter() - start) * 1000)
        return ToolResult(
            "failed",
            f"{tool_name} 执行异常",
            data={
                "desktop_tool_runtime": {
                    "tool_name": tool_name,
                    "timeout_ms": timeout_ms,
                    "duration_ms": duration_ms,
                    "timed_out": False,
                    "automation_policy": PHASE6_AUTOMATION_POLICY,
                }
            },
            error={
                "code": "DESKTOP_TOOL_ERROR",
                "internal_code": f"{tool_name.upper()}_ERROR",
                "detail": repr(exc),
                "suggestion": "请查看 Agent 日志并保留结构化 observation 供云端恢复策略判断",
            },
            duration_ms=duration_ms,
        )

    duration_ms = int((time.perf_counter() - start) * 1000)
    result.duration_ms = result.duration_ms or duration_ms
    runtime = {
        "tool_name": tool_name,
        "timeout_ms": timeout_ms,
        "duration_ms": duration_ms,
        "timed_out": False,
        "automation_policy": PHASE6_AUTOMATION_POLICY,
    }
    if isinstance(result.data, dict):
        result.data.setdefault("desktop_tool_runtime", runtime)
    return result


def find_meeting_window(data: dict[str, Any], exclude_window_handles: set[int] | None = None) -> dict[str, Any] | None:
    candidates = []
    excluded = {int(handle) for handle in (exclude_window_handles or set()) if handle}
    for index, window in enumerate(data.get("windows") or []):
        handle = _window_handle(window)
        if handle in excluded:
            continue
        title = str(window.get("title") or "")
        if not any(keyword.lower() in title.lower() for keyword in TENCENT_MEETING_WINDOW_TITLE_KEYWORDS):
            continue
        score, reasons = _meeting_window_score(window)
        candidates.append((score, index, window, reasons))
    if not candidates:
        return None

    candidates.sort(key=lambda item: (-item[0], item[1]))
    selected_score, _, selected, selected_reasons = candidates[0]
    result = dict(selected)
    result["selection"] = {
        "score": selected_score,
        "reasons": selected_reasons,
        "alternatives": [
            {
                "handle": _window_handle(window),
                "title": window.get("title"),
                "score": score,
                "reasons": reasons,
            }
            for score, _, window, reasons in candidates[1:4]
        ],
        "excluded_handles": sorted(excluded),
    }
    return result


def _window_handle(window: dict[str, Any]) -> int | None:
    try:
        value = int(window.get("handle") or 0)
    except Exception:
        return None
    return value or None


def _window_area(window: dict[str, Any]) -> int:
    box = window.get("bounding_box") or {}
    try:
        width = int(box.get("w") or 0)
        height = int(box.get("h") or 0)
    except Exception:
        return 0
    return max(width, 0) * max(height, 0)


def _meeting_window_score(window: dict[str, Any]) -> tuple[int, list[str]]:
    title = str(window.get("title") or "")
    title_lower = title.lower()
    class_name = str(window.get("class_name") or "").lower()
    joined_text = " ".join(str(window.get(key) or "") for key in ("title", "class_name", "auto_id", "value")).lower()
    area = _window_area(window)
    score = 0
    reasons: list[str] = []

    if any(keyword.lower() == title_lower for keyword in TENCENT_MEETING_WINDOW_TITLE_KEYWORDS):
        score += 20
        reasons.append("title_exact")
    else:
        score += 10
        reasons.append("title_contains")
    if window.get("visible") is True:
        score += 25
        reasons.append("visible")
    elif window.get("visible") is False:
        score -= 30
        reasons.append("not_visible")
    if window.get("enabled") is True:
        score += 10
        reasons.append("enabled")
    elif window.get("enabled") is False:
        score -= 15
        reasons.append("disabled")
    if area >= 300_000:
        score += 35
        reasons.append("large_window")
    elif area >= 50_000:
        score += 20
        reasons.append("normal_window")
    elif area == 0:
        score -= 60
        reasons.append("zero_area")
    else:
        score -= 20
        reasons.append("tiny_window")
    if any(token in joined_text for token in MEETING_WINDOW_LOADING_TOKENS):
        score -= 80
        reasons.append("loading_surface")
    if "tool" in class_name or "popup" in class_name:
        score -= 10
        reasons.append("secondary_window_hint")
    return score, reasons


async def snapshot_tencent_meeting(window_handle: int | None, include_screenshot: bool = True) -> ToolResult:
    active_window_handle = window_handle
    snapshot = await _snapshot_meeting_pass(active_window_handle, include_screenshot=include_screenshot)
    if _is_window_handle_invalid(snapshot):
        reacquired = await ensure_tencent_meeting_ready(timeout_ms=10000)
        if reacquired.status == "success":
            new_handle = reacquired.data.get("window_handle")
            active_window_handle = new_handle
            retry = await _snapshot_meeting_pass(new_handle, include_screenshot=include_screenshot)
            retry_desktop = retry.data.setdefault("desktop", {})
            retry_desktop["window_reacquire"] = {
                "attempted": True,
                "reason": "WINDOW_HANDLE_INVALID",
                "old_window_handle": window_handle,
                "new_window_handle": new_handle,
                "status": retry.status,
            }
            if retry.status == "success":
                retry_desktop["summary"] = build_summary(retry_desktop)
                snapshot = retry
            else:
                snapshot_desktop = snapshot.data.setdefault("desktop", {})
                snapshot_desktop["window_reacquire"] = retry_desktop["window_reacquire"]
        else:
            snapshot_desktop = snapshot.data.setdefault("desktop", {})
            snapshot_desktop["window_reacquire"] = {
                "attempted": True,
                "reason": "WINDOW_HANDLE_INVALID",
                "old_window_handle": window_handle,
                "status": reacquired.status,
                "error": reacquired.error,
            }
    if _should_retry_initial_qt_surface(snapshot) or _has_abnormal_screenshot_thumbnail(snapshot):
        first_desktop = snapshot.data.get("desktop") or {}
        first_ref_count = first_desktop.get("ref_count", len(first_desktop.get("controls") or []))
        first_screenshot_chars = _screenshot_thumbnail_chars(snapshot)
        retry_reason = _snapshot_retry_reason(snapshot)
        await asyncio.sleep(2)
        retry = await _snapshot_meeting_pass(active_window_handle, include_screenshot=include_screenshot)
        if retry.status == "success":
            retry_desktop = retry.data.setdefault("desktop", {})
            used_retry_snapshot = _retry_snapshot_exposes_meeting_surface(retry_desktop) or (
                _has_abnormal_screenshot_thumbnail(snapshot) and not _has_abnormal_screenshot_thumbnail(retry)
            )
            retry_desktop["snapshot_retry"] = _build_snapshot_retry_summary(
                first_ref_count=first_ref_count,
                second_desktop=retry_desktop,
                reason=retry_reason,
                used_retry_snapshot=used_retry_snapshot,
                first_screenshot_chars=first_screenshot_chars,
                second_screenshot_chars=_screenshot_thumbnail_chars(retry),
            )
            retry_desktop["summary"] = build_summary(retry_desktop)
            if used_retry_snapshot:
                return retry
            snapshot_desktop = snapshot.data.setdefault("desktop", {})
            snapshot_desktop["snapshot_retry"] = retry_desktop["snapshot_retry"]
            snapshot_desktop["summary"] = build_summary(snapshot_desktop)
    if _should_try_alternative_window(snapshot):
        alternative = await _try_alternative_meeting_window(active_window_handle, include_screenshot=include_screenshot)
        if alternative is not None:
            if alternative.status == "success" and not _should_try_alternative_window(alternative):
                return alternative
            snapshot_desktop = snapshot.data.setdefault("desktop", {})
            snapshot_desktop["window_reacquire"] = (alternative.data.get("desktop") or {}).get("window_reacquire")
            snapshot_desktop["summary"] = build_summary(snapshot_desktop)
    return snapshot


def latest_snapshot_window_handle(snapshot: ToolResult, fallback: int | None = None) -> int | None:
    desktop = snapshot.data.get("desktop") if isinstance(snapshot.data, dict) else None
    handle = (desktop or {}).get("window_handle")
    return handle if handle else fallback


def _is_window_handle_invalid(snapshot: ToolResult) -> bool:
    return bool(snapshot.error and snapshot.error.get("code") == "WINDOW_HANDLE_INVALID")


def _should_try_alternative_window(snapshot: ToolResult) -> bool:
    return snapshot.status == "success" and (
        _should_retry_initial_qt_surface(snapshot) or _has_abnormal_screenshot_thumbnail(snapshot)
    )


async def _try_alternative_meeting_window(window_handle: int | None, include_screenshot: bool = True) -> ToolResult | None:
    if not window_handle:
        return None
    reacquired = await ensure_tencent_meeting_ready(
        timeout_ms=8000,
        exclude_window_handles={int(window_handle)},
        launch_if_missing=False,
    )
    if reacquired.status != "success":
        return ToolResult(
            "failed",
            "未找到可替代的腾讯会议窗口",
            data={
                "desktop": {
                    "window_reacquire": {
                        "attempted": True,
                        "reason": "ABNORMAL_SHELL_WINDOW",
                        "old_window_handle": window_handle,
                        "status": reacquired.status,
                        "error": reacquired.error,
                    }
                }
            },
            error=reacquired.error,
        )
    new_handle = reacquired.data.get("window_handle")
    if not new_handle or int(new_handle) == int(window_handle):
        return None
    retry = await _snapshot_meeting_pass(new_handle, include_screenshot=include_screenshot)
    retry_desktop = retry.data.setdefault("desktop", {})
    retry_desktop["window_reacquire"] = {
        "attempted": True,
        "reason": "ABNORMAL_SHELL_WINDOW",
        "old_window_handle": window_handle,
        "new_window_handle": new_handle,
        "status": retry.status,
        "window_selection": reacquired.data.get("window_selection"),
    }
    if retry.status == "success":
        retry_desktop["summary"] = build_summary(retry_desktop)
    return retry


async def _snapshot_meeting_pass(window_handle: int | None, include_screenshot: bool = True) -> ToolResult:
    snapshot = await run_desktop_tool_with_timeout(
        "desktop_snapshot",
        desktop_snapshot,
        timeout_ms=DESKTOP_SNAPSHOT_TIMEOUT_MS,
        timeout_internal_code="TENCENT_MEETING_SNAPSHOT_TIMEOUT",
        timeout_message="腾讯会议窗口 snapshot 超时",
        timeout_detail="desktop_snapshot 超过 Phase 6 局部超时预算",
        timeout_suggestion="请向用户展示当前窗口状态；如控件树不可用，应进入人工确认或手动完成验证",
        window_handle=window_handle,
        include_screenshot=include_screenshot,
        backend="uia",
    )
    snapshot = enrich_meeting_snapshot(snapshot)
    if snapshot.status == "success":
        desktop = snapshot.data.get("desktop") or {}
        if desktop.get("summary", {}).get("business_controls_not_exposed"):
            fallback = await run_desktop_tool_with_timeout(
                "desktop_snapshot_win32",
                desktop_snapshot,
                timeout_ms=DESKTOP_SNAPSHOT_TIMEOUT_MS,
                timeout_internal_code="TENCENT_MEETING_WIN32_SNAPSHOT_TIMEOUT",
                timeout_message="腾讯会议 Win32 snapshot 超时",
                timeout_detail="UIA 控件未暴露后，Win32 fallback snapshot 超过 Phase 6 局部超时预算",
                timeout_suggestion="请进入人工确认；Phase 6 不使用截图/OCR/坐标作为主流程定位",
                window_handle=window_handle,
                include_screenshot=include_screenshot,
                backend="win32",
            )
            fallback = enrich_meeting_snapshot(fallback)
            if fallback.status == "success":
                fallback_desktop = fallback.data.setdefault("desktop", {})
                if desktop.get("snapshot_retry"):
                    fallback_desktop["snapshot_retry"] = desktop.get("snapshot_retry")
                fallback_desktop.setdefault("fallbacks", []).append(
                    {"from": "uia", "to": "win32", "reason": "meeting controls not exposed in uia", "source": "MeetingPhase6"}
                )
                fallback_desktop["summary"] = build_summary(fallback_desktop)
                return fallback
    return snapshot


def enrich_meeting_snapshot(result: ToolResult) -> ToolResult:
    if result.status != "success":
        return result
    desktop = result.data.setdefault("desktop", {})
    desktop["current_page"] = detect_current_meeting_page(desktop)
    desktop["meeting_candidates"] = build_meeting_candidates(desktop)
    desktop["candidate_count"] = len(desktop["meeting_candidates"])
    desktop["summary"] = build_summary(desktop)
    return result


def detect_current_meeting_page(desktop: dict[str, Any]) -> str:
    text = _desktop_text(desktop)
    if any(token in text for token in MEETING_WINDOW_LOADING_TOKENS):
        return "loading"
    if "qapplication.wemeet://page/home" in text:
        return "home"
    if "qapplication.wemeet://page/join" in text or "meeting/join" in text:
        return "join"
    if "qapplication.wemeet://page/quick" in text or "meeting/quick" in text:
        return "quick"
    if any(keyword.lower() in text for keyword in PRE_MEETING_SETTING_KEYWORDS):
        return "pre_meeting"
    if any(keyword.lower() in text for keyword in ("离开会议", "共享屏幕", "participants", "share screen", "leave meeting")):
        return "in_meeting"
    return "unknown"


def build_meeting_candidates(desktop: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen_refs: set[str] = set()
    for control in desktop.get("controls") or []:
        candidate_type = None
        confidence = "medium"
        if _matches_keywords(control, JOIN_ENTRY_KEYWORDS, exclude=EXCLUDE_COMMON_ACTION_KEYWORDS) and _is_interactable(control):
            candidate_type = "join_meeting"
            confidence = "high" if _name_equals(control, "加入会议") else "medium"
        elif _matches_keywords(control, CREATE_ENTRY_KEYWORDS, exclude=EXCLUDE_CREATE_ENTRY_KEYWORDS) and _is_interactable(control):
            candidate_type = "quick_meeting"
            confidence = "high" if _name_equals(control, "快速会议") else "medium"
        elif _looks_like_meeting_code_input(control):
            candidate_type = "meeting_code_input"
            confidence = "high"
        elif select_display_name_input_ref({"desktop": {"controls": [control]}}):
            candidate_type = "display_name_input"
        if candidate_type:
            candidate = _candidate(control, candidate_type, confidence)
            candidates.append(candidate)
            if candidate.get("ref"):
                seen_refs.add(str(candidate.get("ref")))
    candidates.extend(_infer_home_entry_candidates(desktop, seen_refs))
    rank = {"high": 0, "medium": 1, "low": 2}
    type_rank = {"join_meeting": 0, "quick_meeting": 1, "meeting_code_input": 2, "display_name_input": 3}
    candidates.sort(key=lambda item: (rank.get(item["confidence"], 9), type_rank.get(item["candidate_type"], 9), 0 if item.get("auto_id") else 1))
    return candidates[:20]


def detect_login_required(snapshot_data: dict[str, Any]) -> dict[str, str] | None:
    return _detect_keywords(snapshot_data, LOGIN_KEYWORDS, "LOGIN_REQUIRED", "TENCENT_MEETING_LOGIN_REQUIRED", "检测到腾讯会议需要登录或扫码", "请在电脑端完成登录/扫码后点击继续")


def detect_permission_required(snapshot_data: dict[str, Any]) -> dict[str, str] | None:
    return _detect_keywords(snapshot_data, PERMISSION_KEYWORDS, "PERMISSION_REQUIRED", "TENCENT_MEETING_PERMISSION_REQUIRED", "检测到腾讯会议权限提示", "请在电脑端处理权限后点击继续")


def detect_url_scheme_protocol_dialog(snapshot_data: dict[str, Any]) -> dict[str, str] | None:
    return _detect_keywords(
        snapshot_data,
        URL_SCHEME_PROTOCOL_DIALOG_KEYWORDS,
        "URL_SCHEME_NOT_REGISTERED",
        "WINDOWS_PROTOCOL_HANDLER_DIALOG_DETECTED",
        "检测到 Windows 协议选择窗口，Tencent Meeting URL Scheme 未注册或不可用",
        "不要点击 Microsoft Store；请关闭弹窗后在电脑端手动打开腾讯会议页面",
    )


def detect_cef_like_surface(snapshot_data: dict[str, Any]) -> bool:
    desktop = snapshot_data.get("desktop") or {}
    return bool((desktop.get("summary") or {}).get("cef_like_surface_detected"))


def detect_abnormal_meeting_snapshot(snapshot: ToolResult) -> bool:
    return _has_abnormal_screenshot_thumbnail(snapshot)


def select_interactable_ref_by_keywords(
    snapshot_data: dict[str, Any],
    keywords: list[str],
    *,
    exclude: list[str] | None = None,
    preferred_control_types: set[str] | None = None,
) -> dict[str, Any] | None:
    inferred = _select_candidate_by_keywords(snapshot_data, keywords, exclude=exclude)
    if inferred:
        return inferred
    controls = (snapshot_data.get("desktop") or {}).get("controls") or []
    matches = []
    for control in controls:
        if not _is_interactable(control):
            continue
        if preferred_control_types and str(control.get("control_type") or "") not in preferred_control_types:
            continue
        if not _matches_keywords(control, keywords, exclude=exclude or EXCLUDE_COMMON_ACTION_KEYWORDS):
            continue
        score = 0
        name = str(control.get("name") or "")
        if any(name.lower() == keyword.lower() for keyword in keywords):
            score -= 20
        if str(control.get("control_type") or "") == "Button":
            score -= 10
        if control.get("auto_id"):
            score -= 2
        matches.append((score, control))
    matches.sort(key=lambda item: item[0])
    return matches[0][1] if matches else None


def _select_candidate_by_keywords(snapshot_data: dict[str, Any], keywords: list[str], *, exclude: list[str] | None = None) -> dict[str, Any] | None:
    desktop = snapshot_data.get("desktop") or {}
    candidates = desktop.get("meeting_candidates") or []
    matches = []
    for candidate in candidates:
        if exclude and _matches_keywords(candidate, exclude, exclude=[]):
            continue
        if not _matches_keywords(candidate, keywords, include_value=True, exclude=exclude or []):
            continue
        score = 0
        if candidate.get("candidate_source") == "control_tree_inferred":
            score += 8
        if candidate.get("confidence") == "high":
            score -= 20
        elif candidate.get("confidence") == "medium":
            score -= 10
        matches.append((score, candidate))
    matches.sort(key=lambda item: item[0])
    return matches[0][1] if matches else None


def select_edit_ref_by_keywords(snapshot_data: dict[str, Any], keywords: list[str]) -> dict[str, Any] | None:
    controls = (snapshot_data.get("desktop") or {}).get("controls") or []
    exact_matches = []
    generic_matches = []
    for control in controls:
        if not _is_safe_edit(control):
            continue
        if _matches_keywords(control, keywords, exclude=SENSITIVE_INPUT_EXCLUDES):
            exact_matches.append(control)
        else:
            generic_matches.append(control)
    if exact_matches:
        return exact_matches[0]
    return generic_matches[0] if generic_matches else None


def select_display_name_input_ref(snapshot_data: dict[str, Any]) -> dict[str, Any] | None:
    controls = (snapshot_data.get("desktop") or {}).get("controls") or []
    for control in controls:
        if not _is_safe_edit(control):
            continue
        if _matches_keywords(control, DISPLAY_NAME_INPUT_KEYWORDS, exclude=SENSITIVE_INPUT_EXCLUDES):
            return control
    return None


def detect_pre_meeting_settings(snapshot_data: dict[str, Any]) -> bool:
    return _has_any_keywords(snapshot_data, PRE_MEETING_SETTING_KEYWORDS)


def build_warning(warning_code: str | None) -> dict[str, str] | None:
    if not warning_code:
        return None
    detail = "会议码位数较短，Demo 兼容继续执行" if warning_code == "MEETING_CODE_TOO_SHORT" else "会议码位数较长，Demo 兼容继续执行"
    return {"code": warning_code, "detail": detail, "suggestion": "如腾讯会议提示会议不存在，请重新输入会议码"}


async def build_human_confirmation_required(
    ctx: SkillContext,
    *,
    reason: str,
    message: str,
    resume_point: str,
    previous_safe_checkpoint: str,
    snapshot: ToolResult | None = None,
    error: dict[str, str] | None = None,
    timeout_ms: int = HUMAN_CONFIRMATION_TIMEOUT_MS,
) -> dict[str, Any] | None:
    data = snapshot.data if snapshot else {"meeting": {"current_state": reason}}
    desktop = (data.get("desktop") or {}) if isinstance(data, dict) else {}
    observation = ctx.reporter.build_observation(
        data=data,
        error=error or {"code": reason, "detail": message, "suggestion": "请用户在电脑端处理后点击继续"},
        screenshot_thumbnail=(snapshot.observation or {}).get("screenshot_thumbnail") if snapshot else None,
    )
    observation["level"] = "full"
    observation["active_window_title"] = desktop.get("window_title")
    await ctx.reporter.websocket_client.send_json(
        {
            "type": "human_confirmation_required",
            "task_id": ctx.task_id,
            "skill_name": ctx.skill_name,
            "reason": reason,
            "message": message,
            "options": [
                {"id": "continue", "label": "我已处理，继续执行"},
                {"id": "cancel", "label": "取消任务"},
            ],
            "resume_point": resume_point,
            "previous_safe_checkpoint": previous_safe_checkpoint,
            "timeout_ms": timeout_ms,
            "observation": observation,
            "timestamp": int(time.time() * 1000),
        }
    )
    response = await ctx.agent_core.wait_for_human_response(ctx.task_id, timeout_seconds=timeout_ms / 1000)
    return response


async def build_manual_completion_required(
    ctx: SkillContext,
    *,
    reason: str,
    message: str,
    resume_point: str,
    previous_safe_checkpoint: str,
    snapshot: ToolResult | None = None,
    error: dict[str, str] | None = None,
    timeout_ms: int = HUMAN_CONFIRMATION_TIMEOUT_MS,
) -> dict[str, Any] | None:
    data = snapshot.data if snapshot else {"meeting": {"current_state": reason}}
    desktop = (data.get("desktop") or {}) if isinstance(data, dict) else {}
    observation = ctx.reporter.build_observation(
        data=data,
        error=error or {
            "code": reason,
            "detail": message,
            "suggestion": "Phase 6 无法继续自动操作该腾讯会议界面；请在电脑端手动完成后点击验证，或取消任务",
        },
        screenshot_thumbnail=(snapshot.observation or {}).get("screenshot_thumbnail") if snapshot else None,
    )
    observation["level"] = "full"
    observation["active_window_title"] = desktop.get("window_title")
    await ctx.reporter.websocket_client.send_json(
        {
            "type": "human_confirmation_required",
            "mode": "manual_completion_required",
            "task_id": ctx.task_id,
            "skill_name": ctx.skill_name,
            "reason": reason,
            "message": message,
            "options": [
                {"id": "continue", "label": "我已手动完成，验证结果"},
                {"id": "cancel", "label": "取消任务"},
            ],
            "resume_point": resume_point,
            "previous_safe_checkpoint": previous_safe_checkpoint,
            "timeout_ms": timeout_ms,
            "observation": observation,
            "timestamp": int(time.time() * 1000),
        }
    )
    response = await ctx.agent_core.wait_for_human_response(ctx.task_id, timeout_seconds=timeout_ms / 1000)
    return response


def build_summary(desktop: dict[str, Any]) -> dict[str, Any]:
    controls = desktop.get("controls") or []
    candidates = desktop.get("meeting_candidates") or []
    business_controls_not_exposed = not candidates and not any(_looks_like_business_control(control) for control in controls)
    retry = desktop.get("snapshot_retry") or {}
    summary = {
        "backend": desktop.get("backend"),
        "snapshot_id": desktop.get("snapshot_id"),
        "current_page": desktop.get("current_page") or detect_current_meeting_page(desktop),
        "ref_count": desktop.get("ref_count", len(controls)),
        "controls_count": len(controls),
        "candidate_count": len(candidates),
        "candidate_types": sorted({candidate.get("candidate_type") for candidate in candidates if candidate.get("candidate_type")}),
        "candidate_sources": sorted({candidate.get("candidate_source") for candidate in candidates if candidate.get("candidate_source")}),
        "candidate_empty_reason": "未发现可安全操作的腾讯会议业务候选控件" if not candidates else None,
        "business_controls_not_exposed": business_controls_not_exposed,
        "cef_like_surface_detected": business_controls_not_exposed and _interactable_controls_are_window_chrome_only(controls),
        "snapshot_retry_attempted": bool(retry.get("snapshot_retry_attempted", False)),
        "snapshot_retry_reason": retry.get("snapshot_retry_reason"),
        "first_ref_count": retry.get("first_ref_count"),
        "second_ref_count": retry.get("second_ref_count"),
        "used_retry_snapshot": bool(retry.get("used_retry_snapshot", False)),
    }
    if retry:
        summary.update(retry)
        if retry.get("snapshot_retry_attempted") and not retry.get("used_retry_snapshot") and retry.get("second_ref_count", 0) <= 1:
            summary["cef_like_surface_detected"] = True
            summary["business_controls_not_exposed"] = True
    return summary


def _should_retry_initial_qt_surface(snapshot: ToolResult) -> bool:
    if snapshot.status != "success":
        return False
    desktop = snapshot.data.get("desktop") or {}
    summary = desktop.get("summary") or {}
    controls = desktop.get("controls") or []
    ref_count = int(desktop.get("ref_count") or len(controls))
    controls_count = len(controls)
    candidates = desktop.get("meeting_candidates") or []
    fallbacks = desktop.get("fallbacks") or []
    class_text = " ".join(
        str(control.get(key) or "")
        for control in controls
        for key in ("control_type", "class_name", "auto_id")
    )
    class_like_surface = any(token.lower() in class_text.lower() for token in ("qt", "cef", "chromium", "qt680qwindowicon"))
    fallback_like_surface = desktop.get("backend") == "win32" and any(
        item.get("from") == "uia"
        and item.get("to") == "win32"
        and "meeting controls not exposed" in str(item.get("reason") or "").lower()
        for item in fallbacks
    )
    return (
        ref_count <= 1
        and controls_count <= 1
        and not candidates
        and (class_like_surface or fallback_like_surface)
        and bool(summary.get("business_controls_not_exposed"))
    )


def _retry_snapshot_exposes_meeting_surface(desktop: dict[str, Any]) -> bool:
    controls = desktop.get("controls") or []
    summary = desktop.get("summary") or {}
    current_page = desktop.get("current_page") or summary.get("current_page") or detect_current_meeting_page(desktop)
    return (
        len(controls) > 1
        or int(desktop.get("ref_count") or len(controls)) > 1
        or current_page in {"home", "join", "quick", "pre_meeting", "in_meeting"}
        or bool(desktop.get("meeting_candidates"))
    )


def _build_snapshot_retry_summary(
    first_ref_count: int,
    second_desktop: dict[str, Any],
    *,
    reason: str = "qt_surface_initially_only_one_control",
    used_retry_snapshot: bool | None = None,
    first_screenshot_chars: int | None = None,
    second_screenshot_chars: int | None = None,
) -> dict[str, Any]:
    second_controls = second_desktop.get("controls") or []
    second_ref_count = int(second_desktop.get("ref_count") or len(second_controls))
    if used_retry_snapshot is None:
        used_retry_snapshot = _retry_snapshot_exposes_meeting_surface(second_desktop)
    return {
        "snapshot_retry_attempted": True,
        "snapshot_retry_reason": reason,
        "first_ref_count": first_ref_count,
        "second_ref_count": second_ref_count,
        "used_retry_snapshot": bool(used_retry_snapshot),
        "first_screenshot_chars": first_screenshot_chars,
        "second_screenshot_chars": second_screenshot_chars,
    }


def _snapshot_retry_reason(snapshot: ToolResult) -> str:
    if _has_abnormal_screenshot_thumbnail(snapshot):
        return "abnormal_screenshot_thumbnail"
    return "qt_surface_initially_only_one_control"


def _has_abnormal_screenshot_thumbnail(snapshot: ToolResult) -> bool:
    if snapshot.status != "success":
        return False
    if _screenshot_thumbnail_chars(snapshot) >= MIN_MEETING_SCREENSHOT_THUMBNAIL_CHARS:
        return False
    desktop = snapshot.data.get("desktop") or {}
    controls = desktop.get("controls") or []
    summary = desktop.get("summary") or {}
    return (
        int(desktop.get("ref_count") or len(controls)) <= 1
        and len(controls) <= 1
        and not desktop.get("meeting_candidates")
        and bool(summary.get("business_controls_not_exposed"))
    )


def _screenshot_thumbnail_chars(snapshot: ToolResult) -> int:
    thumbnail = (snapshot.observation or {}).get("screenshot_thumbnail")
    return len(thumbnail) if isinstance(thumbnail, str) else 0


def _detect_keywords(snapshot_data: dict[str, Any], keywords: list[str], code: str, internal_code: str, detail: str, suggestion: str) -> dict[str, str] | None:
    if _has_any_keywords(snapshot_data, keywords):
        return {"code": code, "internal_code": internal_code, "detail": detail, "suggestion": suggestion}
    return None


def _has_any_keywords(snapshot_data: dict[str, Any], keywords: list[str]) -> bool:
    controls = (snapshot_data.get("desktop") or {}).get("controls") or []
    return any(_matches_keywords(control, keywords, include_value=True, exclude=[]) for control in controls)


def _candidate(control: dict[str, Any], candidate_type: str, confidence: str) -> dict[str, Any]:
    return {
        "candidate_type": candidate_type,
        "ref": control.get("ref"),
        "snapshot_id": control.get("snapshot_id"),
        "name": control.get("name"),
        "control_type": control.get("control_type"),
        "auto_id": control.get("auto_id"),
        "class_name": control.get("class_name"),
        "enabled": bool(control.get("enabled")),
        "visible": bool(control.get("visible")),
        "interactable": bool(control.get("interactable")),
        "editable": bool(control.get("editable")),
        "is_password": bool(control.get("is_password")),
        "confidence": confidence,
        "candidate_source": control.get("candidate_source") or "direct_control",
        "action_source": control.get("action_source") or "uia_direct",
        "explanation": control.get("explanation"),
        "matched_rule": f"candidate_type={candidate_type}",
        "exclude_checked": True,
        "source": control.get("source"),
        "bounding_box": control.get("bounding_box"),
    }


def _infer_home_entry_candidates(desktop: dict[str, Any], seen_refs: set[str]) -> list[dict[str, Any]]:
    if (desktop.get("current_page") or detect_current_meeting_page(desktop)) != "home":
        return []
    controls = desktop.get("controls") or []
    inferred: list[dict[str, Any]] = []
    for label in controls:
        candidate_type = None
        if _matches_keywords(label, JOIN_ENTRY_KEYWORDS, exclude=EXCLUDE_COMMON_ACTION_KEYWORDS):
            candidate_type = "join_meeting"
        elif _matches_keywords(label, CREATE_ENTRY_KEYWORDS, exclude=EXCLUDE_CREATE_ENTRY_KEYWORDS):
            candidate_type = "quick_meeting"
        if not candidate_type:
            continue
        target = _nearest_click_container(label, controls)
        if not target or not target.get("ref") or str(target.get("ref")) in seen_refs:
            continue
        inferred_control = dict(target)
        inferred_control.update(
            {
                "name": label.get("name") or target.get("name"),
                "candidate_source": "control_tree_inferred",
                "action_source": "uia_tree_inferred",
                "explanation": "根据控件树结构和相邻控件推断",
            }
        )
        inferred.append(_candidate(inferred_control, candidate_type, "low"))
        seen_refs.add(str(target.get("ref")))
    return inferred


def _nearest_click_container(label: dict[str, Any], controls: list[dict[str, Any]]) -> dict[str, Any] | None:
    label_path = label.get("tree_path") or []
    label_box = label.get("bounding_box") or {}
    best: tuple[int, dict[str, Any]] | None = None
    for control in controls:
        ref = control.get("ref")
        if not ref or not control.get("visible") or not control.get("enabled") or control.get("is_password"):
            continue
        if ref == label.get("ref"):
            continue
        control_type = str(control.get("control_type") or "")
        class_name = str(control.get("class_name") or "")
        if control_type not in {"Pane", "Button", "ListItem", "Image", "Custom"} and "NXQt" not in class_name:
            continue
        path = control.get("tree_path") or []
        score = _tree_distance(label_path, path) * 10 + _box_distance(label_box, control.get("bounding_box") or {})
        if best is None or score < best[0]:
            best = (score, control)
    return best[1] if best else None


def _tree_distance(left: list[int], right: list[int]) -> int:
    shared = 0
    for a, b in zip(left, right):
        if a != b:
            break
        shared += 1
    return (len(left) - shared) + (len(right) - shared)


def _box_distance(left: dict[str, Any], right: dict[str, Any]) -> int:
    try:
        lx = int(left.get("x", 0)) + int(left.get("w", 0)) // 2
        ly = int(left.get("y", 0)) + int(left.get("h", 0)) // 2
        rx = int(right.get("x", 0)) + int(right.get("w", 0)) // 2
        ry = int(right.get("y", 0)) + int(right.get("h", 0)) // 2
        return abs(lx - rx) + abs(ly - ry)
    except Exception:
        return 9999


def _looks_like_meeting_code_input(control: dict[str, Any]) -> bool:
    return _is_safe_edit(control) and _matches_keywords(control, MEETING_CODE_INPUT_KEYWORDS, exclude=SENSITIVE_INPUT_EXCLUDES)


def _looks_like_business_control(control: dict[str, Any]) -> bool:
    return (
        (_matches_keywords(control, JOIN_ENTRY_KEYWORDS, exclude=EXCLUDE_COMMON_ACTION_KEYWORDS) and _is_interactable(control))
        or (_matches_keywords(control, CREATE_ENTRY_KEYWORDS, exclude=EXCLUDE_CREATE_ENTRY_KEYWORDS) and _is_interactable(control))
        or _looks_like_meeting_code_input(control)
    )


def _matches_keywords(control: dict[str, Any], keywords: list[str], *, include_value: bool = False, exclude: list[str] | None = None) -> bool:
    haystack_keys = ("name", "auto_id", "class_name", "value") if include_value else ("name", "auto_id", "class_name")
    haystack = " ".join(str(control.get(key) or "") for key in haystack_keys).lower()
    if exclude and any(token.lower() in haystack for token in exclude):
        return False
    return any(token.lower() in haystack for token in keywords)


def _desktop_text(desktop: dict[str, Any]) -> str:
    parts = []
    for control in desktop.get("controls") or []:
        parts.extend(str(control.get(key) or "") for key in ("name", "auto_id", "class_name", "value"))
    return " ".join(parts).lower()


def _name_equals(control: dict[str, Any], expected: str) -> bool:
    return str(control.get("name") or "").strip().lower() == expected.lower()


def _is_interactable(control: dict[str, Any]) -> bool:
    return bool(control.get("visible") and control.get("enabled") and control.get("interactable") and not control.get("is_password"))


def _is_safe_edit(control: dict[str, Any]) -> bool:
    if not (control.get("visible") and control.get("enabled") and control.get("editable") and not control.get("is_password")):
        return False
    haystack = " ".join(str(control.get(key) or "") for key in ("name", "auto_id", "class_name")).lower()
    return not any(token.lower() in haystack for token in SENSITIVE_INPUT_EXCLUDES)


def _interactable_controls_are_window_chrome_only(controls: list[dict[str, Any]]) -> bool:
    interactable = [control for control in controls if control.get("interactable") is True]
    if not interactable:
        return True
    return all(_is_window_chrome_control(control) for control in interactable)


def _is_window_chrome_control(control: dict[str, Any]) -> bool:
    name = str(control.get("name") or "").strip().lower()
    control_type = str(control.get("control_type") or "")
    class_name = str(control.get("class_name") or "").lower()
    if any(token in name for token in WINDOW_CHROME_NAME_TOKENS):
        return True
    return control_type in WINDOW_CHROME_CONTROL_TYPES and ("titlebar" in class_name or "caption" in class_name)
