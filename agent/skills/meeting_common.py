from __future__ import annotations

import asyncio
import re
import time
from typing import Any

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


async def ensure_tencent_meeting_ready(timeout_ms: int = 15000) -> ToolResult:
    listed = desktop_list_windows()
    if listed.status != "success":
        return listed
    window = find_meeting_window(listed.data)
    if not window:
        launch = desktop_launch_app("tencent_meeting")
        if launch.status != "success":
            return launch
        waited = await wait_for_meeting_window(timeout_ms=timeout_ms)
        if waited.status != "success":
            return waited
        window = waited.data.get("window")
    handle = window.get("handle") if window else None
    activated = desktop_activate_window(window_handle=handle)
    if activated.status != "success":
        return activated
    return ToolResult(
        "success",
        f"已准备腾讯会议窗口：{window.get('title') if window else ''}",
        data={"window": window, "window_title": (window or {}).get("title"), "window_handle": handle},
    )


async def wait_for_meeting_window(timeout_ms: int = 15000) -> ToolResult:
    start = time.perf_counter()
    deadline = start + timeout_ms / 1000
    attempts = 0
    while time.perf_counter() < deadline:
        attempts += 1
        listed = desktop_list_windows()
        if listed.status == "success":
            window = find_meeting_window(listed.data)
            if window:
                return ToolResult(
                    "success",
                    f"已发现腾讯会议窗口：{window.get('title')}",
                    data={"window": window, "window_title": window.get("title"), "window_handle": window.get("handle"), "attempts": attempts},
                    duration_ms=int((time.perf_counter() - start) * 1000),
                )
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


def find_meeting_window(data: dict[str, Any]) -> dict[str, Any] | None:
    for window in data.get("windows") or []:
        title = str(window.get("title") or "")
        if any(keyword.lower() in title.lower() for keyword in TENCENT_MEETING_WINDOW_TITLE_KEYWORDS):
            return window
    return None


async def snapshot_tencent_meeting(window_handle: int | None, include_screenshot: bool = True) -> ToolResult:
    snapshot = await _snapshot_meeting_pass(window_handle, include_screenshot=include_screenshot)
    if _is_window_handle_invalid(snapshot):
        reacquired = await ensure_tencent_meeting_ready(timeout_ms=10000)
        if reacquired.status == "success":
            new_handle = reacquired.data.get("window_handle")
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
                return retry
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
        retry = await _snapshot_meeting_pass(window_handle, include_screenshot=include_screenshot)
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
    return snapshot


def latest_snapshot_window_handle(snapshot: ToolResult, fallback: int | None = None) -> int | None:
    desktop = snapshot.data.get("desktop") if isinstance(snapshot.data, dict) else None
    handle = (desktop or {}).get("window_handle")
    return handle if handle else fallback


def _is_window_handle_invalid(snapshot: ToolResult) -> bool:
    return bool(snapshot.error and snapshot.error.get("code") == "WINDOW_HANDLE_INVALID")


async def _snapshot_meeting_pass(window_handle: int | None, include_screenshot: bool = True) -> ToolResult:
    snapshot = await asyncio.to_thread(
        desktop_snapshot,
        window_handle=window_handle,
        include_screenshot=include_screenshot,
        backend="uia",
    )
    snapshot = enrich_meeting_snapshot(snapshot)
    if snapshot.status == "success":
        desktop = snapshot.data.get("desktop") or {}
        if desktop.get("summary", {}).get("business_controls_not_exposed"):
            fallback = await asyncio.to_thread(
                desktop_snapshot,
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
            "type": "manual_completion_required",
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
    text = _desktop_text(desktop)
    return (
        len(controls) > 1
        or int(desktop.get("ref_count") or len(controls)) > 1
        or (desktop.get("backend") == "uia" and "qapplication.wemeet://page/" in text)
        or (desktop.get("current_page") or summary.get("current_page")) == "home"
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
