from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from logger_utils import log_event
from skill_dispatcher import build_skill_call
from session_manager import session_manager


router = APIRouter()


class GatewayState:
    def __init__(self) -> None:
        self.agent_ws: WebSocket | None = None
        self.agent_id: str | None = None
        self.agent_status: str = "offline"
        self.agent_reported_status: str = "offline"
        self.agent_reported_task_id: str | None = None
        self.current_task_id: str | None = None
        self.mobile_clients: set[WebSocket] = set()

    @property
    def has_agent(self) -> bool:
        return self.agent_ws is not None


gateway_state = GatewayState()


def _task_skill_name(task: dict[str, Any]) -> str | None:
    for event in reversed(task.get("events") or []):
        if event.get("skill_name"):
            return event.get("skill_name")
    return None


def _failure_event(task: dict[str, Any], code: str, message: str, detail: str, suggestion: str) -> dict[str, Any]:
    task_id = task.get("task_id")
    error = {
        "code": code,
        "internal_code": code,
        "detail": detail,
        "suggestion": suggestion,
    }
    return {
        "type": "task_complete",
        "task_id": task_id,
        "skill_name": _task_skill_name(task),
        "status": "failed",
        "message": message,
        "final_observation": {
            "level": "light",
            "screenshot_thumbnail": None,
            "active_window_title": None,
            "data": {
                "gateway": {
                    "agent_reported_status": gateway_state.agent_reported_status,
                    "agent_reported_task_id": gateway_state.agent_reported_task_id,
                    "gateway_task_id": gateway_state.current_task_id,
                }
            },
            "error": error,
            "timestamp": int(time.time() * 1000),
        },
        "total_steps": 0,
        "step_events_count": len(task.get("events") or []),
        "total_duration_ms": max(0, int(time.time() * 1000) - int(task.get("created_at") or 0)),
        "timestamp": int(time.time() * 1000),
    }


async def fail_busy_tasks(code: str, message: str, detail: str, suggestion: str) -> list[dict[str, Any]]:
    failed: list[dict[str, Any]] = []
    for task in session_manager.list_busy_tasks():
        event = _failure_event(task, code, message, detail, suggestion)
        updated = session_manager.update_task(
            task["task_id"],
            "FAILED",
            message=message,
            event=event,
        )
        failed.append(updated or task)
        await broadcast_mobile(event)

    if failed:
        gateway_state.current_task_id = None
        if gateway_state.agent_status in {"executing", "waiting_human_confirmation"}:
            gateway_state.agent_status = "online" if gateway_state.has_agent else "offline"
    return failed


async def reconcile_idle_agent_state(reason: str = "agent_idle") -> list[dict[str, Any]]:
    if gateway_state.agent_reported_status != "idle" or gateway_state.agent_reported_task_id is not None:
        return []
    if not session_manager.get_busy_task() and gateway_state.current_task_id is None:
        return []
    return await fail_busy_tasks(
        "AGENT_IDLE_STALE_TASK",
        "Agent 已上报空闲，旧任务状态已清理",
        f"Gateway 检测到 stale busy task，reason={reason}",
        "请重新发起任务",
    )


async def cancel_current_task_for_debug() -> dict[str, Any]:
    cleared_task_ids: list[str] = []
    for task in session_manager.list_busy_tasks():
        event = _failure_event(
            task,
            "TASK_CANCELLED_BY_DEBUG",
            "当前任务已通过调试接口取消",
            "开发调试接口 /api/task/cancel_current 已释放当前任务锁",
            "请重新发起任务",
        )
        event["status"] = "cancelled"
        session_manager.update_task(task["task_id"], "CANCELLED", message=event["message"], event=event)
        cleared_task_ids.append(task["task_id"])
        await broadcast_mobile(event)
    gateway_state.current_task_id = None
    gateway_state.agent_status = "idle" if gateway_state.has_agent else "offline"
    return {
        "cleared_task_ids": cleared_task_ids,
        "agent_status": gateway_state.agent_status,
        "agent_reported_status": gateway_state.agent_reported_status,
        "agent_reported_task_id": gateway_state.agent_reported_task_id,
    }


async def broadcast_mobile(message: dict[str, Any]) -> None:
    disconnected: list[WebSocket] = []
    for ws in list(gateway_state.mobile_clients):
        try:
            await ws.send_json(message)
        except Exception:
            disconnected.append(ws)

    for ws in disconnected:
        gateway_state.mobile_clients.discard(ws)


async def send_skill_call(task_id: str, user_input: str) -> dict[str, Any]:
    if gateway_state.agent_ws is None:
        raise RuntimeError("Windows Agent 未连接")

    payload = build_skill_call(task_id, user_input)
    await gateway_state.agent_ws.send_json(payload)
    gateway_state.current_task_id = task_id
    gateway_state.agent_status = "executing"
    log_event("[gateway] dispatched skill_call", payload)
    return payload


async def send_human_response(task_id: str, selected_option: str, user_note: str = "", resume_policy: str | None = None) -> dict[str, Any]:
    if gateway_state.agent_ws is None:
        raise RuntimeError("Windows Agent 未连接")

    payload = {
        "type": "human_response",
        "task_id": task_id,
        "selected_option": selected_option,
        "user_note": user_note,
        "resume_policy": resume_policy or ("cancel" if selected_option == "cancel" else "from_resume_point"),
    }
    await gateway_state.agent_ws.send_json(payload)
    gateway_state.agent_status = "waiting_human_confirmation" if selected_option == "cancel" else "executing"
    gateway_state.current_task_id = task_id
    session_manager.update_task(
        task_id,
        "CANCELLING" if selected_option == "cancel" else "RESUMING",
        message="用户已请求取消任务，等待 Agent 确认释放" if selected_option == "cancel" else "用户已确认，正在恢复任务",
        event=payload,
    )
    print(f"[gateway] forwarded human_response task_id={task_id} selected_option={selected_option}")
    return payload


