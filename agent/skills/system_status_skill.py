from __future__ import annotations

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.system_status import system_status_snapshot


class SystemStatusSkill(BaseSkill):
    name = "SystemStatusSkill"

    async def run(self, ctx: SkillContext) -> None:
        result = system_status_snapshot(ctx.agent_core)
        status = "done" if result.status == "success" else "failed"
        await ctx.reporter.send_step_update(
            step_index=1,
            step_name="查看系统状态",
            status=status,
            message=result.message,
        )

        final_status = "success" if result.status == "success" else "failed"
        observation = ctx.reporter.build_observation(
            data=result.data,
            error=result.error,
        )
        await ctx.reporter.send_task_complete(
            status=final_status,
            message=result.message,
            final_observation=observation,
            total_steps=1,
        )
