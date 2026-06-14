from __future__ import annotations


ALLOWED_APPS = {
    "tencent_meeting",
}

ALLOWED_DOMAINS = {
    "bilibili.com",
    "www.bilibili.com",
    "search.bilibili.com",
}

ALLOWED_URL_SCHEMES = {
    "wemeet://",
    "wemeetapp://",
}

ALLOWED_URL_SCHEME_PARAMS = {
    "meeting_code",
    "name",
}

ALLOWED_SKILLS = {
    "Movie_Play_Skill",
    "Meeting_Join_Skill",
    "Meeting_Create_Quick_Skill",
    "TencentMeetingProbeSkill",
    "UnsupportedTargetSkill",
    "BrowserOpenSkill",
    "BrowserSmokeTestSkill",
    "DesktopSmokeTestSkill",
    "DesktopOpenAppSkill",
    "SystemStatusSkill",
    "Dummy_Skill",
}

ALLOWED_TOOLS = {
    "desktop_snapshot",
    "desktop_print_control_identifiers",
    "desktop_list_windows",
    "desktop_activate_window",
    "verify_meeting_entered",
    "browser_snapshot",
    "verify_video_playing",
    "system_wait",
}

CONDITIONALLY_ALLOWED_TOOLS = {
    "desktop_find_control",
}

SENSITIVE_PARAM_NAMES = {
    "password",
    "passwd",
    "pwd",
    "token",
    "cookie",
    "otp",
    "verification_code",
    "verify_code",
    "captcha",
    "phone",
    "mobile",
    "手机号",
    "验证码",
    "密码",
}

FORBIDDEN_PARAM_NAMES = {
    "coordinate",
    "coordinates",
    "x",
    "y",
    "bbox_center",
    "shell",
    "cmd",
    "powershell",
    "script",
}
