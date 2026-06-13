from __future__ import annotations

import base64
import io
import time
from typing import Any

from tools.desktop.desktop_refs import DesktopRef, desktop_ref_store
from tools.desktop.desktop_security import is_password_like
from tools.desktop.desktop_session import desktop_session
from tools.tool_result import ToolResult

MAX_CONTROLS_IN_SNAPSHOT = 100
MAX_REFS_PREVIEW = 30
MAX_CONTROL_TEXT_LENGTH = 120
MAX_CONTROLS_DUMP_CHARS = 12000
MAX_SNAPSHOT_DURATION_MS = 8000

INTERACTABLE_CONTROL_TYPES = {"Button", "Edit", "CheckBox", "RadioButton", "ComboBox", "ListItem", "MenuItem", "TabItem"}
EDITABLE_CONTROL_TYPES = {"Edit", "Document", "ComboBox"}
EDITABLE_CLASS_HINTS = {"Edit", "RichEdit", "RichEditD2DPT", "TextBox"}
CONTROL_PRIORITY = {
    "Button": 0,
    "Edit": 1,
    "Text": 2,
    "CheckBox": 3,
    "RadioButton": 4,
    "ComboBox": 5,
    "List": 6,
    "ListItem": 7,
    "MenuItem": 8,
    "TabItem": 9,
    "Pane": 10,
    "Window": 11,
}


def _duration_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def _timestamp_ms() -> int:
    return int(time.time() * 1000)


def _truncate(value: str | None, max_len: int = MAX_CONTROL_TEXT_LENGTH) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if len(text) <= max_len else text[: max_len - 1] + "…"


def _safe_call(obj: Any, method_name: str, default: Any = None) -> Any:
    try:
        return getattr(obj, method_name)()
    except Exception:
        return default


def _safe_attr(obj: Any, attr_name: str, default: Any = None) -> Any:
    try:
        return getattr(obj, attr_name)
    except Exception:
        return default


def _control_type(control: Any) -> str | None:
    value = _safe_call(control, "friendly_class_name")
    if value:
        return str(value)
    element_info = _safe_attr(control, "element_info")
    value = _safe_attr(element_info, "control_type")
    return str(value) if value else None


def _bounding_box(control: Any) -> dict[str, int]:
    rect = _safe_call(control, "rectangle")
    if not rect:
        return {"x": 0, "y": 0, "w": 0, "h": 0}
    return {"x": int(rect.left), "y": int(rect.top), "w": int(rect.width()), "h": int(rect.height())}


def _runtime_id(control: Any) -> str | None:
    element_info = _safe_attr(control, "element_info")
    runtime_id = _safe_attr(element_info, "runtime_id")
    if runtime_id is None:
        return None
    if isinstance(runtime_id, (list, tuple)):
        return ".".join(str(part) for part in runtime_id)
    return str(runtime_id)


def _auto_id(control: Any) -> str | None:
    element_info = _safe_attr(control, "element_info")
    value = _safe_attr(element_info, "automation_id")
    return str(value) if value else None


def _class_name(control: Any) -> str | None:
    value = _safe_call(control, "class_name")
    return str(value) if value else None


def _name(control: Any) -> str | None:
    value = _safe_call(control, "window_text")
    return _truncate(str(value)) if value else None


def _value(control: Any) -> str | None:
    for method in ("get_value", "window_text"):
        value = _safe_call(control, method)
        if value:
            return _truncate(str(value))
    return None


def _has_pattern(control: Any, pattern: str) -> bool:
    element_info = _safe_attr(control, "element_info")
    try:
        patterns = element_info.get_supported_patterns()
    except Exception:
        return False
    return any(pattern.lower() in str(item).lower() for item in patterns)


