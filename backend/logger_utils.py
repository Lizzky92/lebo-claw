from __future__ import annotations

import copy
import json
import re
from typing import Any


class SensitiveDataFilter:
    IMAGE_PREFIXES = ("data:image/",)
    MASKED_MEETING_CODE_RE = re.compile(r"^<meeting_code:\d+ digits>$")

    @classmethod
    def sanitize(cls, obj: Any) -> Any:
        if isinstance(obj, dict):
            return {key: cls._sanitize_value(key, value) for key, value in obj.items()}
        if isinstance(obj, list):
            return [cls.sanitize(item) for item in obj]
        return obj

    @classmethod
    def _sanitize_value(cls, key: str, value: Any) -> Any:
        key_lower = (key or "").lower()
        if isinstance(value, str) and ("meeting_code" in key_lower or key in {"会议码", "会议号"}):
            if cls.MASKED_MEETING_CODE_RE.fullmatch(value):
                return value
            digits = re.sub(r"\D+", "", value)
            return f"<meeting_code:{len(digits)} digits>" if digits else "<meeting_code>"
        if isinstance(value, str) and any(value.startswith(prefix) for prefix in cls.IMAGE_PREFIXES):
            return f"<base64:{len(value)} chars>"
        if isinstance(value, str):
            value = re.sub(
                r"((?:meeting[_\s-]*code|meeting[_\s-]*id|会议\s*ID|会议码|会议号)\s*(?:是|为)?\s*[=:：]?\s*)([0-9][0-9\s-]{2,30}[0-9])",
                cls._mask_meeting_code_match,
                value,
                flags=re.IGNORECASE,
            )
            value = re.sub(
                r"((?:加入会议|加入腾讯会议|进入腾讯会议|参加腾讯会议)\s*[，,：:\s]*)([0-9][0-9\s-]{2,30}[0-9])",
                cls._mask_meeting_code_match,
                value,
                flags=re.IGNORECASE,
            )
        if isinstance(value, dict):
            return cls.sanitize(value)
        if isinstance(value, list):
            return [cls.sanitize(item) for item in value]
        return value

    @staticmethod
    def _mask_meeting_code_match(match: re.Match[str]) -> str:
        digits = re.sub(r"\D+", "", match.group(2))
        return match.group(1) + f"<meeting_code:{len(digits)} digits>"


def log_event(prefix: str, payload: Any) -> None:
    try:
        payload_for_log = copy.deepcopy(payload)
    except Exception:
        payload_for_log = payload
    safe_payload = SensitiveDataFilter.sanitize(payload_for_log)
    print(f"{prefix}: {json.dumps(safe_payload, ensure_ascii=False)}")
