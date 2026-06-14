from __future__ import annotations

import re

from intent_parser import extract_meeting_code, mask_meeting_code, validate_meeting_code
from logger_utils import SensitiveDataFilter


DEFAULT_MOVIE_KEYWORD = "热门电影预告片"
MOVIE_CONTENT_WORDS = (
    "教程",
    "电影",
    "预告片",
    "mv",
    "评测",
    "解说",
    "决赛",
    "比赛",
    "发布会",
    "课程",
    "演讲",
    "demo",
    "实战",
    "世界杯",
)
MOVIE_PLAY_VERBS = ("播放", "观看", "看一下", "给我放", "放")
MOVIE_SEARCH_VERBS = ("搜索", "搜一下", "搜", "找一下", "找", "打开")
MEETING_WORDS = ("腾讯会议", "会议")
MEETING_BUSINESS_KEYWORDS = (
    "加入",
    "会议码",
    "输入会议码",
    "会议号",
    "进入会议",
    "参加会议",
    "创建",
    "开一个",
    "开个",
    "快速会议",
    "发起",
    "预约",
    "预定",
    "会议主题",
    "填写主题",
    "开会",
    "马上开会",
)
MEETING_JOIN_KEYWORDS = (
    "加入",
    "入会",
    "会议码",
    "输入会议码",
    "会议号",
    "进入会议",
    "参加会议",
    "meetingid",
    "meetingcode",
)
MEETING_CREATE_KEYWORDS = (
    "创建",
    "创建会议",
    "创建腾讯会议",
    "开一个",
    "开个",
    "快速会议",
    "快速腾讯会议",
    "发起",
    "发起会议",
    "发起腾讯会议",
    "发起快速会议",
    "马上开会",
    "开会",
)
MEETING_SCHEDULE_KEYWORDS = (
    "预约",
    "预定",
    "安排",
    "主题",
    "会议主题",
    "填写主题",
    "日程",
    "明天",
    "后天",
    "上午",
    "下午",
    "晚上",
    "schedule",
)
PROBE_MEETING_KEYWORDS = (
    "搜索",
    "查找",
    "探测",
    "识别",
    "查看控件",
    "检测",
    "检查控件",
    "查看腾讯会议控件",
    "检查腾讯会议控件",
    "查看腾讯会议窗口",
    "扫描腾讯会议窗口",
    "窗口探测",
    "控件探测",
)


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

    if "测试桌面" in cleaned or "桌面自动化" in cleaned or "测试桌面控件" in cleaned or "desktopsmoke" in cleaned:
        skill_name = "DesktopSmokeTestSkill"
        params = {"app_name": "notepad", "text": "LEBO CLAW desktop smoke test"}
    elif _contains_meeting_join_intent(cleaned, user_input):
        meeting_code = extract_meeting_code(user_input)
        is_valid, warning = validate_meeting_code(meeting_code)
        skill_name = "Meeting_Join_Skill"
        params = {
            "meeting_code": meeting_code,
            "display_name": None,
            "warning": warning if is_valid else None,
        }
    elif _contains_meeting_schedule_intent(cleaned):
        skill_name = "UnsupportedTargetSkill"
        params = {"target": "meeting_schedule", "planned_phase": "Phase 7"}
    elif _contains_meeting_create_intent(cleaned):
        skill_name = "Meeting_Create_Quick_Skill"
        params = {"display_name": None}
    elif _contains_meeting_probe_intent(cleaned):
        skill_name = "TencentMeetingProbeSkill"
        params = {"app_name": "tencent_meeting"}
    elif _contains_meeting_intent(cleaned):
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
    elif "识别记事本" in cleaned or "打开记事本" in cleaned or "notepad" in cleaned:
        skill_name = "DesktopOpenAppSkill"
        params = {"app_name": "notepad"}
    elif "识别计算器" in cleaned or "打开计算器" in cleaned or "calc" in cleaned or "calculator" in cleaned:
        skill_name = "DesktopOpenAppSkill"
        params = {"app_name": "calc"}
    elif "识别画图" in cleaned or "打开画图" in cleaned or "paint" in cleaned or "mspaint" in cleaned:
        skill_name = "DesktopOpenAppSkill"
        params = {"app_name": "mspaint"}
    elif "电脑状态" in cleaned or "系统状态" in cleaned or "查看状态" in cleaned:
        skill_name = "SystemStatusSkill"
        params = {}
    elif _contains_movie_play_intent(cleaned):
        skill_name = "Movie_Play_Skill"
        params = {
            "keyword": extract_movie_keyword(user_input) or DEFAULT_MOVIE_KEYWORD,
            "site": "bilibili",
            "max_result_index": 1,
        }

    extracted_keyword = params.get("keyword") if skill_name == "Movie_Play_Skill" else None
    safe_params = SensitiveDataFilter.sanitize(params)
    safe_user_text = SensitiveDataFilter.sanitize({"raw_user_text": user_input})["raw_user_text"]
    if skill_name == "Meeting_Join_Skill" and params.get("meeting_code"):
        safe_params = {**safe_params, "meeting_code": mask_meeting_code(params.get("meeting_code"))}
    print(
        "[dispatcher] "
        f"raw_user_text={safe_user_text!r} "
        f"detected_intent={skill_name} "
        f"extracted_keyword={extracted_keyword!r} "
        f"final_params={safe_params!r}"
    )

    return {
        "type": "skill_call",
        "task_id": task_id,
        "skill_name": skill_name,
        "params": params,
        "observation_level": "full" if skill_name in {"DesktopOpenAppSkill", "DesktopSmokeTestSkill", "TencentMeetingProbeSkill", "Meeting_Join_Skill", "Meeting_Create_Quick_Skill"} else "light",
        "timeout_ms": 360000 if skill_name in {"Meeting_Join_Skill", "Meeting_Create_Quick_Skill"} else (25000 if skill_name == "TencentMeetingProbeSkill" else (90000 if skill_name in {"Movie_Play_Skill", "DesktopSmokeTestSkill"} else 60000)),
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
        return _normalize_movie_keyword(f"{quoted.group(1).strip()} 预告片")

    candidate = _strip_movie_request_words(text)
    keyword = _normalize_movie_keyword(candidate)
    if not keyword or keyword == _normalize_movie_keyword(text):
        return None
    if _is_generic_movie_keyword(keyword):
        return None
    return keyword


def _strip_movie_request_words(text: str) -> str:
    candidate = re.sub(r"https?://[^\s，。！？；、]+", " ", text or "", flags=re.IGNORECASE)
    candidate = candidate.strip(" \t\r\n。 ，,.！!？?：:；;、")

    prefix_pattern = (
        r"^(?:"
        r"请|麻烦|帮我|给我|替我|我想|想|我要|"
        r"打开|播放|观看|搜索|搜一下|搜|查找|找一下|找|看一下|看看|看|放"
        r")+"
    )
    candidate = re.sub(prefix_pattern, "", candidate, flags=re.IGNORECASE).strip()

    suffix_patterns = (
        r"(?:并播放|然后播放|播放一下|观看一下|给我看看|给我看|看看|一下|了)$",
        r"(?:相关视频|视频)$",
    )
    changed = True
    while changed:
        changed = False
        for pattern in suffix_patterns:
            next_candidate = re.sub(pattern, "", candidate, flags=re.IGNORECASE).strip()
            if next_candidate != candidate:
                candidate = next_candidate
                changed = True

    candidate = re.sub(r"(?:在|去)?(?:b站|哔哩哔哩|bilibili)(?:上)?", " ", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"(?:并播放|给我放|搜索|搜一下|搜|查找|找一下|找|播放|观看|看一下|打开|放)", " ", candidate, flags=re.IGNORECASE)
    candidate = re.sub(r"(?<![A-Za-z])的(?![A-Za-z])", " ", candidate)
    return candidate


def _normalize_movie_keyword(keyword: str) -> str | None:
    cleaned = (keyword or "").strip()
    if not cleaned:
        return None

    cleaned = re.sub(r"[《》「」\"'“”‘’]", " ", cleaned)
    cleaned = re.sub(r"[，,。！!？?：:；;、/|]+", " ", cleaned)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])预告片", r"\1 预告片", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])评测", r"\1 评测", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])教程", r"\1 教程", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])电影", r"\1 电影", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])决赛", r"\1 决赛", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])比赛", r"\1 比赛", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])发布会", r"\1 发布会", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])课程", r"\1 课程", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])演讲", r"\1 演讲", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])实战", r"\1 实战", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"([\u4e00-\u9fffA-Za-z0-9])MV\b", r"\1 MV", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bmv\b", "MV", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?:^|\s)(?:相关)?视频(?:\s|$)", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = _space_known_media_entities(cleaned)
    return cleaned or None


