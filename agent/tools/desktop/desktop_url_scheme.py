from __future__ import annotations

import asyncio
import os
import re
import time
from urllib.parse import urlencode

from tools.tool_result import ToolResult


ALLOWED_MEETING_SCHEMES = ("wemeet://", "wemeetapp://")
ALLOWED_MEETING_SCHEME_NAMES = ("wemeet", "wemeetapp")
SAFE_ACTIONS = {"join", "quick"}


def sanitize_display_name(name: str | None) -> str | None:
    text = (name or "").strip()
    if not text or len(text) > 50:
        return None
    return text if re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9 .\-()（）]{1,50}", text) else None


def _normalize_scheme(scheme: str) -> str:
    return (scheme or "").strip().lower().replace("://", "").rstrip(":")


def build_safe_meeting_url(
    action: str,
    meeting_code: str | None = None,
    display_name: str | None = None,
    *,
    scheme: str = "wemeetapp",
) -> str:
    if action not in SAFE_ACTIONS:
        raise ValueError("Unsupported Tencent Meeting URL action")
    scheme_name = _normalize_scheme(scheme)
    if scheme_name not in ALLOWED_MEETING_SCHEME_NAMES:
        raise ValueError("Unsupported Tencent Meeting URL scheme")
    params: dict[str, str] = {}
    if action == "join":
        if not re.fullmatch(r"\d{4,15}", meeting_code or ""):
            raise ValueError("meeting_code must be 4-15 digits")
        params["meeting_code"] = str(meeting_code)
        safe_name = sanitize_display_name(display_name)
        if safe_name:
            params["name"] = safe_name
        return f"{scheme_name}://page/meeting/join?" + urlencode(params)
    return f"{scheme_name}://page/meeting/quick"


def infer_meeting_url_action(url: str) -> str | None:
    lowered = (url or "").lower()
    if "meeting/join" in lowered or "page/join" in lowered:
        return "join"
    if "meeting/quick" in lowered or "page/quick" in lowered:
        return "quick"
    return None


def mask_meeting_url(url: str) -> str:
    return re.sub(r"meeting_code=\d+", "meeting_code=<masked>", url or "")


def is_safe_meeting_url(url: str) -> bool:
    if not any((url or "").startswith(prefix) for prefix in ALLOWED_MEETING_SCHEMES):
        return False
    lowered = url.lower()
    forbidden = ("password", "token", "session", "cookie")
    return not any(item in lowered for item in forbidden)


def scheme_from_url(url: str) -> str:
    match = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*)://", url or "")
    return _normalize_scheme(match.group(1) if match else "")


def probe_url_scheme_registered(scheme: str) -> bool:
    """Read HKCR only; never execute the registered protocol command."""
    scheme_name = _normalize_scheme(scheme)
    if scheme_name not in ALLOWED_MEETING_SCHEME_NAMES or os.name != "nt":
        return False
    try:
        import winreg  # type: ignore

        key_path = rf"{scheme_name}\shell\open\command"
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, key_path) as key:
            command, _ = winreg.QueryValueEx(key, "")
        return bool(str(command or "").strip())
    except Exception:
        return False


def get_registered_meeting_schemes() -> list[str]:
    return [scheme for scheme in ALLOWED_MEETING_SCHEME_NAMES if probe_url_scheme_registered(scheme)]


def build_registered_meeting_url(action: str, meeting_code: str | None = None, display_name: str | None = None) -> tuple[str | None, dict[str, object]]:
    registered = get_registered_meeting_schemes()
    probe = {
        "checked_schemes": list(ALLOWED_MEETING_SCHEME_NAMES),
        "registered_schemes": registered,
        "selected_scheme": registered[0] if registered else None,
    }
    if not registered:
        return None, probe
    return build_safe_meeting_url(action, meeting_code=meeting_code, display_name=display_name, scheme=registered[0]), probe


def is_meeting_url_scheme_available() -> bool:
    return os.name == "nt" and hasattr(os, "startfile") and bool(get_registered_meeting_schemes())


async def launch_meeting_url_scheme(url: str) -> ToolResult:
    start = time.perf_counter()
    url_scheme = {
        "attempted": True,
        "action": infer_meeting_url_action(url),
        "scheme_used": mask_meeting_url(url),
        "registered_schemes": await asyncio.to_thread(get_registered_meeting_schemes),
        "launched": False,
        "before_snapshot_id": None,
        "after_snapshot_id": None,
        "before_window_title": None,
        "after_window_title": None,
        "page_changed": None,
        "verified": False,
        "error_code": None,
    }
    if not is_safe_meeting_url(url):
        url_scheme["error_code"] = "URL_SCHEME_FAILED"
        return ToolResult(
            "failed",
            "URL Scheme 被安全策略阻断",
            data={"url_scheme": url_scheme},
            error={
                "code": "URL_SCHEME_FAILED",
                "internal_code": "UNSAFE_MEETING_URL_SCHEME",
                "detail": "仅允许 wemeet:// 或 wemeetapp://，且禁止 password/token/session/cookie 参数",
                "suggestion": "请使用 UIA ref 主链路或人工确认",
            },
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
    scheme = scheme_from_url(url)
    if not await asyncio.to_thread(probe_url_scheme_registered, scheme):
        url_scheme["error_code"] = "URL_SCHEME_NOT_REGISTERED"
        return ToolResult(
            "failed",
            "Tencent Meeting URL Scheme 未注册，已禁止自动唤起",
            data={"url_scheme": url_scheme},
            error={
                "code": "URL_SCHEME_NOT_REGISTERED",
                "internal_code": "URL_SCHEME_NOT_REGISTERED",
                "detail": rf"HKCR\{scheme}\shell\open\command 不存在或为空，未执行 os.startfile",
                "suggestion": "请进入 human_confirmation_required，由用户在电脑端处理",
            },
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
    try:
        await asyncio.to_thread(os.startfile, url)  # type: ignore[attr-defined]
        url_scheme["launched"] = True
        return ToolResult(
            "success",
            "已尝试通过 Tencent Meeting URL Scheme 唤起应用",
            data={"url_scheme": url_scheme},
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
    except Exception as exc:
        url_scheme["error_code"] = "URL_SCHEME_FAILED"
        return ToolResult(
            "failed",
            "Tencent Meeting URL Scheme 启动失败",
            data={"url_scheme": url_scheme},
            error={
                "code": "URL_SCHEME_FAILED",
                "internal_code": "URL_SCHEME_LAUNCH_FAILED",
                "detail": repr(exc),
                "suggestion": "请进入 human_confirmation_required，由用户在电脑端处理",
            },
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
