from __future__ import annotations

import json
import re
from typing import Any


class SensitiveDataFilter:
    IMAGE_PREFIXES = ("data:image/",)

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
            digits = re.sub(r"\D+", "", value)
            return f"<meeting_code:{len(digits)} digits>" if digits else "<meeting_code>"
        if isinstance(value, str) and any(value.startswith(prefix) for prefix in cls.IMAGE_PREFIXES):
            return f"<base64:{len(value)} chars>"
        if isinstance(value, str):
            value = re.sub(
                r"((?:meeting[_\s-]*code|meeting[_\s-]*id|会议码|会议号)\s*[=:：]?\s*)([0-9][0-9\s-]{2,30}[0-9])",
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
    safe_payload = SensitiveDataFilter.sanitize(payload)
    print(f"{prefix}: {json.dumps(safe_payload, ensure_ascii=False)}")
