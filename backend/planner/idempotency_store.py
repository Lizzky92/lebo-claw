from __future__ import annotations

import time
from threading import RLock
from typing import Any


class IdempotencyStore:
    def __init__(self, ttl_seconds: float = 1800) -> None:
        self.ttl_seconds = ttl_seconds
        self._items: dict[str, tuple[float, Any]] = {}
        self._lock = RLock()

    def seen(self, key: str) -> bool:
        with self._lock:
            self._purge_locked()
            return key in self._items

    def get(self, key: str) -> Any | None:
        with self._lock:
            self._purge_locked()
            item = self._items.get(key)
            return item[1] if item else None

    def remember(self, key: str, value: Any = True) -> None:
        with self._lock:
            self._items[key] = (time.time(), value)
            self._purge_locked()

    def _purge_locked(self) -> None:
        now = time.time()
        expired = [key for key, (created_at, _value) in self._items.items() if now - created_at > self.ttl_seconds]
        for key in expired:
            self._items.pop(key, None)
