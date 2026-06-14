from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock
from typing import Any

from logger_utils import SensitiveDataFilter


@dataclass
class EventEnvelope:
    type: str
    event_id: str
    task_id: str | None
    session_id: str
    sequence: int
    created_at: float
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "event_id": self.event_id,
            "task_id": self.task_id,
            "session_id": self.session_id,
            "sequence": self.sequence,
            "created_at": self.created_at,
            "payload": self.payload,
        }


class ProtocolError(ValueError):
    pass


class TaskEventStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parent.parent / "task_events.jsonl"
        self._lock = RLock()
        self._sequence_by_session: dict[str, int] = {}
        self._seen_event_ids: set[str] = set()

    def next_envelope(
        self,
        event_type: str,
        *,
        task_id: str | None,
        session_id: str = "default-session",
        payload: dict[str, Any] | None = None,
    ) -> EventEnvelope:
        with self._lock:
            self._sequence_by_session[session_id] = self._sequence_by_session.get(session_id, 0) + 1
            return EventEnvelope(
                type=event_type,
                event_id=f"evt-{uuid.uuid4().hex[:12]}",
                task_id=task_id,
                session_id=session_id,
                sequence=self._sequence_by_session[session_id],
                created_at=time.time(),
                payload=payload or {},
            )

    def validate_task_id_boundary(self, event_type: str, task_id: str | None, *, task_created: bool) -> None:
        if task_created and not task_id:
            raise ProtocolError(f"{event_type} requires task_id after TASK_CREATED")

    def append(self, event: dict[str, Any]) -> bool:
        event_id = event.get("event_id")
        if event_id:
            with self._lock:
                if event_id in self._seen_event_ids:
                    return False
                self._seen_event_ids.add(str(event_id))

        safe_event = SensitiveDataFilter.sanitize(event)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(safe_event, ensure_ascii=False) + "\n")
        return True


task_event_store = TaskEventStore()
