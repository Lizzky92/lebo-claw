from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from gateway import _broadcast_ask_user_for_input, cancel_current_task_for_debug, gateway_state, reconcile_idle_agent_state, router, send_cancel_task, send_human_response, send_skill_call
from intent_parser import validate_meeting_code
from planner.actions import PlannerActionType
from planner.exception_planner import meeting_code_input_schema
from planner.planner import Phase7Planner
from skill_dispatcher import build_skill_call
from session_manager import session_manager
from task_state import TaskState


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(title="LEBO CLAW Phase 7 MVP")
app.include_router(router)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
phase7_planner = Phase7Planner()


class TaskRequest(BaseModel):
    user_input: str


class HumanResponseRequest(BaseModel):
    task_id: str
    selected_option: str
    resume_policy: str = "from_resume_point"
    user_note: str = ""


class UserInputProvidedRequest(BaseModel):
    task_id: str
    field: str
    value: str


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict[str, object]:
    return {
        "ok": True,
        "agent_online": gateway_state.has_agent,
        "agent_id": gateway_state.agent_id,
    }


@app.post("/api/task")
async def create_task(request: TaskRequest) -> Any:
    user_input = request.user_input.strip()
    if not user_input:
        raise HTTPException(status_code=400, detail="user_input 不能为空")

    await reconcile_idle_agent_state("api_task_preflight")
    busy_task = session_manager.get_busy_task()
    if busy_task:
        planned = phase7_planner.plan_user_message(task=busy_task, user_text=user_input)
        if planned and planned.action_type == PlannerActionType.SEND_HUMAN_RESPONSE:
            if not gateway_state.has_agent:
                return JSONResponse(status_code=503, content={"ok": False, "message": "Windows Agent 未连接"})
            payload = await send_human_response(
                busy_task["task_id"],
                planned.params["selected_option"],
                planned.params.get("user_note", user_input),
                planned.params.get("resume_policy"),
            )
            return {"ok": True, "task_id": busy_task["task_id"], "message": "已发送人工确认响应", "action": payload}
        if planned and planned.action_type == PlannerActionType.DISPATCH_SKILL and busy_task.get("status") == TaskState.WAITING_USER_INPUT.value:
            return await _continue_waiting_input_task(busy_task, planned.params.get("field"), planned.params.get("value"))
        if planned and planned.action_type == PlannerActionType.MARK_SUPERSEDED:
            old_task_id = busy_task["task_id"]
            session_manager.update_task(old_task_id, "SUPERSEDED", message="用户输入了新的互斥目标，旧任务已被替代")
            await send_cancel_task(old_task_id, reason="superseded_by_new_user_goal")
            busy_task = None

    if (gateway_state.agent_status in {"executing", "waiting_human_confirmation"} or busy_task) and busy_task:
        current_state = gateway_state.agent_status
        if busy_task and busy_task.get("status") == "WAITING_HUMAN_CONFIRMATION":
            current_state = "waiting_human_confirmation"
        elif busy_task and current_state not in {"executing", "waiting_human_confirmation"}:
            current_state = "executing"
        return JSONResponse(
            status_code=409,
            content={
                "success": False,
                "error": {
                    "code": "AGENT_BUSY",
                    "detail": "当前任务正在执行或等待人工确认",
                    "suggestion": "请先完成当前任务，点击继续执行或取消任务",
                },
                "current_task_id": (busy_task or {}).get("task_id"),
                "current_state": current_state,
                "agent_reported_status": gateway_state.agent_reported_status,
                "agent_reported_task_id": gateway_state.agent_reported_task_id,
            },
        )

    task = session_manager.create_task(user_input)
    task_id = task["task_id"]
    session_manager.update_task(task_id, "INTENT_PARSING", message="正在解析任务意图")
    skill_call_preview = build_skill_call(task_id, user_input)
    session_manager.update_task(
        task_id,
        "INTENT_PARSED",
        message="任务意图已解析",
        skill_name=skill_call_preview["skill_name"],
        params=skill_call_preview.get("params") or {},
    )

    if _needs_meeting_code_input(skill_call_preview):
        schema = meeting_code_input_schema()
        event = await _broadcast_ask_user_for_input(task_id, "你想加入腾讯会议，但还没有提供有效会议码。请补充会议码。", schema)
        return {
            "ok": True,
            "task_id": task_id,
            "status": "WAITING_USER_INPUT",
            "message": event["message"],
            "input_schema": schema,
        }

    if not gateway_state.has_agent:
        session_manager.update_task(task_id, "FAILED", message="Windows Agent 未连接")
        return JSONResponse(
            status_code=503,
            content={"ok": False, "message": "Windows Agent 未连接"},
        )
    session_manager.update_task(task_id, "SKILL_SELECTED", message="已选择 Skill")

    try:
        skill_call = await send_skill_call(task_id, user_input)
    except Exception as exc:
        session_manager.update_task(task_id, "FAILED", message="任务下发失败")
        return JSONResponse(
            status_code=503,
            content={"ok": False, "message": f"Windows Agent 未连接: {exc}"},
        )

    session_manager.update_task(task_id, "DISPATCHING_TO_AGENT", message="任务已创建，已下发给 Windows Agent")
    return {
        "ok": True,
        "task_id": task_id,
        "skill_name": skill_call["skill_name"],
        "message": "任务已创建，已下发给 Windows Agent",
    }


