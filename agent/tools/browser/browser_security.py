from __future__ import annotations

from urllib.parse import urlparse


ALLOWED_DOMAINS = {
    "www.bilibili.com",
    "bilibili.com",
    "search.bilibili.com",
    "m.bilibili.com",
    "www.baidu.com",
    "baidu.com",
}

ALLOWED_KEYS = {
    "Enter",
    "Tab",
    "Escape",
    "Backspace",
    "ArrowUp",
    "ArrowDown",
    "ArrowLeft",
    "ArrowRight",
}

MAX_INPUT_TEXT_LENGTH = 200


def error_payload(code: str, detail: str, suggestion: str) -> dict[str, str]:
    return {"code": code, "detail": detail, "suggestion": suggestion}


def validate_url(url: str) -> dict[str, str] | None:
    if not url:
        return error_payload(
            "URL_MISSING",
            "params.url 为空",
            "请在 skill_call.params.url 中提供 http/https URL",
        )

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return error_payload(
            "URL_INVALID",
            f"url={url}",
            "Phase 3 仅允许 http 或 https URL",
        )

    if not is_allowed_url(url):
        return error_payload(
            "DOMAIN_NOT_ALLOWED",
            f"url={url} 不在浏览器域名白名单内",
            "请使用 bilibili.com 或 baidu.com 白名单域名",
        )

    return None


def is_allowed_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme not in {"http", "https"} or not host:
        return False
    return any(host == domain or host.endswith(f".{domain}") for domain in ALLOWED_DOMAINS)


def current_url_error(url: str) -> dict[str, str] | None:
    if is_allowed_url(url):
        return None
    return error_payload(
        "DOMAIN_NOT_ALLOWED",
        f"current_url={url} 不在浏览器域名白名单内",
        "请重新调用 browser_open 打开白名单 URL 后再继续操作",
    )


def validate_key(key: str) -> dict[str, str] | None:
    if key not in ALLOWED_KEYS:
        return error_payload(
            "KEY_NOT_ALLOWED",
            f"key={key} 不在按键白名单内",
            "Phase 3 仅允许 Enter、Tab、Escape、Backspace 和方向键",
        )
    return None


def validate_input_text(text: str) -> dict[str, str] | None:
    if len(text or "") > MAX_INPUT_TEXT_LENGTH:
        return error_payload(
            "TEXT_TOO_LONG",
            f"text length={len(text or '')}",
            f"请输入不超过 {MAX_INPUT_TEXT_LENGTH} 个字符的文本",
        )
    return None
