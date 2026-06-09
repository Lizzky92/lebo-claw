from __future__ import annotations

import os
import re
from typing import Any


ALLOWED_APPS: dict[str, dict[str, Any]] = {
    "notepad": {
        "display_name": "记事本",
        "exe_candidates": ["notepad.exe"],
        "title_keywords": ["记事本", "Notepad"],
        "allow_type": True,
        "allow_click": True,
    },
    "calc": {
        "display_name": "计算器",
        "exe_candidates": ["calc.exe"],
        "title_keywords": ["计算器", "Calculator"],
        "allow_type": False,
        "allow_click": False,
    },
    "mspaint": {
        "display_name": "画图",
        "exe_candidates": ["mspaint.exe"],
        "title_keywords": ["画图", "Paint"],
        "allow_type": False,
        "allow_click": False,
    },
    "tencent_meeting": {
        "display_name": "腾讯会议",
        "process_names": [
            "wemeetapp.exe",
            "TencentMeeting.exe",
            "WeMeet.exe",
            "VooVMeeting.exe",
        ],
        "exe_candidates": [
            r"C:\Program Files (x86)\Tencent\WeMeet\wemeetapp.exe",
            r"C:\Program Files\Tencent\WeMeet\wemeetapp.exe",
            r"%LOCALAPPDATA%\Tencent\WeMeet\wemeetapp.exe",
            r"%APPDATA%\Tencent\WeMeet\wemeetapp.exe",
            r"%LOCALAPPDATA%\Programs\Tencent\WeMeet\wemeetapp.exe",
            r"%ProgramFiles(x86)%\Tencent\WeMeet\wemeetapp.exe",
            r"%ProgramFiles%\Tencent\WeMeet\wemeetapp.exe",
            "wemeetapp.exe",
            "TencentMeeting.exe",
            "WeMeet.exe",
            "VooVMeeting.exe",
        ],
        "title_keywords": ["腾讯会议", "Tencent Meeting", "WeMeet", "VooV Meeting"],
        "allow_type": False,
        "allow_click": False,
        "probe_only": True,
        "allow_meeting_code_input": True,
        "allow_display_name_input": True,
    },
}

REGISTRY_DISPLAY_NAME_KEYWORDS = (
    "腾讯会议",
    "WeMeet",
    "Tencent Meeting",
    "VooV Meeting",
)
TENCENT_MEETING_EXECUTABLE_NAMES = (
    "wemeetapp.exe",
    "TencentMeeting.exe",
    "WeMeet.exe",
    "VooVMeeting.exe",
)

PASSWORD_KEYWORDS = (
    "password",
    "passwd",
    "pwd",
    "密码",
    "口令",
    "verification code",
    "验证码",
    "otp",
    "one-time password",
    "one time password",
)
PASSWORD_CLASS_HINTS = ("password", "secure")
NON_PASSWORD_CODE_HINTS = (
    "meeting code",
    "meeting id",
    "会议码",
    "会议号",
    "邀请码",
    "invite code",
    "room code",
)
SENSITIVE_INPUT_HINTS = (
    "password",
    "passwd",
    "pwd",
    "密码",
    "验证码",
    "verification code",
    "otp",
    "phone",
    "手机号",
    "身份证",
    "银行卡",
)


def get_allowed_app(app_name: str | None) -> dict[str, Any] | None:
    if not app_name:
        return None
    return ALLOWED_APPS.get(app_name.strip().lower())


def resolve_app_executables(app_name: str) -> list[str]:
    config = get_allowed_app(app_name)
    if not config:
        return []
    candidates: list[str] = []
    candidates.extend(config.get("exe_candidates") or [])
    if app_name == "tencent_meeting":
        candidates.extend(find_app_paths_from_registry(list(REGISTRY_DISPLAY_NAME_KEYWORDS)))
    resolved: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        expanded = os.path.expandvars(str(candidate))
        if os.path.isabs(expanded) and not os.path.exists(expanded):
            continue
        key = expanded.lower()
        if key not in seen:
            seen.add(key)
            resolved.append(expanded)
    return resolved


def find_app_paths_from_registry(display_name_keywords: list[str]) -> list[str]:
    """Search Windows uninstall registry for local Tencent Meeting executables only."""
    try:
        import winreg  # type: ignore
    except Exception:
        return []

    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    paths: list[str] = []
    for root, subkey in roots:
        try:
            with winreg.OpenKey(root, subkey) as parent:
                for index in range(winreg.QueryInfoKey(parent)[0]):
                    try:
                        child_name = winreg.EnumKey(parent, index)
                        with winreg.OpenKey(parent, child_name) as child:
                            values = _registry_values(child, winreg)
                    except OSError:
                        continue
                    display_name = str(values.get("DisplayName") or "")
                    if not any(keyword.lower() in display_name.lower() for keyword in display_name_keywords):
                        continue
                    paths.extend(_paths_from_registry_values(values))
        except OSError:
            continue
    return _existing_unique_paths(paths)


