from __future__ import annotations

import os
import sys

from tools.tool_result import ToolResult


ALLOWED_APPS = {
    "notepad": "notepad.exe",
    "calc": "calc.exe",
    "calculator": "calc.exe",
    "mspaint": "mspaint.exe",
    "paint": "mspaint.exe",
}


def app_open(app_name: str) -> ToolResult:
    if not app_name:
        return ToolResult(
            status="failed",
            message="缺少应用名称",
            error={
                "code": "APP_NAME_MISSING",
                "detail": "params.app_name 为空",
                "suggestion": "请提供 app_name，例如 notepad / calc / mspaint",
            },
        )

    normalized = app_name.strip().lower()
    executable = ALLOWED_APPS.get(normalized)

    if not executable:
        return ToolResult(
            status="failed",
            message="应用不在白名单中",
            error={
                "code": "APP_NOT_ALLOWED",
                "detail": f"app_name={app_name} 未被允许",
                "suggestion": "Phase 2 仅支持 notepad、calc、mspaint",
            },
        )

    if sys.platform != "win32":
        return ToolResult(
            status="failed",
            message="当前平台不是 Windows",
            error={
                "code": "APP_OPEN_FAILED",
                "detail": f"sys.platform={sys.platform}",
                "suggestion": "请在 Windows 环境验证 app_open",
            },
        )

    try:
        os.startfile(executable)  # type: ignore[attr-defined]
        return ToolResult(
            status="success",
            message=f"已发起打开应用：{normalized}",
            data={"app_name": normalized, "executable": executable},
        )
    except Exception as exc:
        return ToolResult(
            status="error",
            message="打开应用时发生异常",
            error={
                "code": "APP_OPEN_FAILED",
                "detail": repr(exc),
                "suggestion": "请检查该 Windows 应用是否可从当前用户会话启动",
            },
        )
