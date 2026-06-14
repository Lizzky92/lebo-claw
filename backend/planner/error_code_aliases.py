from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


ERROR_CODE_ALIASES = {
    "PERMISSION_DENIED": "PERMISSION_REQUIRED",
    "PERMISSION_REQUIRED": "PERMISSION_REQUIRED",
    "URL_SCHEME_FAILED": "URL_SCHEME_NOT_EFFECTIVE",
    "URL_SCHEME_NOT_VERIFIED": "URL_SCHEME_NOT_EFFECTIVE",
    "URL_SCHEME_NOT_REGISTERED": "URL_SCHEME_NOT_EFFECTIVE",
    "URL_SCHEME_INVALID_MEETING_CODE": "INVALID_MEETING_CODE",
    "MANUAL_COMPLETION_REQUIRED": "HUMAN_CONFIRMATION_REQUIRED",
    "NEED_HUMAN": "HUMAN_CONFIRMATION_REQUIRED",
    "MAX_STEPS_EXCEEDED": "CIRCUIT_BREAKER",
    "TASK_TIMEOUT": "TIMEOUT",
    "MEETING_CODE_INPUT_NOT_FOUND": "ELEMENT_NOT_FOUND",
    "CREATE_BUTTON_NOT_FOUND": "ELEMENT_NOT_FOUND",
    "JOIN_BUTTON_NOT_FOUND": "ELEMENT_NOT_FOUND",
}


CANONICAL_ERROR_CODES = {
    "HUMAN_CONFIRMATION_REQUIRED",
    "LOGIN_REQUIRED",
    "PERMISSION_REQUIRED",
    "CEF_LIKE_SURFACE_DETECTED",
    "URL_SCHEME_NOT_EFFECTIVE",
    "WINDOW_HANDLE_INVALID",
    "DESKTOP_LIST_WINDOWS_TIMEOUT",
    "ELEMENT_NOT_FOUND",
    "ELEMENT_NOT_INTERACTABLE",
    "INVALID_MEETING_CODE",
    "MISSING_MEETING_CODE",
    "MEETING_PASSWORD_REQUIRED",
    "DISPLAY_NAME_INPUT_REQUIRED",
    "PRE_MEETING_SETTING_UNRESOLVED",
    "NO_SEARCH_RESULT",
    "CIRCUIT_BREAKER",
    "CONNECTION_LOST",
    "APP_NOT_FOUND",
    "APP_NOT_ALLOWED",
    "DOMAIN_NOT_ALLOWED",
    "UNKNOWN_MEETING_STATE",
    "TIMEOUT",
    "PROTOCOL_ERROR",
}


def normalize_error_code(code: str | None) -> str | None:
    if not code:
        return None
    normalized = str(code).strip().upper()
    return ERROR_CODE_ALIASES.get(normalized, normalized)


@dataclass
class ErrorEnvelope:
    original_error_code: str | None
    canonical_error_code: str | None
    message: str
    detail: str | None = None
    suggestion: str | None = None
    data: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_error(cls, error: dict[str, Any] | None, message: str | None = None) -> "ErrorEnvelope":
        payload = error or {}
        original = payload.get("code") or payload.get("internal_code")
        canonical = normalize_error_code(original)
        return cls(
            original_error_code=original,
            canonical_error_code=canonical,
            message=message or payload.get("message") or payload.get("detail") or canonical or "UNKNOWN_ERROR",
            detail=payload.get("detail"),
            suggestion=payload.get("suggestion"),
            data={key: value for key, value in payload.items() if key not in {"code", "message", "detail", "suggestion"}},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_error_code": self.original_error_code,
            "canonical_error_code": self.canonical_error_code,
            "message": self.message,
            "detail": self.detail,
            "suggestion": self.suggestion,
            "data": self.data,
        }
