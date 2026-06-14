from __future__ import annotations

import asyncio
import time
from typing import Any

from tools.desktop.desktop_refs import DesktopRef, desktop_ref_store
from tools.desktop.desktop_security import (
    app_not_allowed_error,
    get_allowed_app,
    has_sensitive_input_hint,
    validate_desktop_input_text,
)
from tools.desktop.desktop_session import desktop_session
from tools.desktop.desktop_snapshot import desktop_snapshot
from tools.tool_result import ToolResult


def _duration_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def desktop_launch_app(app_name: str, *, skip_existing_check: bool = False) -> ToolResult:
    if not get_allowed_app(app_name):
        return ToolResult("failed", "应用不在桌面白名单中", error=app_not_allowed_error(app_name))
    return desktop_session.launch_app(app_name, skip_existing_check=skip_existing_check)


def desktop_list_windows(backend: str = "uia") -> ToolResult:
    return desktop_session.list_windows(backend=backend)


async def desktop_wait_for_window(title_contains: str, timeout_ms: int = 15000) -> ToolResult:
    return await desktop_session.wait_for_window(title_contains, timeout_ms=timeout_ms)


def desktop_activate_window(window_handle: int | None = None, title_contains: str | None = None) -> ToolResult:
    return desktop_session.activate_window(window_handle=window_handle, title_contains=title_contains)


def _validate_ref_for_action(ref: str, snapshot_id: str) -> tuple[DesktopRef | None, ToolResult | None]:
    item, error = desktop_ref_store.get_ref(ref, snapshot_id)
    if error:
        return None, ToolResult("failed", "desktop ref 不存在或已过期", error=error)
    if not item:
        return None, ToolResult(
            "failed",
            "desktop ref 不存在",
            error={
                "code": "ELEMENT_NOT_FOUND",
                "internal_code": "REF_NOT_FOUND",
                "detail": f"ref={ref} 未找到",
                "suggestion": "请重新 desktop_snapshot",
            },
        )
    return item, None


def _activate_ref_window(item: DesktopRef) -> ToolResult | None:
    active = desktop_activate_window(window_handle=item.window_handle)
    return None if active.status == "success" else active


def _invoke_or_click_raw(item: DesktopRef) -> None:
    try:
        item.raw.invoke()
    except Exception:
        item.raw.click_input()


def _set_text_raw(item: DesktopRef, text: str, clear: bool) -> None:
    if clear:
        item.raw.set_edit_text("")
    try:
        item.raw.set_edit_text(text)
    except Exception:
        item.raw.type_keys(text, with_spaces=True, set_foreground=True)


def _read_text_raw(item: DesktopRef) -> str:
    value = None
    for method in ("get_value", "window_text", "texts"):
        try:
            raw_value = getattr(item.raw, method)()
            value = " ".join(raw_value) if isinstance(raw_value, list) else str(raw_value)
            if value:
                break
        except Exception:
            continue
    return (value or "")[:500]


async def desktop_click_ref(ref: str, snapshot_id: str, allow_inferred: bool = False) -> ToolResult:
    start = time.perf_counter()
    item, invalid = _validate_ref_for_action(ref, snapshot_id)
    if invalid:
        invalid.duration_ms = _duration_ms(start)
        return invalid
    assert item is not None
    if not item.visible or not item.enabled or (not item.interactable and not allow_inferred):
        return ToolResult(
            "failed",
            "控件不可点击",
            error={
                "code": "ELEMENT_NOT_INTERACTABLE",
                "internal_code": "ELEMENT_NOT_INTERACTABLE",
                "detail": f"ref={ref} visible={item.visible} enabled={item.enabled} interactable={item.interactable}",
                "suggestion": "请重新 desktop_snapshot 后选择可交互 ref",
            },
            duration_ms=_duration_ms(start),
        )
    activation_error = await asyncio.to_thread(_activate_ref_window, item)
    if activation_error:
        activation_error.duration_ms = _duration_ms(start)
        return activation_error
    try:
        await asyncio.to_thread(_invoke_or_click_raw, item)
        return ToolResult(
            "success",
            f"已点击 desktop ref={ref}",
            data={"ref": ref, "snapshot_id": snapshot_id, "allow_inferred": allow_inferred, "control": item.to_public_dict()},
            duration_ms=_duration_ms(start),
        )
    except Exception as exc:
        return ToolResult(
            "failed",
            "点击控件失败",
            error={
                "code": "ELEMENT_NOT_INTERACTABLE",
                "internal_code": "ELEMENT_NOT_INTERACTABLE",
                "detail": repr(exc),
                "suggestion": "请重新识别窗口后再试；不会自动降级为坐标点击",
            },
            duration_ms=_duration_ms(start),
        )