def _registry_values(key: Any, winreg: Any) -> dict[str, str]:
    values: dict[str, str] = {}
    for index in range(winreg.QueryInfoKey(key)[1]):
        try:
            name, value, _ = winreg.EnumValue(key, index)
        except OSError:
            continue
        if name in {"DisplayName", "InstallLocation", "DisplayIcon", "UninstallString"}:
            values[name] = str(value)
    return values


def _paths_from_registry_values(values: dict[str, str]) -> list[str]:
    paths: list[str] = []
    install_location = os.path.expandvars(values.get("InstallLocation") or "").strip().strip('"')
    if install_location:
        for exe_name in TENCENT_MEETING_EXECUTABLE_NAMES:
            paths.append(os.path.join(install_location, exe_name))
    for key in ("DisplayIcon", "UninstallString"):
        parsed = _extract_local_exe_path(values.get(key) or "")
        if parsed:
            paths.append(parsed)
    return paths


def _extract_local_exe_path(value: str) -> str | None:
    text = os.path.expandvars((value or "").strip())
    if not text:
        return None
    quoted = re.search(r'"([^"]+\.exe)"', text, re.IGNORECASE)
    if quoted:
        return quoted.group(1)
    match = re.search(r"([A-Za-z]:\\[^,\s]+?\.exe)", text, re.IGNORECASE)
    return match.group(1) if match else None


def _existing_unique_paths(paths: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for path in paths:
        normalized = os.path.normpath(os.path.expandvars(path))
        if not os.path.exists(normalized):
            continue
        key = normalized.lower()
        if key not in seen:
            seen.add(key)
            result.append(normalized)
    return result


def app_not_allowed_error(app_name: str | None) -> dict[str, str]:
    return {
        "code": "APP_NOT_ALLOWED",
        "internal_code": "APP_NOT_ALLOWED",
        "detail": f"app_name={app_name!r} 未在桌面应用白名单中",
        "suggestion": "Phase 5 仅支持 notepad / calc / mspaint / tencent_meeting",
    }


def title_matches_allowed_app(title: str | None, app_name: str | None = None) -> bool:
    title_text = title or ""
    configs = [get_allowed_app(app_name)] if app_name else ALLOWED_APPS.values()
    for config in configs:
        if not config:
            continue
        if any(keyword in title_text for keyword in config["title_keywords"]):
            return True
    return False


def is_password_like(name: str | None, auto_id: str | None, class_name: str | None, uia_is_password: bool = False) -> bool:
    text_for_detection = " ".join([str(name or ""), str(auto_id or ""), str(class_name or "")]).lower()
    looks_like_non_password_code = any(hint.lower() in text_for_detection for hint in NON_PASSWORD_CODE_HINTS)
    return bool(
        uia_is_password
        or (
            not looks_like_non_password_code
            and (
                any(keyword.lower() in text_for_detection for keyword in PASSWORD_KEYWORDS)
                or any(keyword.lower() in (class_name or "").lower() for keyword in PASSWORD_CLASS_HINTS)
            )
        )
    )


def has_sensitive_input_hint(*parts: str | None) -> bool:
    haystack = " ".join(str(part or "") for part in parts).lower()
    return any(hint.lower() in haystack for hint in SENSITIVE_INPUT_HINTS)


def validate_desktop_input_text(text: str, app_name: str | None = None, input_purpose: str | None = None) -> dict[str, str] | None:
    if len(text or "") > 200:
        return {
            "code": "PERMISSION_DENIED",
            "internal_code": "TEXT_TOO_LONG",
            "detail": "桌面输入文本超过 200 字符",
            "suggestion": "请缩短输入文本后重试",
        }
    config = get_allowed_app(app_name)
    if app_name == "tencent_meeting" and input_purpose == "meeting_code":
        if re.fullmatch(r"\d{4,15}", text or ""):
            return None
        return {
            "code": "PERMISSION_DENIED",
            "internal_code": "MEETING_CODE_INPUT_BLOCKED",
            "detail": "腾讯会议会议码输入只允许 4-15 位数字",
            "suggestion": "请用户重新提供会议码",
        }
    if app_name == "tencent_meeting" and input_purpose == "display_name":
        if re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9 .\-()（）]{1,50}", text or ""):
            return None
        return {
            "code": "PERMISSION_DENIED",
            "internal_code": "DISPLAY_NAME_INPUT_BLOCKED",
            "detail": "腾讯会议显示名称包含不支持字符或超过 50 字符",
            "suggestion": "请用户在电脑端手动填写显示名称",
        }
    if app_name and not (config or {}).get("allow_type"):
        return {
            "code": "PERMISSION_DENIED",
            "internal_code": "DESKTOP_TYPE_NOT_ALLOWED",
            "detail": f"app_name={app_name} 不允许自动输入",
            "suggestion": "Phase 5 仅允许在记事本 smoke test 中输入固定测试文本",
        }
    compact = re.sub(r"\s+", "", text or "")
    if re.fullmatch(r"1[3-9]\d{9}", compact) or re.fullmatch(r"\d{15,19}", compact):
        return {
            "code": "PERMISSION_DENIED",
            "internal_code": "SENSITIVE_INPUT_BLOCKED",
            "detail": "疑似手机号、身份证号或银行卡号，已阻断自动输入",
            "suggestion": "敏感信息需要用户人工处理",
        }
    return None
