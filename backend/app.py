from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from gateway import gateway_state, router, send_human_response, send_skill_call
from session_manager import session_manager


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(title="LEBO CLAW Phase 5 MVP")
app.include_router(router)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


class TaskRequest(BaseModel):
    user_input: str


class HumanResponseRequest(BaseModel):
    task_id: str
    selected_option: str
    user_note: str = ""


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

    if not gateway_state.has_agent:
        return JSONResponse(
            status_code=503,
            content={"ok": False, "message": "Windows Agent 未连接"},
        )

    task = session_manager.create_task(user_input)
    task_id = task["task_id"]
    session_manager.update_task(task_id, "DISPATCHING_TO_AGENT", message="任务正在下发给 Windows Agent")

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
    if request.selected_option not in {"continue", "cancel"}:
        raise HTTPException(status_code=400, detail="selected_option 仅支持 continue 或 cancel")
    if not gateway_state.has_agent:
        return JSONResponse(status_code=503, content={"ok": False, "message": "Windows Agent 未连接"})

    payload = await send_human_response(request.task_id, request.selected_option, request.user_note)
    session_manager.update_task(
        request.task_id,
        "RESUMING" if request.selected_option == "continue" else "CANCELLED",
        message="已收到人工确认",
        event=payload,
    )
    return {"ok": True, "message": "人工确认已发送"}