async def handle_agent_message(message: dict[str, Any]) -> None:
    message_type = message.get("type")

    if message_type == "register":
        gateway_state.agent_id = message.get("agent_id")
        if message.get("status"):
            gateway_state.agent_reported_status = message.get("status", "online")
            gateway_state.agent_reported_task_id = message.get("current_task_id")
            gateway_state.agent_status = gateway_state.agent_reported_status
        else:
            gateway_state.agent_status = "online"
        log_event("[gateway] Agent register", message)
        await reconcile_idle_agent_state("agent_register")
        await broadcast_mobile(
            {
                "type": "agent_status",
                "status": "online",
                "agent_id": gateway_state.agent_id,
            }
        )
        return

    if message_type == "heartbeat":
        gateway_state.agent_reported_status = message.get("status", "online")
        gateway_state.agent_reported_task_id = message.get("current_task_id")
        gateway_state.agent_status = gateway_state.agent_reported_status
        log_event("[gateway] heartbeat", message)
        await reconcile_idle_agent_state("agent_heartbeat")
        return

    if message_type == "step_update":
        gateway_state.agent_status = "executing"
        task_id = message.get("task_id")
        gateway_state.current_task_id = task_id
        if task_id:
            session_manager.update_task(
                task_id,
                "RUNNING",
                message=message.get("message"),
                event=message,
            )
        log_event("[gateway] step_update", message)
        await broadcast_mobile(message)
        return

    if message_type == "task_complete":
        gateway_state.agent_status = "online"
        task_id = message.get("task_id")
        if task_id and gateway_state.current_task_id == task_id:
            gateway_state.current_task_id = None
        if message.get("status") == "success":
            status = "COMPLETED"
        elif message.get("status") == "partial_success":
            status = "PARTIAL_SUCCESS"
        elif message.get("status") == "cancelled":
            status = "CANCELLED"
        else:
            status = "FAILED"
        if task_id:
            session_manager.update_task(
                task_id,
                status,
                message=message.get("message"),
                event=message,
            )
        log_event("[gateway] task_complete", message)
        await broadcast_mobile(message)
        return

    if message_type == "tool_result":
        task_id = message.get("task_id")
        if task_id:
            session_manager.update_task(
                task_id,
                "WAITING_AGENT_RESULT",
                message=message.get("message"),
                event=message,
            )
        log_event("[gateway] tool_result", message)
        await broadcast_mobile(message)
        return

    if message_type == "circuit_breaker":
        gateway_state.agent_status = "waiting_human_confirmation"
        task_id = message.get("task_id")
        gateway_state.current_task_id = task_id
        if task_id:
            session_manager.update_task(
                task_id,
                "WAITING_HUMAN_CONFIRMATION",
                message=message.get("reason", "任务已触发熔断，等待人工确认"),
                event=message,
            )
        log_event("[gateway] circuit_breaker", message)
        await broadcast_mobile(message)
        return

    if message_type in {"human_confirmation_required", "manual_completion_required"}:
        gateway_state.agent_status = "waiting_human_confirmation"
        task_id = message.get("task_id")
        gateway_state.current_task_id = task_id
        if task_id:
            session_manager.update_task(
                task_id,
                "WAITING_HUMAN_CONFIRMATION",
                message=message.get("message", "任务等待人工确认"),
                event=message,
            )
        log_event(f"[gateway] {message_type}", message)
        await broadcast_mobile(message)
        return

    log_event("[gateway] unhandled agent message", message)


@router.websocket("/ws/agent")
async def agent_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    gateway_state.agent_ws = websocket
    print("[gateway] Agent WebSocket connected")

    try:
        while True:
            message = await websocket.receive_json()
            await handle_agent_message(message)
    except WebSocketDisconnect:
        print("[gateway] Agent WebSocket disconnected")
    except Exception as exc:
        print(f"[gateway] Agent WebSocket error: {exc}")
    finally:
        if gateway_state.agent_ws is websocket:
            await fail_busy_tasks(
                "AGENT_DISCONNECTED",
                "Agent 连接已断开，当前任务已中断",
                "Windows Agent WebSocket disconnected before task_complete",
                "请确认电脑端 Agent 已重新连接后重新发起任务",
            )
            gateway_state.agent_ws = None
            gateway_state.agent_id = None
            gateway_state.agent_status = "offline"
            gateway_state.agent_reported_status = "offline"
            gateway_state.agent_reported_task_id = None
            gateway_state.current_task_id = None
            await broadcast_mobile({"type": "agent_status", "status": "offline"})


@router.websocket("/ws/mobile")
async def mobile_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    gateway_state.mobile_clients.add(websocket)
    print("[gateway] Mobile WebSocket connected")

    await websocket.send_json(
        {
            "type": "agent_status",
            "status": "online" if gateway_state.has_agent else "offline",
            "agent_id": gateway_state.agent_id,
        }
    )

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        print("[gateway] Mobile WebSocket disconnected")
    except Exception as exc:
        print(f"[gateway] Mobile WebSocket error: {exc}")
    finally:
        gateway_state.mobile_clients.discard(websocket)
