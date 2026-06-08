from __future__ import annotations

from abc import ABC, abstractmethod

from skills.context import SkillContext


class BaseSkill(ABC):
    name: str

    @abstractmethod
    async def run(self, ctx: SkillContext) -> None:
        raise NotImplementedError
