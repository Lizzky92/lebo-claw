from __future__ import annotations

import asyncio

from skills.base import BaseSkill
from skills.context import SkillContext


class DummySkill(BaseSkill):
    name = "Dummy_Skill"

    async def run(self, ctx: SkillContext) -> None:
        await asyncio.sleep(0.5)
        await ctx.reporter.send_step_update(
            step_index=1,
            step_name="模拟步骤",
            status="done",
            message="已收到指令，模拟执行中",
        )

        await asyncio.sleep(0.5)
        observation = ctx.reporter.build_observation(
            data={"skill_name": self.name, "phase": "Phase 2"}
        )
        await ctx.reporter.send_task_complete(
            status="success",
            message="模拟任务已完成",
            final_observation=observation,
            total_steps=1,
        )
