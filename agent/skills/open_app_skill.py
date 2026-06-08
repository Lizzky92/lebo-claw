from __future__ import annotations

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.apps import app_open


class OpenAppSkill(BaseSkill):
    name = "OpenAppSkill"

    async def run(self, ctx: SkillContext) -> None:
        result = app_open(ctx.params.get("app_name", ""))
        status = "done" if result.status == "success" else "failed"
        await ctx.reporter.send_step_update(
            step_index=1,
            step_name="打开应用",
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
            message="应用打开任务已发起" if final_status == "success" else result.message,
            final_observation=observation,
            total_steps=1,
        )