def _desktop_ref_from_control(control: Any, snapshot_id: str, window_title: str, window_handle: int, tree_path: list[int], source: str) -> DesktopRef:
    name = _name(control)
    control_type = _control_type(control)
    auto_id = _auto_id(control)
    class_name = _class_name(control)
    try:
        uia_is_password = bool(control.element_info.is_password)
    except Exception:
        uia_is_password = False
    enabled = bool(_safe_call(control, "is_enabled", False))
    visible = bool(_safe_call(control, "is_visible", False))
    is_password = is_password_like(name, auto_id, class_name, uia_is_password)
    has_invoke = _has_pattern(control, "invoke")
    has_value = _has_pattern(control, "value")
    has_toggle = _has_pattern(control, "toggle")
    has_selection_item = _has_pattern(control, "selectionitem")
    editable = bool(
        visible
        and enabled
        and not is_password
        and (
            control_type in EDITABLE_CONTROL_TYPES
            or has_value
            or any(hint.lower() in (class_name or "").lower() for hint in EDITABLE_CLASS_HINTS)
        )
    )
    interactable = bool(
        visible
        and enabled
        and not is_password
        and (
            control_type in INTERACTABLE_CONTROL_TYPES
            or has_invoke
            or has_value
            or has_toggle
            or has_selection_item
        )
    )
    return DesktopRef(
        ref=desktop_ref_store.next_ref_id(),
        snapshot_id=snapshot_id,
        name=name,
        control_type=control_type,
        auto_id=auto_id,
        runtime_id=_runtime_id(control),
        class_name=class_name,
        tree_path=tree_path,
        bounding_box=_bounding_box(control),
        window_title=window_title,
        window_handle=window_handle,
        enabled=enabled,
        visible=visible,
        editable=editable,
        is_password=is_password,
        interactable=interactable,
        value=_value(control),
        source=source,
        raw=control,
    )


def _walk_controls(root: Any, max_depth: int, source: str, snapshot_id: str, window_title: str, window_handle: int) -> tuple[list[DesktopRef], int]:
    refs: list[DesktopRef] = []
    total = 0
    seen: set[str] = set()

    def visit(control: Any, path: list[int], depth: int) -> None:
        nonlocal total
        if _duration_ms(start_time) > MAX_SNAPSHOT_DURATION_MS:
            return
        total += 1
        desktop_ref = _desktop_ref_from_control(control, snapshot_id, window_title, window_handle, path, source)
        dedupe_key = desktop_ref.runtime_id or f"{desktop_ref.auto_id}:{desktop_ref.control_type}:{desktop_ref.bounding_box}:{desktop_ref.tree_path}"
        if dedupe_key not in seen:
            seen.add(dedupe_key)
            refs.append(desktop_ref)
        if depth >= max_depth:
            return
        try:
            children = control.children()
        except Exception:
            children = []
        for index, child in enumerate(children):
            if len(refs) >= MAX_CONTROLS_IN_SNAPSHOT * 2:
                return
            visit(child, [*path, index], depth + 1)

    start_time = time.perf_counter()
    visit(root, [], 0)
    return refs, total


def _sort_key(item: DesktopRef) -> tuple[int, int, int]:
    priority = CONTROL_PRIORITY.get(item.control_type or "", 99)
    named = 0 if item.name else 1
    usable = 0 if item.visible and item.enabled and (item.interactable or item.editable) else 1
    return usable, priority, named


def _refs_preview(refs: list[DesktopRef]) -> list[dict[str, Any]]:
    preview = sorted(refs, key=_sort_key)[:MAX_REFS_PREVIEW]
    return [
        {
            "ref": item.ref,
            "snapshot_id": item.snapshot_id,
            "name": item.name,
            "control_type": item.control_type,
            "auto_id": item.auto_id,
            "enabled": item.enabled,
            "visible": item.visible,
            "editable": item.editable,
            "is_password": item.is_password,
            "interactable": item.interactable,
            "source": item.source,
        }
        for item in preview
    ]


def _thumbnail(window: Any) -> tuple[str | None, str | None]:
    try:
        image = window.capture_as_image()
        image.thumbnail((640, 640))
        buf = io.BytesIO()
        image.save(buf, format="WEBP", quality=80)
        return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii"), None
    except Exception as exc:
        return None, repr(exc)


def _looks_like_invalid_window(title: str, refs: list[DesktopRef], screenshot_error: str | None) -> bool:
    if screenshot_error and "InvalidWindowHandle" in screenshot_error:
        return True
    if title:
        return False
    if not refs:
        return False
    return all(
        not item.name
        and not item.control_type
        and not item.enabled
        and not item.visible
        and item.bounding_box == {"x": 0, "y": 0, "w": 0, "h": 0}
        for item in refs
    )