async def desktop_type_ref(
    ref: str,
    snapshot_id: str,
    text: str,
    clear: bool = False,
    app_name: str | None = "notepad",
    input_purpose: str | None = None,
) -> ToolResult:
    start = time.perf_counter()
    text_error = validate_desktop_input_text(text, app_name=app_name, input_purpose=input_purpose)
    if text_error:
        return ToolResult("failed", "桌面输入被安全策略阻断", error=text_error, duration_ms=_duration_ms(start))
    item, invalid = _validate_ref_for_action(ref, snapshot_id)
    if invalid:
        invalid.duration_ms = _duration_ms(start)
        return invalid
    assert item is not None
    if item.is_password:
        return ToolResult(
            "failed",
            "禁止向密码或验证码字段输入",
            error={
                "code": "PERMISSION_DENIED",
                "internal_code": "PASSWORD_INPUT_BLOCKED",
                "detail": f"ref={ref} is_password=true",
                "suggestion": "敏感输入必须由用户人工完成",
            },
            duration_ms=_duration_ms(start),
        )
    if not item.editable or has_sensitive_input_hint(item.name, item.auto_id, item.class_name):
        return ToolResult(
            "failed",
            "desktop ref 不可输入",
            error={
                "code": "ELEMENT_NOT_INTERACTABLE",
                "internal_code": "REF_NOT_EDITABLE",
                "detail": f"ref={ref} editable={item.editable}",
                "suggestion": "请重新选择 editable=true 的输入控件",
            },
            duration_ms=_duration_ms(start),
        )
    activation_error = await asyncio.to_thread(_activate_ref_window, item)
    if activation_error:
        activation_error.duration_ms = _duration_ms(start)
        return activation_error
    try:
        await asyncio.to_thread(_set_text_raw, item, text, clear)
        return ToolResult(
            "success",
            f"已向 desktop ref={ref} 输入文本",
            data={"ref": ref, "snapshot_id": snapshot_id, "typed_text": text if input_purpose != "meeting_code" else f"<meeting_code:{len(text)} digits>"},
            duration_ms=_duration_ms(start),
        )
    except Exception as exc:
        return ToolResult(
            "failed",
            "输入控件失败",
            error={
                "code": "ELEMENT_NOT_INTERACTABLE",
                "internal_code": "REF_NOT_EDITABLE",
                "detail": repr(exc),
                "suggestion": "请重新 snapshot 并选择可编辑控件",
            },
            duration_ms=_duration_ms(start),
        )


async def desktop_get_text_ref(ref: str, snapshot_id: str) -> ToolResult:
    start = time.perf_counter()
    item, invalid = _validate_ref_for_action(ref, snapshot_id)
    if invalid:
        invalid.duration_ms = _duration_ms(start)
        return invalid
    assert item is not None
    if item.is_password:
        return ToolResult(
            "failed",
            "禁止读取密码或验证码字段",
            error={
                "code": "PERMISSION_DENIED",
                "internal_code": "PASSWORD_INPUT_BLOCKED",
                "detail": f"ref={ref} is_password=true",
                "suggestion": "敏感输入字段不得自动读取",
            },
            duration_ms=_duration_ms(start),
        )
    try:
        value = await asyncio.to_thread(_read_text_raw, item)
        return ToolResult(
            "success",
            f"已读取 desktop ref={ref} 文本",
            data={"ref": ref, "snapshot_id": snapshot_id, "text": value},
            duration_ms=_duration_ms(start),
        )
    except Exception as exc:
        return ToolResult(
            "failed",
            "读取控件文本失败",
            error={
                "code": "ELEMENT_NOT_FOUND",
                "internal_code": "REF_NOT_FOUND",
                "detail": repr(exc),
                "suggestion": "请重新 desktop_snapshot 后再试",
            },
            duration_ms=_duration_ms(start),
        )


async def desktop_wait_for_control(
    window_title: str | None = None,
    window_handle: int | None = None,
    name_contains: str | None = None,
    control_type: str | None = None,
    timeout_ms: int = 10000,
) -> ToolResult:
    start = time.perf_counter()
    deadline = time.perf_counter() + min(max(timeout_ms, 500), 30000) / 1000
    while time.perf_counter() < deadline:
        snapshot = await asyncio.to_thread(
            desktop_snapshot,
            window_title=window_title,
            window_handle=window_handle,
            include_screenshot=False,
        )
        if snapshot.status == "success":
            controls = (snapshot.data.get("desktop") or {}).get("controls") or []
            for control in controls:
                if name_contains and name_contains not in str(control.get("name") or ""):
                    continue
                if control_type and control.get("control_type") != control_type:
                    continue
                return ToolResult(
                    "success",
                    "已找到目标控件",
                    data={
                        "snapshot_id": control.get("snapshot_id"),
                        "ref": control.get("ref"),
                        "matched_by": {"name_contains": name_contains, "control_type": control_type},
                        "source": control.get("source"),
                    },
                    duration_ms=_duration_ms(start),
                )
        await asyncio.sleep(0.5)
    return ToolResult(
        "timeout",
        "等待控件超时",
        error={
            "code": "TIMEOUT",
            "internal_code": "WINDOW_WAIT_TIMEOUT",
            "detail": f"timeout_ms={timeout_ms}, name_contains={name_contains!r}, control_type={control_type!r}",
            "suggestion": "请重新 desktop_snapshot 或使用 desktop_print_control_identifiers 调试",
        },
        duration_ms=_duration_ms(start),
    )


