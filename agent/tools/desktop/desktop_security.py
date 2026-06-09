from __future__ import annotations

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
        "exe_candidates": ["wemeetapp.exe", "TencentMeeting.exe", "wemeet.exe"],
        "title_keywords": ["腾讯会议", "Tencent Meeting", "VooV Meeting"],
        "allow_type": False,
        "allow_click": False,
        "probe_only": True,
    },
}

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


def validate_desktop_input_text(text: str, app_name: str | None = None) -> dict[str, str] | None:
    if len(text or "") > 200:
        return {
            "code": "PERMISSION_DENIED",
            "internal_code": "TEXT_TOO_LONG",
            "detail": "桌面输入文本超过 200 字符",
            "suggestion": "请缩短输入文本后重试",
        }
    if app_name and not (get_allowed_app(app_name) or {}).get("allow_type"):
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
