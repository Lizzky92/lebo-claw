from __future__ import annotations

import re


MEETING_CODE_TOO_SHORT = "MEETING_CODE_TOO_SHORT"
MEETING_CODE_TOO_LONG = "MEETING_CODE_TOO_LONG"


def extract_meeting_code(text: str) -> str | None:
    """Extract a Tencent Meeting code as pure digits without guessing missing values."""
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

    stripped = raw.strip()
    if re.fullmatch(r"[0-9][0-9\s\-]{2,30}[0-9]", stripped):
        digits = re.sub(r"\D+", "", stripped)
        return digits or None
    return None


def validate_meeting_code(code: str | None) -> tuple[bool, str | None]:
    digits = (code or "").strip()
    if not re.fullmatch(r"\d+", digits):
        return False, None
    if len(digits) < 4 or len(digits) > 15:
        return False, None
    if len(digits) <= 5:
        return True, MEETING_CODE_TOO_SHORT
    if len(digits) >= 13:
        return True, MEETING_CODE_TOO_LONG
    return True, None


def mask_meeting_code(code: str | None) -> str:
    digits = re.sub(r"\D+", "", code or "")
    return f"<meeting_code:{len(digits)} digits>" if digits else ""
