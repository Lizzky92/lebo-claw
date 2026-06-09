from __future__ import annotations

import json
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
        if isinstance(value, str) and any(value.startswith(prefix) for prefix in cls.IMAGE_PREFIXES):
            return f"<base64:{len(value)} chars>"
        if isinstance(value, dict):
            return cls.sanitize(value)
        if isinstance(value, list):
            return [cls.sanitize(item) for item in value]
        return value


def log_event(prefix: str, payload: Any) -> None:
    safe_payload = SensitiveDataFilter.sanitize(payload)
    print(f"{prefix}: {json.dumps(safe_payload, ensure_ascii=False)}")