def _space_known_media_entities(keyword: str) -> str:
    known_prefixes = ("周杰伦",)
    for prefix in known_prefixes:
        if keyword.startswith(prefix) and len(keyword) > len(prefix) and keyword[len(prefix)] != " ":
            return f"{prefix} {keyword[len(prefix):]}".strip()
    return keyword


def _is_generic_movie_keyword(keyword: str) -> bool:
    compact = re.sub(r"\s+", "", keyword).lower()
    return compact in {
        "电影",
        "视频",
        "相关视频",
        "预告片",
        "mv",
        "评测",
        "热门电影",
        "热门电影预告片",
        "一部热门电影",
        "一部热门电影预告片",
    }


def _contains_meeting_intent(cleaned: str) -> bool:
    meeting_tokens = (
        "腾讯会议",
        "加入会议",
        "入会",
        "会议码",
        "会议号",
        "创建会议",
        "创建腾讯会议",
        "开一个会议",
        "开个会议",
        "快速会议",
        "快速腾讯会议",
        "发起会议",
        "发起腾讯会议",
        "预约会议",
        "预定会议",
        "安排会议",
        "预约",
        "预定",
    )
    return any(token in cleaned for token in meeting_tokens)


def _contains_meeting_business_intent(cleaned: str) -> bool:
    if "开会" in cleaned or "马上开会" in cleaned:
        return True
    return any(word in cleaned for word in MEETING_WORDS) and any(keyword in cleaned for keyword in MEETING_BUSINESS_KEYWORDS)


