from __future__ import annotations

import asyncio
import time

from tools.desktop.desktop_refs import desktop_ref_store
from tools.desktop.desktop_snapshot import desktop_snapshot
from tools.desktop.desktop_session import desktop_session
from tools.desktop.desktop_tools import desktop_get_text_ref
from tools.tool_result import ToolResult

MEETING_ENTERED_KEYWORDS = [
    "成员",
    "参会者",
    "共享屏幕",
    "解除静音",
    "开启视频",
    "邀请",
    "离开会议",
    "Participants",
    "Share Screen",
    "Unmute",
    "Start Video",
    "Invite",
    "Leave Meeting",
]
WAITING_ROOM_KEYWORDS = ["等待主持人", "等待会议开始", "请稍候", "Waiting"]
INVALID_CODE_KEYWORDS = ["会议号不存在", "会议码错误", "会议不存在", "无效会议", "Invalid meeting", "Meeting does not exist"]
PASSWORD_REQUIRED_KEYWORDS = ["会议密码", "请输入密码", "Password"]
LOGIN_REQUIRED_KEYWORDS = ["登录", "扫码登录", "微信登录", "手机号登录", "Login", "Sign in", "QR Code", "Scan"]
PERMISSION_REQUIRED_KEYWORDS = ["权限", "麦克风权限", "摄像头权限", "Permission", "Microphone", "Camera"]
PRE_MEETING_SETTING_KEYWORDS = ["入会开启麦克风", "入会开启摄像头", "音频", "视频", "麦克风", "摄像头", "Join Audio", "Microphone", "Camera"]
VERIFY_SNAPSHOT_TIMEOUT_MS = 5000


async def verify_window_exists(title_contains: str, timeout_ms: int = 5000) -> ToolResult:
    return await desktop_session.wait_for_window(title_contains, timeout_ms=timeout_ms)


async def verify_control_visible(ref: str, snapshot_id: str) -> ToolResult:
    item, error = desktop_ref_store.get_ref(ref, snapshot_id)
    if error:
        return ToolResult("failed", "控件不可见或 ref 无效", error=error)
    if item and item.visible:
        return ToolResult("success", "控件仍可见", data={"ref": ref, "snapshot_id": snapshot_id})
    return ToolResult(
        "failed",
        "控件不可见",
        error={
            "code": "ELEMENT_NOT_INTERACTABLE",
            "internal_code": "ELEMENT_NOT_INTERACTABLE",
            "detail": f"ref={ref} visible=false",
            "suggestion": "请重新 desktop_snapshot",
        },
    )


async def verify_text_present(ref: str, snapshot_id: str, expected_contains: str) -> ToolResult:
    result = await desktop_get_text_ref(ref, snapshot_id)
    if result.status != "success":
        return result
    text = result.data.get("text") or ""
    if expected_contains in text:
        return ToolResult("success", "控件文本包含期望内容", data=result.data)
    return ToolResult(
        "failed",
        "控件文本未包含期望内容",
        data=result.data,
        error={
            "code": "ELEMENT_NOT_FOUND",
            "internal_code": "TEXT_VERIFY_FAILED",
            "detail": "未在控件文本中找到期望测试文本",
            "suggestion": "请重新选择记事本主编辑区并输入",
        },
    )


