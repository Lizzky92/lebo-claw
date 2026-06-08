from __future__ import annotations

from skills.dummy_skill import DummySkill
from skills.open_app_skill import OpenAppSkill
from skills.open_url_skill import OpenUrlSkill
from skills.system_status_skill import SystemStatusSkill
from skills.unsupported_target_skill import UnsupportedTargetSkill


SKILL_REGISTRY = {
    "Dummy_Skill": DummySkill(),
    "OpenUrlSkill": OpenUrlSkill(),
    "OpenAppSkill": OpenAppSkill(),
    "SystemStatusSkill": SystemStatusSkill(),
    "UnsupportedTargetSkill": UnsupportedTargetSkill(),
}


def get_skill(skill_name: str):
    return SKILL_REGISTRY.get(skill_name)


def list_skill_names() -> list[str]:
    return list(SKILL_REGISTRY.keys())
