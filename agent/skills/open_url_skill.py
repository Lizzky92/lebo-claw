from __future__ import annotations

from skills.base import BaseSkill
from skills.context import SkillContext
from tools.system_url import system_open_url


class OpenUrlSkill(BaseSkill):
    name = "OpenUrlSkill"

    async def run(self, ctx: SkillContext) -> None:
        result = system_open_url(ctx.params.get("url", ""))
        status = "done" if result.status == "success" else "failed"
        await ctx.reporter.send_step_update(
            step_index=1,
            step_name="打开网页",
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
            message="网页打开任务已发起" if final_status == "success" else result.message,
            final_observation=observation,
            total_steps=1,
        )
