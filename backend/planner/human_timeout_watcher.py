from __future__ import annotations

import time
from typing import Iterable

from task_state import TaskState


DEFAULT_HUMAN_CONFIRMATION_TIMEOUT_MS = 300000


def timed_out_waiting_human(tasks: Iterable[dict]) -> list[dict]:
    now = time.time()
    expired = []
    for task in tasks:
        if task.get("status") != TaskState.WAITING_HUMAN_CONFIRMATION.value:
            continue
        deadline = task.get("human_confirmation_deadline_at")
        if isinstance(deadline, (int, float)) and now > float(deadline):
            expired.append(task)
    return expired