async def verify_meeting_entered(
    window_title: str | None = None,
    window_handle: int | None = None,
    timeout_ms: int = 10000,
) -> ToolResult:
    """
    Verify Tencent Meeting state from structured desktop_snapshot controls only.
    It does not use OCR, screenshot recognition, image templates, or coordinates.
    """
    start = time.perf_counter()
    deadline = start + min(max(timeout_ms, 1000), 30000) / 1000
    last_snapshot = None
    last_state = "UNKNOWN"
    last_snapshot_timeout = False
    while time.perf_counter() < deadline:
        try:
            snapshot = await asyncio.wait_for(
                asyncio.to_thread(
                    desktop_snapshot,
                    window_title=window_title,
                    window_handle=window_handle,
                    include_screenshot=False,
                ),
                timeout=VERIFY_SNAPSHOT_TIMEOUT_MS / 1000,
            )
        except asyncio.TimeoutError:
            last_snapshot_timeout = True
            await asyncio.sleep(0.5)
            continue
        if snapshot.status == "success":
            last_snapshot = snapshot
            state = _classify_meeting_state(snapshot.data)
            last_state = state
            if state != "UNKNOWN":
                return _meeting_state_result(state, snapshot, int((time.perf_counter() - start) * 1000))
        await asyncio.sleep(0.5)

    if last_snapshot:
        if last_state == "UNKNOWN":
            return _meeting_state_result("UNKNOWN", last_snapshot, int((time.perf_counter() - start) * 1000))
    if last_snapshot_timeout:
        return ToolResult(
            "timeout",
            "验证腾讯会议状态时 desktop_snapshot 超时",
            data={
                "meeting_state": "TIMEOUT",
                "timeout_ms": timeout_ms,
                "desktop_tool_runtime": {
                    "tool_name": "desktop_snapshot",
                    "timeout_ms": VERIFY_SNAPSHOT_TIMEOUT_MS,
                    "timed_out": True,
                    "background_thread_may_continue": True,
                    "automation_policy": "phase6_deterministic_skill_no_local_planner",
                },
            },
            error={
                "code": "TIMEOUT",
                "internal_code": "VERIFY_MEETING_SNAPSHOT_TIMEOUT",
                "detail": f"verify_meeting_entered 中 desktop_snapshot 单次超过 {VERIFY_SNAPSHOT_TIMEOUT_MS}ms",
                "suggestion": "请请求用户确认电脑端当前状态；不要继续无限重试",
            },
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
    return ToolResult(
        "timeout",
        "验证腾讯会议状态超时",
        data={"meeting_state": "TIMEOUT", "timeout_ms": timeout_ms},
        error={
            "code": "TIMEOUT",
            "internal_code": "VERIFY_MEETING_TIMEOUT",
            "detail": "轮询 desktop_snapshot 后仍未得到明确会议状态",
            "suggestion": "请请求用户确认电脑端当前状态",
        },
        duration_ms=int((time.perf_counter() - start) * 1000),
    )


def _classify_meeting_state(snapshot_data: dict) -> str:
    text = _snapshot_text(snapshot_data)
    checks = (
        ("INVALID_MEETING_CODE", INVALID_CODE_KEYWORDS),
        ("MEETING_PASSWORD_REQUIRED", PASSWORD_REQUIRED_KEYWORDS),
        ("LOGIN_REQUIRED", LOGIN_REQUIRED_KEYWORDS),
        ("PERMISSION_REQUIRED", PERMISSION_REQUIRED_KEYWORDS),
        ("WAITING_ROOM", WAITING_ROOM_KEYWORDS),
        ("JOINED", MEETING_ENTERED_KEYWORDS),
        ("PRE_MEETING_SETTING", PRE_MEETING_SETTING_KEYWORDS),
    )
    for state, keywords in checks:
        if any(keyword.lower() in text for keyword in keywords):
            return state
    return "UNKNOWN"


def _snapshot_text(snapshot_data: dict) -> str:
    controls = (snapshot_data.get("desktop") or {}).get("controls") or []
    parts = []
    for control in controls:
        parts.extend(str(control.get(key) or "") for key in ("name", "auto_id", "class_name", "value"))
    return " ".join(parts).lower()


def _meeting_state_result(state: str, snapshot: ToolResult, duration_ms: int) -> ToolResult:
    status = "success" if state in {"JOINED", "WAITING_ROOM", "PRE_MEETING_SETTING"} else "failed"
    if state == "UNKNOWN":
        status = "failed"
    messages = {
        "JOINED": "已检测到腾讯会议会议中控件",
        "WAITING_ROOM": "已进入等候室或等待主持人状态",
        "PRE_MEETING_SETTING": "检测到会前音视频设置页",
        "INVALID_MEETING_CODE": "腾讯会议提示会议码无效或会议不存在",
        "MEETING_PASSWORD_REQUIRED": "腾讯会议需要会议密码",
        "LOGIN_REQUIRED": "腾讯会议需要登录或扫码",
        "PERMISSION_REQUIRED": "腾讯会议需要权限处理",
        "UNKNOWN": "未能确认腾讯会议当前状态",
    }
    error_by_state = {
        "INVALID_MEETING_CODE": ("INVALID_MEETING_CODE", "请用户重新输入会议码"),
        "MEETING_PASSWORD_REQUIRED": ("MEETING_PASSWORD_REQUIRED", "会议密码必须由用户人工输入"),
        "LOGIN_REQUIRED": ("LOGIN_REQUIRED", "请用户完成登录或扫码"),
        "PERMISSION_REQUIRED": ("PERMISSION_REQUIRED", "请用户处理权限弹窗"),
        "UNKNOWN": ("UNKNOWN_MEETING_STATE", "请用户确认电脑端当前状态"),
    }
    code, suggestion = error_by_state.get(state, (None, None))
    return ToolResult(
        status,
        messages[state],
        data={
            "meeting_state": state,
            "desktop": snapshot.data.get("desktop") or {},
        },
        observation=snapshot.observation,
        error={
            "code": code,
            "internal_code": code,
            "detail": messages[state],
            "suggestion": suggestion,
        }
        if code
        else None,
        duration_ms=duration_ms,
    )
