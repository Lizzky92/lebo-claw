from __future__ import annotations

import time
import uuid
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from logger_utils import log_event
from planner.action_validator import ActionValidator
from planner.actions import PlannerAction, PlannerActionType
from planner.error_code_aliases import ErrorEnvelope, normalize_error_code
from planner.exception_planner import ExceptionPlanner, ExceptionPlannerInput
from planner.human_timeout_watcher import DEFAULT_HUMAN_CONFIRMATION_TIMEOUT_MS
from skill_dispatcher import build_skill_call
from session_manager import session_manager
from task_event_store import task_event_store


router = APIRouter()
action_validator = ActionValidator()
exception_planner = ExceptionPlanner()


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


def _event_fields(task_id: str | None, event_type: str, *, include_call_id: bool = False) -> dict[str, Any]:
    envelope = task_event_store.next_envelope(event_type, task_id=task_id, payload={})
    fields = {
        "event_id": envelope.event_id,
        "task_id": task_id,
        "session_id": envelope.session_id,
        "sequence": envelope.sequence,
        "created_at": envelope.created_at,
    }
    if include_call_id:
        fields["call_id"] = f"call-{uuid.uuid4().hex[:12]}"
    return fields


def _append_task_event(task_id: str | None, event_type: str, **payload: Any) -> None:
    event = _event_fields(task_id, event_type)
    event.update({"event_type": event_type, **payload})
    task_event_store.append(event)


def _enrich_error_payload(error: dict[str, Any] | None, message: str | None = None) -> dict[str, Any] | None:
    if not error:
        return None
    envelope = ErrorEnvelope.from_error(error, message=message)
    enriched = dict(error)
    enriched["original_error_code"] = envelope.original_error_code
    enriched["canonical_error_code"] = envelope.canonical_error_code
    return enriched


def _extract_error(message: dict[str, Any]) -> dict[str, Any] | None:
    if isinstance(message.get("error"), dict):
        return message["error"]
    observation = message.get("final_observation") or message.get("observation") or {}
    if isinstance(observation, dict) and isinstance(observation.get("error"), dict):
        return observation["error"]
    return None


def _canonical_error_code(message: dict[str, Any]) -> str | None:
    error = _extract_error(message)
    if error:
        return normalize_error_code(error.get("code") or error.get("internal_code"))
    if message.get("type") == "circuit_breaker":
        return "CIRCUIT_BREAKER"
    return None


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
    action = PlannerAction(
        PlannerActionType.DISPATCH_SKILL,
        reason="intent_dispatch",
        task_id=task_id,
        skill_name=payload.get("skill_name"),
        params=payload.get("params") or {},
    )
    validation = action_validator.validate(action)
    if not validation.allowed:
        raise RuntimeError(f"Planner action rejected: {validation.reason}")
    payload.update(_event_fields(task_id, "skill_call", include_call_id=True))
    await gateway_state.agent_ws.send_json(payload)
    gateway_state.current_task_id = task_id
    gateway_state.agent_status = "executing"
    session_manager.update_task(
        task_id,
        "DISPATCHING_TO_AGENT",
        message="任务已下发给 Windows Agent",
        event=payload,
        skill_name=payload.get("skill_name"),
        params=payload.get("params") or {},
    )
    _append_task_event(
        task_id,
        "command_dispatched",
        planner_action="DISPATCH_SKILL",
        skill_name=payload.get("skill_name"),
        masked_params=session_manager.get_task(task_id).get("masked_params") if session_manager.get_task(task_id) else {},
    )
    log_event("[gateway] dispatched skill_call", payload)
    return payload


async def send_human_response(task_id: str, selected_option: str, user_note: str = "", resume_policy: str | None = None) -> dict[str, Any]:
    if gateway_state.agent_ws is None:
        raise RuntimeError("Windows Agent 未连接")

    payload = {
        "type": "human_response",
        "selected_option": selected_option,
        "user_note": user_note,
        "resume_policy": resume_policy or ("cancel" if selected_option == "cancel" else "from_resume_point"),
    }
    payload.update(_event_fields(task_id, "human_response", include_call_id=True))
    action = PlannerAction(
        PlannerActionType.SEND_HUMAN_RESPONSE,
        reason="user_human_response",
        task_id=task_id,
        params={
            "selected_option": selected_option,
            "resume_policy": payload["resume_policy"],
            "user_note": user_note,
        },
    )
    validation = action_validator.validate(action)
    if not validation.allowed:
        raise RuntimeError(f"human_response rejected: {validation.reason}")
    await gateway_state.agent_ws.send_json(payload)
    gateway_state.agent_status = "waiting_human_confirmation" if selected_option == "cancel" else "executing"
    gateway_state.current_task_id = task_id
    if selected_option == "cancel":
        session_manager.update_task(task_id, "HUMAN_CANCELLED", message="用户取消任务", event=payload)
        next_status = "CANCELLING"
    else:
        session_manager.update_task(task_id, "HUMAN_CONFIRMED", message="用户已确认，准备恢复任务", event=payload)
        next_status = "RESUMING"
    session_manager.update_task(
        task_id,
        next_status,
        message="用户已请求取消任务，等待 Agent 确认释放" if selected_option == "cancel" else "用户已确认，正在恢复任务",
        event=payload,
    )
    _append_task_event(task_id, "human_response_sent", planner_action="SEND_HUMAN_RESPONSE", selected_option=selected_option)
    print(f"[gateway] forwarded human_response task_id={task_id} selected_option={selected_option}")
    return payload