@app.post("/api/human_response")
async def human_response(request: HumanResponseRequest) -> Any:
    if request.selected_option not in {"continue", "cancel", "manual_done"}:
        raise HTTPException(status_code=400, detail="selected_option 仅支持 continue、cancel 或 manual_done")
    if not gateway_state.has_agent:
        return JSONResponse(status_code=503, content={"ok": False, "message": "Windows Agent 未连接"})
    task = session_manager.get_task(request.task_id)
    if task is None:
        return JSONResponse(
            status_code=404,
            content={"ok": False, "message": "任务不存在或已释放"},
        )
    if task.get("status") != "WAITING_HUMAN_CONFIRMATION":
        return JSONResponse(
            status_code=409,
            content={
                "ok": False,
                "message": "当前任务不在等待人工确认状态，已忽略重复操作",
                "current_state": task.get("status"),
            },
        )

    payload = await send_human_response(request.task_id, request.selected_option, request.user_note, request.resume_policy)
    return {"ok": True, "message": "人工确认已发送" if request.selected_option != "cancel" else "取消请求已发送，正在释放任务"}


@app.post("/api/user_input_provided")
async def user_input_provided(request: UserInputProvidedRequest) -> Any:
    task = session_manager.get_task(request.task_id)
    if task is None:
        return JSONResponse(status_code=404, content={"ok": False, "message": "任务不存在"})
    if task.get("status") != TaskState.WAITING_USER_INPUT.value:
        return JSONResponse(
            status_code=409,
            content={"ok": False, "message": "当前任务不在等待补参状态", "current_state": task.get("status")},
        )
    return await _continue_waiting_input_task(task, request.field, request.value)


@app.post("/api/task/cancel_current")
async def cancel_current_task() -> Any:
    result = await cancel_current_task_for_debug()
    return {"ok": True, **result}


def _needs_meeting_code_input(skill_call: dict[str, Any]) -> bool:
    if skill_call.get("skill_name") != "Meeting_Join_Skill":
        return False
    meeting_code = (skill_call.get("params") or {}).get("meeting_code")
    valid, _warning = validate_meeting_code(meeting_code)
    return not valid


async def _continue_waiting_input_task(task: dict[str, Any], field: str | None, value: str | None) -> Any:
    if field != "meeting_code":
        return JSONResponse(status_code=400, content={"ok": False, "message": "当前仅支持补充会议码"})
    valid, warning = validate_meeting_code(value)
    if not valid:
        return JSONResponse(
            status_code=400,
            content={
                "ok": False,
                "error": {"code": "INVALID_MEETING_CODE", "detail": "会议码必须是 4-15 位数字"},
            },
        )
    if not gateway_state.has_agent:
        return JSONResponse(status_code=503, content={"ok": False, "message": "Windows Agent 未连接"})
    task_id = task["task_id"]
    params = {**(task.get("params") or {}), "meeting_code": value, "warning": warning}
    session_manager.update_task(task_id, "INTENT_PARSED", message="已收到补充会议码", params=params)
    session_manager.update_task(task_id, "SKILL_SELECTED", message="已选择 Meeting_Join_Skill", skill_name="Meeting_Join_Skill", params=params)
    user_text = f"加入腾讯会议，会议码{value}"
    skill_call = await send_skill_call(task_id, user_text)
    return {
        "ok": True,
        "task_id": task_id,
        "skill_name": skill_call["skill_name"],
        "message": "已收到会议码，任务已下发给 Windows Agent",
    }
