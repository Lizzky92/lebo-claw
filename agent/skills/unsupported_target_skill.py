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
            message=f"该目标能力属于 {planned_phase}，当前阶段仅返回安全占位反馈",
        )

        error = {
            "code": "TARGET_NOT_SUPPORTED",
            "detail": detail,
            "suggestion": suggestion,
        }
        observation = ctx.reporter.build_observation(
            data={"target": target, "planned_phase": planned_phase},
            error=error,
        )
        await ctx.reporter.send_task_complete(
            status="failed",
            message=f"当前阶段尚未实现该目标能力：{target}",
            final_observation=observation,
            total_steps=1,
        )

    def _detail_for_target(self, target: str) -> str:
        if target == "movie_play":
            return "当前阶段已支持 Movie_Play_Skill；请使用电影播放类指令触发"
        if target == "meeting":
            return "当前 Phase 6 支持加入腾讯会议和快速创建会议；其他会议操作尚未实现"
        if target == "meeting_schedule":
            return "Phase 6 不实现预约/预定腾讯会议，也不填写会议主题"
        return "当前阶段尚未实现该目标场景"

    def _suggestion_for_target(self, target: str, planned_phase: str) -> str:
        if target == "movie_play":
            return "请尝试“搜索一部热门电影并播放相关视频”"
        if target == "meeting":
            return "当前 Phase 6 可尝试“加入腾讯会议，会议码1234”“创建一个腾讯会议”或“打开腾讯会议”；预约/预定和其他会议操作将在后续阶段支持"
        if target == "meeting_schedule":
            return "预约腾讯会议将在 Phase 7 实现；当前 Phase 6 仅支持加入会议和快速创建会议"
        return f"请在 {planned_phase} 实现对应 Tool 与 Skill 后再支持"