async def send_cancel_task(task_id: str, reason: str = "task_superseded") -> dict[str, Any] | None:
    if gateway_state.agent_ws is None:
        return None
    payload = {"type": "cancel_task", "reason": reason}
    payload.update(_event_fields(task_id, "cancel_task", include_call_id=True))
    await gateway_state.agent_ws.send_json(payload)
    log_event("[gateway] dispatched cancel_task", payload)
    return payload


async def _broadcast_ask_user_for_input(task_id: str, message: str, input_schema: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "type": "ask_user_for_input",
        "input_schema": input_schema,
        "message": message,
    }
    payload.update(_event_fields(task_id, "ask_user_for_input"))
    session_manager.update_task(
        task_id,
        "WAITING_USER_INPUT",
        message=message,
        event=payload,
        waiting_input_schema=input_schema,
    )
    _append_task_event(task_id, "ask_user_for_input", planner_action="ASK_USER_FOR_INPUT")
    await broadcast_mobile(payload)
    return payload


async def _broadcast_human_confirmation_from_planner(task_id: str, action: PlannerAction, source: dict[str, Any]) -> dict[str, Any]:
    error = _extract_error(source) or {"code": action.reason, "detail": action.user_message or action.reason}
    enriched_error = _enrich_error_payload(error, action.user_message)
    observation = source.get("final_observation") or source.get("observation") or {}
    if isinstance(observation, dict):
        observation = dict(observation)
        observation["error"] = enriched_error
    payload = {
        "type": "human_confirmation_required",
        "mode": action.params.get("mode") or "manual_completion_required",
        "reason": action.reason,
        "message": action.user_message or "任务等待人工确认",
        "options": [
            {"id": "continue", "label": "我已处理，继续执行"},
            {"id": "manual_done", "label": "我已手动完成，验证结果"},
            {"id": "cancel", "label": "取消任务"},
        ],
        "resume_point": source.get("resume_point") or (source.get("pause_context") or {}).get("resume_point") or "SNAPSHOT_MAIN_WINDOW",
        "previous_safe_checkpoint": source.get("previous_safe_checkpoint") or "SNAPSHOT_MAIN_WINDOW",
        "timeout_ms": DEFAULT_HUMAN_CONFIRMATION_TIMEOUT_MS,
        "observation": observation,
    }
    payload.update(_event_fields(task_id, "human_confirmation_required"))
    session_manager.update_task(
        task_id,
        "WAITING_HUMAN_CONFIRMATION",
        message=payload["message"],
        event=payload,
        last_error=enriched_error,
        current_observation=observation,
        resume_point=payload["resume_point"],
        previous_safe_checkpoint=payload["previous_safe_checkpoint"],
        confirmation_mode=payload["mode"],
        human_confirmation_required=True,
        human_confirmation_deadline_at=time.time() + DEFAULT_HUMAN_CONFIRMATION_TIMEOUT_MS / 1000,
    )
    _append_task_event(task_id, "human_confirmation_required", planner_action="ASK_HUMAN_CONFIRMATION", canonical_error_code=normalize_error_code(error.get("code")))
    await broadcast_mobile(payload)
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
        observation = message.get("final_observation")
        if isinstance(observation, dict) and isinstance(observation.get("error"), dict):
            observation["error"] = _enrich_error_payload(observation["error"], message.get("message"))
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
                last_result=message,
                last_error=(observation or {}).get("error") if isinstance(observation, dict) else None,
                current_observation=observation if isinstance(observation, dict) else None,
                partial_success_reason=message.get("message") if status == "PARTIAL_SUCCESS" else None,
            )
            _append_task_event(
                task_id,
                "task_complete",
                to_state=status,
                canonical_error_code=_canonical_error_code(message),
                original_error_code=(_extract_error(message) or {}).get("original_error_code") or (_extract_error(message) or {}).get("code"),
            )
        log_event("[gateway] task_complete", message)
        await broadcast_mobile(message)
        return

    if message_type == "tool_result":
        task_id = message.get("task_id")
        error = _extract_error(message)
        if error:
            message["error"] = _enrich_error_payload(error, message.get("message"))
        if task_id:
            if message.get("status") in {"failed", "timeout", "error"} or message.get("error"):
                canonical = _canonical_error_code(message) or "UNKNOWN_MEETING_STATE"
                session_manager.update_task(
                    task_id,
                    "ERROR_RECEIVED",
                    message=message.get("message"),
                    event=message,
                    last_error=message.get("error"),
                    current_observation=message.get("observation"),
                )
                task = session_manager.get_task(task_id) or {}
                retry_count = int((task.get("retry_count_by_error") or {}).get(canonical, 0))
                action = exception_planner.plan(
                    ExceptionPlannerInput(
                        task=task,
                        error_code=canonical,
                        observation=message.get("observation"),
                        retry_count=retry_count,
                        user_context={},
                    )
                )
                validation = action_validator.validate(action)
                if validation.allowed and action.action_type == PlannerActionType.DISPATCH_TOOL and gateway_state.agent_ws:
                    session_manager.increment_retry(task_id, canonical)
                    tool_payload = {
                        "type": "tool_call",
                        "tool_name": action.tool_name,
                        "params": action.params,
                        "observation_level": "full",
                        "timeout_ms": 15000,
                    }
                    tool_payload.update(_event_fields(task_id, "tool_call", include_call_id=True))
                    session_manager.update_task(task_id, "RETRYING", message="Planner 正在执行一次受控恢复", event=tool_payload)
                    await gateway_state.agent_ws.send_json(tool_payload)
                    log_event("[gateway] dispatched recovery tool_call", tool_payload)
                elif action.action_type == PlannerActionType.ASK_USER_FOR_INPUT:
                    await _broadcast_ask_user_for_input(task_id, action.user_message or "请补充必要信息", action.params)
                elif action.action_type == PlannerActionType.ASK_HUMAN_CONFIRMATION:
                    await _broadcast_human_confirmation_from_planner(task_id, action, message)
                else:
                    session_manager.update_task(task_id, "FAILED", message=action.user_message or message.get("message"), event=action.to_dict())
            else:
                session_manager.update_task(
                    task_id,
                    "WAITING_AGENT_RESULT",
                    message=message.get("message"),
                    event=message,
                    last_result=message,
                    current_observation=message.get("observation"),
                )
        log_event("[gateway] tool_result", message)
        await broadcast_mobile(message)
        return

    if message_type == "circuit_breaker":
        gateway_state.agent_status = "waiting_human_confirmation"
        task_id = message.get("task_id")
        gateway_state.current_task_id = task_id
        if task_id:
            error = _extract_error(message) or {"code": "CIRCUIT_BREAKER", "detail": message.get("reason")}
            action = exception_planner.plan(
                ExceptionPlannerInput(
                    task=session_manager.get_task(task_id) or {"task_id": task_id},
                    error_code="CIRCUIT_BREAKER",
                    observation=message.get("observation"),
                    retry_count=0,
                    user_context={},
                )
            )
            await _broadcast_human_confirmation_from_planner(task_id, action, {**message, "error": error})
        log_event("[gateway] circuit_breaker", message)
        return

    if message_type in {"human_confirmation_required", "manual_completion_required"}:
        gateway_state.agent_status = "waiting_human_confirmation"
        task_id = message.get("task_id")
        gateway_state.current_task_id = task_id
        normalized_message = dict(message)
        if message_type == "manual_completion_required":
            normalized_message["type"] = "human_confirmation_required"
            normalized_message["mode"] = "manual_completion_required"
        else:
            normalized_message["mode"] = normalized_message.get("mode") or "human_confirmation_required"
        if not normalized_message.get("event_id"):
            normalized_message.update(_event_fields(task_id, "human_confirmation_required"))
        if normalized_message.get("observation", {}).get("error"):
            normalized_message["observation"]["error"] = _enrich_error_payload(
                normalized_message["observation"]["error"],
                normalized_message.get("message"),
            )
        if task_id:
            session_manager.update_task(
                task_id,
                "WAITING_HUMAN_CONFIRMATION",
                message=normalized_message.get("message", "任务等待人工确认"),
                event=normalized_message,
                current_observation=normalized_message.get("observation"),
                last_error=(normalized_message.get("observation") or {}).get("error"),
                resume_point=normalized_message.get("resume_point"),
                previous_safe_checkpoint=normalized_message.get("previous_safe_checkpoint"),
                confirmation_mode=normalized_message.get("mode"),
                human_confirmation_required=True,
                human_confirmation_deadline_at=time.time() + (normalized_message.get("timeout_ms") or DEFAULT_HUMAN_CONFIRMATION_TIMEOUT_MS) / 1000,
            )
        log_event(f"[gateway] {message_type}", message)
        await broadcast_mobile(normalized_message)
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
