from __future__ import annotations

import asyncio
import platform
import socket
import time
from typing import Any

from skill_registry import get_skill, list_skill_names
from skills.context import EventReporter, SkillContext


class AgentCore:
    """Minimal stateless Agent Core for Phase 2 skill execution."""

    def __init__(self, agent_id: str = "win-agent-001") -> None:
        self.agent_id = agent_id
        self.hostname = socket.gethostname()
        self.os_version = platform.platform()
        self.agent_version = "1.2.2"
        self.status = "idle"
        self.current_task_id: str | None = None
        self.capabilities = {
            "skills": list_skill_names(),
            "tools": [
                "system_open_url",
                "app_open",
                "system_status_snapshot",
                "browser_open",
                "browser_snapshot",
                "browser_click_ref",
                "browser_type_ref",
                "browser_press_key",
                "browser_verify_page_loaded",
                "browser_verify_url_contains",
                "browser_verify_title_exists",
            ],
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

    def reserve_task(self, task_id: str) -> bool:
        if self.status == "executing" and self.current_task_id is not None:
            return False
        self.status = "executing"
        self.current_task_id = task_id
        return True

    def release_task(self, task_id: str) -> None:
        if self.current_task_id == task_id:
            self.status = "idle"
            self.current_task_id = None

    async def reject_busy(self, message: dict[str, Any], websocket_client: Any) -> None:
        task_id = message.get("task_id") or ""
        skill_name = message.get("skill_name") or "UnknownSkill"
        start_time_perf = time.perf_counter()
        reporter = EventReporter(
            websocket_client=websocket_client,
            task_id=task_id,
            skill_name=skill_name,
            start_time_perf=start_time_perf,
        )
        error = {
            "code": "AGENT_BUSY",
            "detail": "Agent 当前已有任务正在执行",
            "suggestion": "请等待当前任务完成后再发起新任务",
        }
        observation = reporter.build_observation(
            data={"current_task_id": self.current_task_id},
            error=error,
        )
        await reporter.send_task_complete(
            status="failed",
            message="Windows Agent 正在执行其他任务，请稍后再试",
            final_observation=observation,
            total_steps=0,
        )

    async def execute_reserved_skill_call(
        self, message: dict[str, Any], websocket_client: Any, start_time_perf: float
    ) -> None:
        skill_name = message.get("skill_name") or ""
        task_id = message.get("task_id")
        params = message.get("params") or {}

        if not task_id:
            print(f"[agent] ignored skill_call without task_id: {message}")
            return

        print(f"[agent] received skill_call task_id={task_id} skill_name={skill_name}")
        reporter = EventReporter(
            websocket_client=websocket_client,
            task_id=task_id,
            skill_name=skill_name,
            start_time_perf=start_time_perf,
        )
        ctx = SkillContext(
            task_id=task_id,
            skill_name=skill_name,
            params=params,
            reporter=reporter,
            agent_core=self,
            start_time_perf=start_time_perf,
        )

        try:
            skill = get_skill(skill_name)
            if skill is None:
                error = {
                    "code": "SKILL_NOT_FOUND",
                    "detail": f"未知 Skill: {skill_name}",
                    "suggestion": "请检查后端 skill_dispatcher.py 是否下发了 Phase 2 支持的 skill_name",
                }
                observation = reporter.build_observation(error=error)
                await reporter.send_task_complete(
                    status="failed",
                    message="未知 Skill，无法执行任务",
                    final_observation=observation,
                    total_steps=0,
                )
                return

            await skill.run(ctx)
            print(f"[agent] sent task_complete task_id={task_id}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            error = {
                "code": "SKILL_EXECUTION_ERROR",
                "detail": repr(exc),
                "suggestion": "请查看 Agent 日志并检查 Skill 实现",
            }
            observation = reporter.build_observation(error=error)
            await reporter.send_task_complete(
                status="failed",
                message="Skill 执行异常",
                final_observation=observation,
                total_steps=0,
            )
        finally:
            self.release_task(task_id)
