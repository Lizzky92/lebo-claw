from __future__ import annotations

import asyncio
import os
import re
import time
from urllib.parse import parse_qs, urlencode, urlparse

from tools.tool_result import ToolResult


ALLOWED_MEETING_SCHEMES = ("wemeet://", "wemeetapp://")
ALLOWED_MEETING_SCHEME_NAMES = ("wemeet", "wemeetapp")
SAFE_ACTIONS = {"join", "quick"}
URL_SCHEME_PROBE_TIMEOUT_MS = 2000
URL_SCHEME_START_TIMEOUT_MS = 3000
MASKED_MEETING_CODE_RE = re.compile(r"^<(?:masked|meeting_code(?::\d+ digits)?)>$", re.IGNORECASE)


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


def meeting_url_diagnostics(url: str) -> dict[str, object]:
    query = urlparse(url or "").query
    values = parse_qs(query, keep_blank_values=True).get("meeting_code") or []
    code = str(values[0]).strip() if values else ""
    is_digit = bool(re.fullmatch(r"\d+", code))
    is_placeholder = bool(MASKED_MEETING_CODE_RE.fullmatch(code))
    sanitized_for_log = mask_meeting_url(url) != (url or "")
    return {
        "scheme_code_present": bool(code),
        "scheme_code_len": len(code) if is_digit else 0,
        "scheme_code_is_digit": is_digit,
        "scheme_code_is_placeholder": is_placeholder,
        "scheme_url_was_sanitized_for_log": sanitized_for_log,
        "actual_scheme_sanitized_for_log": sanitized_for_log,
    }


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
    try:
        registered_schemes = await asyncio.wait_for(
            asyncio.to_thread(get_registered_meeting_schemes),
            timeout=URL_SCHEME_PROBE_TIMEOUT_MS / 1000,
        )
    except asyncio.TimeoutError:
        registered_schemes = []
    url_scheme = {
        "attempted": True,
        "action": infer_meeting_url_action(url),
        "scheme_used": mask_meeting_url(url),
        **meeting_url_diagnostics(url),
        "registered_schemes": registered_schemes,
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
    if url_scheme["action"] == "join" and (
        url_scheme["scheme_code_is_placeholder"]
        or not url_scheme["scheme_code_is_digit"]
        or not 4 <= int(url_scheme["scheme_code_len"]) <= 15
    ):
        url_scheme["error_code"] = "URL_SCHEME_INVALID_MEETING_CODE"
        return ToolResult(
            "failed",
            "URL Scheme 会议码无效，已禁止自动唤起",
            data={"url_scheme": url_scheme},
            error={
                "code": "URL_SCHEME_INVALID_MEETING_CODE",
                "internal_code": "URL_SCHEME_MEETING_CODE_NOT_REAL_DIGITS",
                "detail": "join URL Scheme 必须携带 4-15 位真实数字会议码，禁止使用脱敏占位符或非数字值",
                "suggestion": "请检查调度链路，确保脱敏只发生在日志/展示层；必要时进入人工确认",
            },
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
    scheme = scheme_from_url(url)
    try:
        scheme_registered = await asyncio.wait_for(
            asyncio.to_thread(probe_url_scheme_registered, scheme),
            timeout=URL_SCHEME_PROBE_TIMEOUT_MS / 1000,
        )
    except asyncio.TimeoutError:
        url_scheme["error_code"] = "URL_SCHEME_PROBE_TIMEOUT"
        return ToolResult(
            "timeout",
            "Tencent Meeting URL Scheme 注册探测超时",
            data={"url_scheme": url_scheme},
            error={
                "code": "TIMEOUT",
                "internal_code": "URL_SCHEME_PROBE_TIMEOUT",
                "detail": f"读取 HKCR\\{scheme}\\shell\\open\\command 超过 {URL_SCHEME_PROBE_TIMEOUT_MS}ms",
                "suggestion": "请进入 human_confirmation_required，由用户在电脑端处理",
            },
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
    if not scheme_registered:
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
        await asyncio.wait_for(
            asyncio.to_thread(os.startfile, url),  # type: ignore[attr-defined]
            timeout=URL_SCHEME_START_TIMEOUT_MS / 1000,
        )
        url_scheme["launched"] = True
        return ToolResult(
            "success",
            "已尝试通过 Tencent Meeting URL Scheme 唤起应用",
            data={"url_scheme": url_scheme},
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
    except asyncio.TimeoutError:
        url_scheme["error_code"] = "URL_SCHEME_TIMEOUT"
        return ToolResult(
            "timeout",
            "Tencent Meeting URL Scheme 启动超时",
            data={"url_scheme": url_scheme},
            error={
                "code": "TIMEOUT",
                "internal_code": "URL_SCHEME_LAUNCH_TIMEOUT",
                "detail": f"os.startfile 超过 {URL_SCHEME_START_TIMEOUT_MS}ms",
                "suggestion": "请进入 human_confirmation_required，由用户在电脑端处理",
            },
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
