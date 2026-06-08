from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from gateway import gateway_state, router, send_skill_call
from session_manager import session_manager


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(title="LEBO CLAW Phase 2 MVP")
app.include_router(router)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


class TaskRequest(BaseModel):
    user_input: str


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
