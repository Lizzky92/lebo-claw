from __future__ import annotations

from tools.desktop.desktop_refs import desktop_ref_store
from tools.desktop.desktop_session import desktop_session
from tools.desktop.desktop_tools import desktop_get_text_ref
from tools.tool_result import ToolResult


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
