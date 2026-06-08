from __future__ import annotations

import re


def normalize_user_input(user_input: str) -> str:
    text = (user_input or "").strip().lower()
    text = re.sub(r"[\s\u3000]+", "", text)
    text = re.sub(r"[。 ，,\.！!？?：:；;、]", "", text)
    return text


def build_skill_call(task_id: str, user_input: str) -> dict:
    cleaned = normalize_user_input(user_input)
    explicit_url = extract_http_url(user_input)
    skill_name = "Dummy_Skill"
    params = {}

    if _contains_meeting_intent(cleaned):
        skill_name = "UnsupportedTargetSkill"
        params = {"target": "meeting", "planned_phase": "Phase 6"}
    elif explicit_url:
        skill_name = "BrowserOpenSkill"
        params = {"url": explicit_url}
    elif "打开哔哩哔哩" in cleaned or "打开b站" in cleaned or "打开bilibili" in cleaned:
        skill_name = "BrowserOpenSkill"
        params = {"url": "https://www.bilibili.com"}
    elif "测试浏览器搜索" in cleaned or "测试b站搜索" in cleaned or "浏览器smoketest" in cleaned:
        skill_name = "BrowserSmokeTestSkill"
        params = {"url": "https://www.bilibili.com", "keyword": "热门电影预告片"}
    elif "百度" in cleaned or "baidu" in cleaned:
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
    elif _contains_movie_play_intent(cleaned):
        skill_name = "Movie_Play_Skill"
        params = {
            "keyword": extract_movie_keyword(user_input) or "热门电影预告片",
            "site": "bilibili",
            "max_result_index": 1,
        }

    return {
        "type": "skill_call",
        "task_id": task_id,
        "skill_name": skill_name,
        "params": params,
        "observation_level": "light",
        "timeout_ms": 90000 if skill_name == "Movie_Play_Skill" else 60000,
    }


def extract_http_url(user_input: str) -> str | None:
    match = re.search(r"https?://[^\s，。！？；、]+", user_input or "", re.IGNORECASE)
    if not match:
        return None
    return match.group(0).rstrip(".,;:!?，。！？；、")


def extract_movie_keyword(user_input: str) -> str | None:
    text = (user_input or "").strip()
    quoted = re.search(r"[《「\"]([^《》「」\"]{1,40})[》」\"]", text)
    if quoted:
        return f"{quoted.group(1).strip()} 预告片"
    return None


def _contains_meeting_intent(cleaned: str) -> bool:
    return any(token in cleaned for token in ("腾讯会议", "加入会议", "创建会议", "会议码"))


def _contains_movie_play_intent(cleaned: str) -> bool:
    content_hit = any(token in cleaned for token in ("电影", "预告片", "视频", "b站视频", "相关视频", "哔哩哔哩视频"))
    action_hit = any(token in cleaned for token in ("搜索", "播放", "找", "打开", "看"))
    return content_hit and action_hit
