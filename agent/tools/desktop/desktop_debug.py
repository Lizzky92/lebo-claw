from __future__ import annotations

from tools.desktop.desktop_snapshot import MAX_CONTROLS_DUMP_CHARS, desktop_snapshot
from tools.tool_result import ToolResult


def desktop_print_control_identifiers(window_title: str | None = None, window_handle: int | None = None, depth: int = 6) -> ToolResult:
    result = desktop_snapshot(window_title=window_title, window_handle=window_handle, max_depth=depth, include_screenshot=False)
    if result.status != "success":
        return ToolResult(
            status=result.status,
            message="控件树调试输出失败",
            data=result.data,
            error=result.error
            or {
                "code": "ELEMENT_NOT_FOUND",
                "internal_code": "CONTROL_IDENTIFIERS_FAILED",
                "detail": "desktop_snapshot 失败",
                "suggestion": "请确认窗口存在",
            },
            duration_ms=result.duration_ms,
        )

    desktop = result.data.get("desktop") or {}
    lines = []
    for control in desktop.get("controls") or []:
        indent = "  " * len(control.get("tree_path") or [])
        lines.append(
            f"{indent}{control.get('ref')} {control.get('control_type')} "
            f"name={control.get('name')!r} auto_id={control.get('auto_id')!r} "
            f"enabled={control.get('enabled')} visible={control.get('visible')} "
            f"editable={control.get('editable')} interactable={control.get('interactable')}"
        )
    dump = "\n".join(lines)
    truncated = len(dump) > MAX_CONTROLS_DUMP_CHARS
    if truncated:
        dump = dump[:MAX_CONTROLS_DUMP_CHARS]
    return ToolResult(
        "success",
        "已生成控件树调试输出",
        data={"controls_dump": dump, "truncated": truncated, "desktop": {"snapshot_id": desktop.get("snapshot_id")}},
        duration_ms=result.duration_ms,
    )
