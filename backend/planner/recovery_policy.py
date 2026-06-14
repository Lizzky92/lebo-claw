from __future__ import annotations


MAX_AUTO_RECOVERY_BY_ERROR = {
    "CEF_LIKE_SURFACE_DETECTED": 1,
    "WINDOW_HANDLE_INVALID": 1,
    "DESKTOP_LIST_WINDOWS_TIMEOUT": 1,
    "ELEMENT_NOT_FOUND": 1,
    "ELEMENT_NOT_INTERACTABLE": 1,
    "TIMEOUT": 1,
}


def can_auto_recover(error_code: str | None, retry_count: int) -> bool:
    if not error_code:
        return False
    return retry_count < MAX_AUTO_RECOVERY_BY_ERROR.get(error_code, 0)
