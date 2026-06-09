from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from skill_dispatcher import build_skill_call
from session_manager import session_manager


router = APIRouter()


class GatewayState:
    def __init__(self) -> None:
        self.agent_ws: WebSocket | None = None
        self.agent_id: str | None = None
        self.agent_status: str = "offline"
        self.mobile_clients: set[WebSocket] = set()

    @property
    def has_agent(self) -> bool:
        return self.agent_ws is not None


gateway_state = GatewayState()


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
    print(
        f"[gateway] dispatched {payload['skill_name']} task_id={task_id} "
        f"params={json.dumps(payload['params'], ensure_ascii=False)}"
    )
    return payload


async def send_human_response(task_id: str, selected_option: str, user_note: str = "") -> dict[str, Any]:
    if gateway_state.agent_ws is None:
        raise RuntimeError("Windows Agent 未连接")

    payload = {
        "type": "human_response",
        "task_id": task_id,
        "selected_option": selected_option,
        "user_note": user_note,
        "resume_policy": "cancel" if selected_option == "cancel" else "from_resume_point",
    }
    await gateway_state.agent_ws.send_json(payload)
    print(f"[gateway] forwarded human_response task_id={task_id} selected_option={selected_option}")
    return payload


async def handle_agent_message(message: dict[str, Any]) -> None:
    message_type = message.get("type")

    if message_type == "register":
        gateway_state.agent_id = message.get("agent_id")
        gateway_state.agent_status = "online"
        print(f"[gateway] Agent register: {json.dumps(message, ensure_ascii=False)}")
        await broadcast_mobile(
            {
                "type": "agent_status",
                "status": "online",
                "agent_id": gateway_state.agent_id,
            }
        )
        return

    if message_type == "heartbeat":
        gateway_state.agent_status = message.get("status", "online")
        print(f"[gateway] heartbeat: {json.dumps(message, ensure_ascii=False)}")
        return

    if message_type == "step_update":
        task_id = message.get("task_id")
        if task_id:
            session_manager.update_task(
                task_id,
                "RUNNING",
                message=message.get("message"),
                event=message,
            )
        print(f"[gateway] step_update: {json.dumps(message, ensure_ascii=False)}")
        await broadcast_mobile(message)
        return

    if message_type == "task_complete":
        task_id = message.get("task_id")
        status = "COMPLETED" if message.get("status") == "success" else "FAILED"
        if task_id:
            session_manager.update_task(
                task_id,
                status,
                message=message.get("message"),
                event=message,
            )
        print(f"[gateway] task_complete: {json.dumps(message, ensure_ascii=False)}")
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
        print(f"[gateway] tool_result: {json.dumps(message, ensure_ascii=False)}")
        await broadcast_mobile(message)
        return

    if message_type == "circuit_breaker":
        task_id = message.get("task_id")
        if task_id:
            session_manager.update_task(
                task_id,
                "WAITING_HUMAN_CONFIRMATION",
                message=message.get("reason", "任务已触发熔断，等待人工确认"),
                event=message,
            )
        await broadcast_mobile(message)
        return

    if message_type == "human_confirmation_required":
        task_id = message.get("task_id")
        if task_id:
            session_manager.update_task(
                task_id,
                "WAITING_HUMAN_CONFIRMATION",
                message=message.get("message", "任务等待人工确认"),
                event=message,
            )
        print(f"[gateway] human_confirmation_required: {json.dumps(message, ensure_ascii=False)}")
        await broadcast_mobile(message)
        return

    print(f"[gateway] unhandled agent message: {json.dumps(message, ensure_ascii=False)}")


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
            gateway_state.agent_ws = None
            gateway_state.agent_id = None
            gateway_state.agent_status = "offline"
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