async def desktop_find_control(
    window_title: str | None = None,
    window_handle: int | None = None,
    name: str | None = None,
    control_type: str | None = None,
    auto_id: str | None = None,
    timeout_ms: int = 5000,
) -> ToolResult:
    """Cloud probing only. Skills must not call this function."""
    start = time.perf_counter()
    deadline = time.perf_counter() + min(max(timeout_ms, 500), 30000) / 1000
    while time.perf_counter() < deadline:
        snapshot = await asyncio.to_thread(
            desktop_snapshot,
            window_title=window_title,
            window_handle=window_handle,
            include_screenshot=False,
        )
        if snapshot.status == "success":
            controls = (snapshot.data.get("desktop") or {}).get("controls") or []
            for control in controls:
                if name and name != str(control.get("name") or ""):
                    continue
                if control_type and control.get("control_type") != control_type:
                    continue
                if auto_id and auto_id != str(control.get("auto_id") or ""):
                    continue
                return ToolResult(
                    "success",
                    "desktop_find_control 已找到控件",
                    data={
                        "snapshot_id": control.get("snapshot_id"),
                        "ref": control.get("ref"),
                        "matched_by": {"name": name, "control_type": control_type, "auto_id": auto_id},
                        "source": control.get("source"),
                    },
                    duration_ms=_duration_ms(start),
                )
        await asyncio.sleep(0.5)
    return ToolResult(
        "failed",
        "desktop_find_control 未找到控件",
        error={
            "code": "ELEMENT_NOT_FOUND",
            "internal_code": "REF_NOT_FOUND",
            "detail": "未找到匹配控件",
            "suggestion": "请使用 full desktop_snapshot 或 print_control_identifiers 调试",
        },
        duration_ms=_duration_ms(start),
    )


async def desktop_close_popup(popup_title_contains: str) -> ToolResult:
    list_result = await asyncio.to_thread(desktop_list_windows)
    if list_result.status != "success":
        return list_result
    sensitive = ("登录", "扫码", "支付", "验证码", "权限", "安全", "password", "login", "verify")
    for window in list_result.data.get("windows") or []:
        title = window.get("title") or ""
        if popup_title_contains not in title:
            continue
        if any(token.lower() in title.lower() for token in sensitive):
            return ToolResult(
                "failed",
                "疑似敏感弹窗，禁止自动关闭",
                error={
                    "code": "PERMISSION_DENIED",
                    "internal_code": "POPUP_CLOSE_BLOCKED",
                    "detail": f"popup_title={title}",
                    "suggestion": "请用户人工处理该弹窗",
                },
            )
        item = await asyncio.to_thread(desktop_activate_window, window_handle=window.get("handle"))
        if item.status != "success":
            return item
        snapshot = await asyncio.to_thread(desktop_snapshot, window_handle=window.get("handle"), include_screenshot=True)
        if snapshot.status != "success":
            return snapshot
        desktop = snapshot.data.get("desktop") or {}
        safe_names = ("关闭", "确定", "OK", "Ok", "Close")
        for control in desktop.get("controls") or []:
            name = str(control.get("name") or "")
            if control.get("control_type") != "Button":
                continue
            if not (control.get("visible") and control.get("enabled") and control.get("interactable")):
                continue
            if any(safe_name == name or safe_name.lower() in name.lower() for safe_name in safe_names):
                clicked = await desktop_click_ref(control["ref"], control["snapshot_id"])
                if clicked.status == "success":
                    clicked.message = "已关闭非敏感弹窗"
                    clicked.data["popup_title"] = title
                return clicked
        return ToolResult(
            "failed",
            "未找到明确安全的弹窗关闭按钮",
            data=snapshot.data,
            observation=snapshot.observation,
            error={
                "code": "PERMISSION_DENIED",
                "internal_code": "POPUP_CLOSE_BLOCKED",
                "detail": "弹窗存在，但没有找到明确的关闭/确定/OK 按钮 ref",
                "suggestion": "请请求用户人工确认，或由云端基于 full snapshot 单步处理",
            },
        )
    return ToolResult(
        "failed",
        "未找到弹窗",
        error={
            "code": "ELEMENT_NOT_FOUND",
            "internal_code": "WINDOW_NOT_FOUND",
            "detail": f"popup_title_contains={popup_title_contains!r}",
            "suggestion": "请确认弹窗标题",
        },
    )
