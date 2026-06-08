from __future__ import annotations

from skills.base import BaseSkill
from skills.context import SkillContext


class UnsupportedTargetSkill(BaseSkill):
    name = "UnsupportedTargetSkill"

    async def run(self, ctx: SkillContext) -> None:
        target = ctx.params.get("target", "unknown")
        planned_phase = ctx.params.get("planned_phase", "后续 Phase")
        detail = self._detail_for_target(target)
        suggestion = self._suggestion_for_target(target, planned_phase)

        await ctx.reporter.send_step_update(
            step_index=1,
            step_name="能力占位",
            status="failed",
            message=f"该目标能力属于 {planned_phase}，Phase 2 仅返回安全占位反馈",
        )

        error = {
            "code": "TARGET_NOT_SUPPORTED_IN_PHASE2",
            "detail": detail,
            "suggestion": suggestion,
        }
        observation = ctx.reporter.build_observation(
            data={"target": target, "planned_phase": planned_phase},
            error=error,
        )
        await ctx.reporter.send_task_complete(
            status="failed",
            message=f"Phase 2 尚未实现该目标能力：{target}",
            final_observation=observation,
            total_steps=1,
        )

    def _detail_for_target(self, target: str) -> str:
        if target == "movie_play":
            return "Phase 2 尚未实现真实浏览器 DOM 自动化和视频播放控制"
        if target == "meeting":
            return "Phase 2 尚未实现真实腾讯会议控制"
        return "Phase 2 尚未实现该目标场景"

    def _suggestion_for_target(self, target: str, planned_phase: str) -> str:
        if target == "movie_play":
            return "请在 Phase 3 / Phase 4 实现 Browser Tools 与 Movie_Play_Skill 后再支持"
        if target == "meeting":
            return "请在 Phase 5 / Phase 6 实现 Desktop Tools 与 Meeting Skills 后再支持"
        return f"请在 {planned_phase} 实现对应 Tool 与 Skill 后再支持"