def desktop_snapshot(
    window_title: str | None = None,
    window_handle: int | None = None,
    max_depth: int = 6,
    include_screenshot: bool = True,
    backend: str | None = None,
) -> ToolResult:
    start = time.perf_counter()
    fallbacks: list[dict[str, Any]] = []
    last_error: dict[str, str] | None = None
    max_depth = min(max(max_depth, 1), 10)

    backends = (backend,) if backend in {"uia", "win32"} else ("uia", "win32")
    for active_backend in backends:
        window, error = desktop_session.get_window(window_handle=window_handle, title_contains=window_title, backend=active_backend)
        if error:
            last_error = error
            if active_backend == "uia" and backend is None:
                fallbacks.append({"from": "uia", "to": "win32", "reason": error.get("detail", "UIA window lookup failed"), "timestamp": _timestamp_ms()})
                continue
            break
        try:
            title = _safe_call(window, "window_text", window_title or "") or window_title or ""
            handle = int(_safe_attr(window, "handle", window_handle or 0) or 0)
            snapshot_id = desktop_ref_store.new_snapshot(title, handle)
            refs, total_detected = _walk_controls(window, max_depth, active_backend, snapshot_id, title, handle)
            if active_backend == "uia" and backend is None and not refs:
                fallbacks.append({"from": "uia", "to": "win32", "reason": "UIA controls_count == 0", "timestamp": _timestamp_ms()})
                continue
            selected_refs = sorted(refs, key=_sort_key)[:MAX_CONTROLS_IN_SNAPSHOT]
            for item in selected_refs:
                desktop_ref_store.add_ref(item)
            screenshot_thumbnail = None
            screenshot_error = None
            if include_screenshot:
                screenshot_thumbnail, screenshot_error = _thumbnail(window)
            desktop_data = {
                "desktop": {
                    "window_title": title,
                    "window_handle": handle,
                    "backend": active_backend,
                    "snapshot_id": snapshot_id,
                    "ref_count": len(selected_refs),
                    "refs_preview": _refs_preview(selected_refs),
                    "controls": [item.to_public_dict() for item in selected_refs],
                    "controls_truncated": len(refs) > MAX_CONTROLS_IN_SNAPSHOT,
                    "total_controls_detected": total_detected,
                    "max_controls": MAX_CONTROLS_IN_SNAPSHOT,
                    "fallbacks": fallbacks,
                }
            }
            if screenshot_error:
                desktop_data["desktop"]["screenshot_error"] = screenshot_error
            if _looks_like_invalid_window(title, selected_refs, screenshot_error):
                return ToolResult(
                    "failed",
                    "desktop_snapshot 目标窗口句柄已失效",
                    data=desktop_data,
                    observation={"screenshot_thumbnail": screenshot_thumbnail, "active_window_title": title},
                    error={
                        "code": "WINDOW_HANDLE_INVALID",
                        "internal_code": "DESKTOP_WINDOW_HANDLE_INVALID",
                        "detail": screenshot_error or "目标窗口标题为空且控件树为空壳，疑似窗口句柄已失效",
                        "suggestion": "请重新查找目标窗口后再执行 desktop_snapshot",
                    },
                    duration_ms=_duration_ms(start),
                )
            return ToolResult(
                "success",
                f"desktop_snapshot 已获取：{title}",
                data=desktop_data,
                observation={"screenshot_thumbnail": screenshot_thumbnail, "active_window_title": title},
                duration_ms=_duration_ms(start),
            )
        except Exception as exc:
            last_error = {
                "code": "ELEMENT_NOT_FOUND",
                "internal_code": "DESKTOP_SNAPSHOT_FAILED",
                "detail": repr(exc),
                "suggestion": "请使用 desktop_print_control_identifiers 调试控件树",
            }
            if active_backend == "uia" and backend is None:
                fallbacks.append({"from": "uia", "to": "win32", "reason": repr(exc), "timestamp": _timestamp_ms()})
                continue

    return ToolResult(
        "failed",
        "desktop_snapshot 获取失败",
        data={"desktop": {"fallbacks": fallbacks}},
        error=last_error
        or {
            "code": "ELEMENT_NOT_FOUND",
            "internal_code": "DESKTOP_SNAPSHOT_FAILED",
            "detail": "未知 snapshot 错误",
            "suggestion": "请确认目标窗口存在且 UIAutomation 可访问",
        },
        duration_ms=_duration_ms(start),
    )
