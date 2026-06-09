from __future__ import annotations

import time
from math import ceil
from dataclasses import dataclass
from typing import Any


@dataclass
class SkillContext:
    task_id: str
    skill_name: str
    params: dict[str, Any]
    reporter: "EventReporter"
    agent_core: Any
    start_time_perf: float


class EventReporter:
    def __init__(
        self,
        websocket_client,
        task_id: str,
        skill_name: str,
        start_time_perf: float,
    ) -> None:
        self.websocket_client = websocket_client
        self.task_id = task_id
        self.skill_name = skill_name
        self.start_time_perf = start_time_perf
        self.logical_step_indices: set[int] = set()
        self.step_events_count = 0

    async def send_step_update(
        self,
        step_index: int,
        step_name: str,
        status: str,
        message: str,
        progress: dict[str, Any] | None = None,
        screenshot_thumbnail: str | None = None,
        screenshot_unavailable_reason: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        self.logical_step_indices.add(step_index)
        self.step_events_count += 1
        payload = {
            "type": "step_update",
            "task_id": self.task_id,
            "skill_name": self.skill_name,
            "step_index": step_index,
            "step_name": step_name,
            "status": status,
            "message": message,
            "screenshot_thumbnail": screenshot_thumbnail,
            "progress": progress
            or {
                "current_step": step_index,
                "estimated_total_steps": 1,
                "percentage": 100,
            },
            "timestamp": int(time.time() * 1000),
        }
        if screenshot_unavailable_reason:
            payload["screenshot_unavailable_reason"] = screenshot_unavailable_reason
        if detail is not None:
            payload["detail"] = detail
        await self.websocket_client.send_json(payload)

    def build_observation(
        self,
        data: dict[str, Any] | None = None,
        error: dict[str, str] | None = None,
        screenshot_thumbnail: str | None = None,
        screenshot_unavailable_reason: str | None = None,
    ) -> dict[str, Any]:
        observation = {
            "level": "light",
            "screenshot_thumbnail": screenshot_thumbnail,
            "active_window_title": None,
            "data": data or {},
            "error": error,
            "timestamp": int(time.time() * 1000),
        }
        if screenshot_unavailable_reason:
            observation["screenshot_unavailable_reason"] = screenshot_unavailable_reason
        return observation

    def get_total_duration_ms(self) -> int:
        return ceil((time.perf_counter() - self.start_time_perf) * 1000)

    async def send_task_complete(
        self,
        status: str,
        message: str,
        final_observation: dict[str, Any] | None = None,
        total_steps: int = 1,
    ) -> None:
        payload = {
            "type": "task_complete",
            "task_id": self.task_id,
            "skill_name": self.skill_name,
            "status": status,
            "message": message,
            "final_observation": final_observation or self.build_observation(),
            "total_steps": len(self.logical_step_indices) if self.logical_step_indices else total_steps,
            "step_events_count": self.step_events_count,
            "total_duration_ms": self.get_total_duration_ms(),
        }
        await self.websocket_client.send_json(payload)