def _contains_meeting_schedule_intent(cleaned: str) -> bool:
    return _contains_meeting_intent(cleaned) and any(keyword in cleaned for keyword in MEETING_SCHEDULE_KEYWORDS)


def _contains_meeting_join_intent(cleaned: str, user_input: str) -> bool:
    if extract_meeting_code(user_input):
        return True
    return any(token in cleaned for token in ("加入腾讯会议", "加入会议", "加入", "进入腾讯会议", "进入会议", "参加腾讯会议", "参加会议", "入会"))


def _contains_meeting_create_intent(cleaned: str) -> bool:
    if not (_contains_meeting_intent(cleaned) or any(keyword in cleaned for keyword in ("开会", "马上开会", "快速会议", "快速腾讯会议", "发起会议", "发起腾讯会议"))):
        return False
    return any(keyword in cleaned for keyword in MEETING_CREATE_KEYWORDS)


def _contains_meeting_probe_intent(cleaned: str) -> bool:
    if cleaned in {"打开腾讯会议", "打开腾讯会议客户端"}:
        return True
    return _contains_meeting_intent(cleaned) and any(keyword in cleaned for keyword in PROBE_MEETING_KEYWORDS)


def _contains_movie_play_intent(cleaned: str) -> bool:
    content_hit = any(token in cleaned for token in MOVIE_CONTENT_WORDS)
    play_hit = any(token in cleaned for token in MOVIE_PLAY_VERBS)
    search_hit = any(token in cleaned for token in MOVIE_SEARCH_VERBS)
    if play_hit:
        return True
    return search_hit and content_hit
