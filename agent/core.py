from __future__ import annotations

import asyncio
import platform
import socket
import time
from typing import Any, Awaitable, Callable


SendJson = Callable[[dict[str, Any]], Awaitable[None]]


class AgentCore:
    """Minimal stateless Phase 1 Agent Core."""

    def __init__(self, agent_id: str = "win-agent-001") -> None:
        self.agent_id = agent_id
        self.hostname = socket.gethostname()
        self.os_version = platform.platform()
        self.agent_version = "1.2.2"
        self.status = "idle"
        self.current_task_id: str | None = None
        self.capabilities = {
            "skills": [],
            "tools": [],
            "max_steps_per_task": 20,
        }

    def build_register_message(self) -> dict[str, Any]:
        return {
            "type": "register",
            "agent_id": self.agent_id,
            "hostname": self.hostname,
            "os_version": self.os_version,
            "agent_version": self.agent_version,
            "capabilities": self.capabilities,
        }

    def build_heartbeat_message(self) -> dict[str, Any]:
        return {
            "type": "heartbeat",
            "agent_id": self.agent_id,
            "status": self.status,
            "active_window_title": "",
            "current_task_id": self.current_task_id,
            "timestamp": int(time.time()),
        }

    async def handle_skill_call(self, message: dict[str, Any], send_json: SendJson) -> None:
        skill_name = message.get("skill_name")
        task_id = message.get("task_id")

        if skill_name != "Dummy_Skill" or not task_id:
            print(f"[agent] ignored unsupported skill_call: {message}")
            return

        start_ms = int(time.time() * 1000)
        self.status = "executing"
        self.current_task_id = task_id
        print(f"[agent] received skill_call task_id={task_id} skill_name={skill_name}")

        try:
            await asyncio.sleep(0.5)
            await send_json(
                {
                    "type": "step_update",
                    "task_id": task_id,
                    "skill_name": "Dummy_Skill",
                    "step_index": 1,
                    "step_name": "模拟步骤",
                    "status": "done",
                    "message": "已收到指令，模拟执行中",
                    "screenshot_thumbnail": None,
                    "progress": {
                        "current_step": 1,
                        "estimated_total_steps": 1,
                        "percentage": 100,
                    },
                    "timestamp": int(time.time() * 1000),
                }
            )
            print(f"[agent] sent step_update task_id={task_id}")

            await asyncio.sleep(0.5)
            await send_json(
                {
                    "type": "task_complete",
                    "task_id": task_id,
                    "skill_name": "Dummy_Skill",
                    "status": "success",
                    "message": "模拟任务已完成",
                    "final_observation": {
                        "screenshot_thumbnail": None,
                        "active_window_title": "",
                    },
                    "total_steps": 1,
                    "total_duration_ms": int(time.time() * 1000) - start_ms,
                }
            )
            print(f"[agent] sent task_complete task_id={task_id}")
        finally:
            self.status = "idle"
            self.current_task_id = None
