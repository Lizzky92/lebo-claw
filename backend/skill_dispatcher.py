from __future__ import annotations

import re


def normalize_user_input(user_input: str) -> str:
    text = (user_input or "").strip().lower()
    text = re.sub(r"[\s\u3000]+", "", text)
    text = re.sub(r"[。 ，,\.！!？?：:；;、]", "", text)
    return text


def build_skill_call(task_id: str, user_input: str) -> dict:
    cleaned = normalize_user_input(user_input)
    skill_name = "Dummy_Skill"
    params = {}

    if "百度" in cleaned or "baidu" in cleaned:
        skill_name = "OpenUrlSkill"
        params = {"url": "https://www.baidu.com"}
    elif "必应" in cleaned or "bing" in cleaned:
        skill_name = "OpenUrlSkill"
        params = {"url": "https://www.bing.com"}
    elif "记事本" in cleaned or "notepad" in cleaned:
        skill_name = "OpenAppSkill"
        params = {"app_name": "notepad"}
    elif "计算器" in cleaned or "calc" in cleaned or "calculator" in cleaned:
        skill_name = "OpenAppSkill"
        params = {"app_name": "calc"}
    elif "画图" in cleaned or "paint" in cleaned or "mspaint" in cleaned:
        skill_name = "OpenAppSkill"
        params = {"app_name": "mspaint"}
    elif "电脑状态" in cleaned or "系统状态" in cleaned or "查看状态" in cleaned:
        skill_name = "SystemStatusSkill"
        params = {}
    elif "热门电影" in cleaned or "播放视频" in cleaned or "搜索电影" in cleaned:
        skill_name = "UnsupportedTargetSkill"
        params = {"target": "movie_play", "planned_phase": "Phase 3 / Phase 4"}
    elif "腾讯会议" in cleaned or "加入会议" in cleaned or "创建会议" in cleaned or "会议码" in cleaned:
        skill_name = "UnsupportedTargetSkill"
        params = {"target": "meeting", "planned_phase": "Phase 5 / Phase 6"}

    return {
        "type": "skill_call",
        "task_id": task_id,
        "skill_name": skill_name,
        "params": params,
        "observation_level": "light",
        "timeout_ms": 60000,
    }
