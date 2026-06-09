from __future__ import annotations

import os
import re
import time
from urllib.parse import urlencode

from tools.tool_result import ToolResult


ALLOWED_MEETING_SCHEMES = ("wemeet://", "wemeetapp://")
SAFE_ACTIONS = {"join", "quick"}


def sanitize_display_name(name: str | None) -> str | None:
    text = (name or "").strip()
    if not text or len(text) > 50:
        return None
    return text if re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9 .\-()（）]{1,50}", text) else None


def build_safe_meeting_url(action: str, meeting_code: str | None = None, display_name: str | None = None) -> str:
    if action not in SAFE_ACTIONS:
        raise ValueError("Unsupported Tencent Meeting URL action")
    params: dict[str, str] = {}
    if action == "join":
        if not re.fullmatch(r"\d{4,15}", meeting_code or ""):
            raise ValueError("meeting_code must be 4-15 digits")
        params["meeting_code"] = str(meeting_code)
        safe_name = sanitize_display_name(display_name)
        if safe_name:
            params["name"] = safe_name
        return "wemeetapp://page/meeting/join?" + urlencode(params)
    return "wemeetapp://page/meeting/quick"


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


def is_meeting_url_scheme_available() -> bool:
    """Best-effort local capability flag; Phase 6 does not assume schemes are registered."""
    return os.name == "nt" and hasattr(os, "startfile")


async def launch_meeting_url_scheme(url: str) -> ToolResult:
    start = time.perf_counter()
    url_scheme = {
        "attempted": True,
        "action": infer_meeting_url_action(url),
        "scheme_used": mask_meeting_url(url),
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
    if not is_meeting_url_scheme_available():
        url_scheme["error_code"] = "URL_SCHEME_NOT_VERIFIED"
        return ToolResult(
            "failed",
            "当前环境未验证 Tencent Meeting URL Scheme 可用",
            data={"url_scheme": url_scheme},
            error={
                "code": "URL_SCHEME_NOT_VERIFIED",
                "internal_code": "URL_SCHEME_NOT_VERIFIED",
                "detail": "未在本机确认 wemeet/wemeetapp 协议可唤起腾讯会议",
                "suggestion": "请进入 human_confirmation_required，由用户在电脑端处理",
            },
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
    try:
        os.startfile(url)  # type: ignore[attr-defined]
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
