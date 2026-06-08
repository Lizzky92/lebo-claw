from __future__ import annotations

import platform
import socket
import time

from tools.tool_result import ToolResult


def system_status_snapshot(agent_core) -> ToolResult:
    try:
        data = {
            "hostname": socket.gethostname(),
            "platform": platform.platform(),
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "agent_runtime_status": getattr(agent_core, "status", "unknown"),
            "status_reason": "executing_current_skill",
            "current_task_id": getattr(agent_core, "current_task_id", None),
            "timestamp": int(time.time()),
        }
        return ToolResult(
            status="success",
            message="系统状态获取成功",
            data=data,
        )
    except Exception as exc:
        return ToolResult(
            status="error",
            message="获取系统状态时发生异常",
            error={
                "code": "SYSTEM_STATUS_FAILED",
                "detail": repr(exc),
                "suggestion": "请检查标准库调用权限",
            },
        )
