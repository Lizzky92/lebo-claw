from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import websockets
from websockets.exceptions import ConnectionClosed

from core import AgentCore


class AgentWebSocketClient:
    def __init__(self, gateway_url: str, core: AgentCore) -> None:
        self.gateway_url = gateway_url
        self.core = core
        self._websocket: websockets.WebSocketClientProtocol | None = None
        self._send_lock = asyncio.Lock()
        self._background_tasks: set[asyncio.Task] = set()
        self._tasks_by_task_id: dict[str, asyncio.Task] = {}

    async def run_forever(self) -> None:
        backoff_seconds = 1
        while True:
            try:
                print(f"[agent] connecting to {self.gateway_url}")
                async with websockets.connect(self.gateway_url) as websocket:
                    self._websocket = websocket
                    await self.send_json(self.core.build_register_message())
                    print("[agent] register sent")

                    backoff_seconds = 1
                    await asyncio.gather(
                        self.send_heartbeat_loop(),
                        self.receive_message_loop(),
                    )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(f"[agent] connection lost: {exc}")
            finally:
                await self._cancel_background_tasks()
                self._websocket = None
                self.core.status = "idle"
                self.core.current_task_id = None

            print(f"[agent] reconnecting in {backoff_seconds}s")
            await asyncio.sleep(backoff_seconds)
            backoff_seconds = min(backoff_seconds * 2, 60)

    async def send_json(self, payload: dict[str, Any]) -> None:
        if self._websocket is None:
            raise ConnectionError("WebSocket is not connected")
        async with self._send_lock:
            await self._websocket.send(json.dumps(payload, ensure_ascii=False))

    async def send_heartbeat_loop(self) -> None:
        while True:
            await self.send_json(self.core.build_heartbeat_message())
            print(f"[agent] heartbeat sent status={self.core.status}")
            await asyncio.sleep(10)

    async def receive_message_loop(self) -> None:
        if self._websocket is None:
            raise ConnectionError("WebSocket is not connected")

        async for raw_message in self._websocket:
            try:
                message = json.loads(raw_message)
            except json.JSONDecodeError:
                print(f"[agent] invalid JSON ignored: {raw_message}")
                continue

            if message.get("type") == "skill_call":
                task_id = message.get("task_id")
                if not task_id:
                    await self._send_protocol_error(message, "skill_call missing task_id")
                    continue
                should_execute, cached = self.core.begin_call(message.get("call_id"))
                if not should_execute:
                    if cached:
                        await self.send_json(cached)
                    continue

                if not self.core.reserve_task(task_id):
                    self.core.finish_call(message.get("call_id"))
                    self._track_background_task(asyncio.create_task(self.core.reject_busy(message, self)))
                    continue

                start_time_perf = time.perf_counter()
                self._track_background_task(
                    asyncio.create_task(self.core.execute_reserved_skill_call(message, self, start_time_perf)),
                    task_id=task_id,
                )
            elif message.get("type") == "tool_call":
                task_id = message.get("task_id")
                if not task_id:
                    await self._send_protocol_error(message, "tool_call missing task_id")
                    continue
                should_execute, cached = self.core.begin_call(message.get("call_id"))
                if not should_execute:
                    if cached:
                        await self.send_json(cached)
                    continue
                if not self.core.reserve_task(task_id):
                    self.core.finish_call(message.get("call_id"))
                    self._track_background_task(asyncio.create_task(self.core.reject_busy(message, self)))
                    continue
                start_time_perf = time.perf_counter()
                self._track_background_task(
                    asyncio.create_task(self.core.execute_reserved_tool_call(message, self, start_time_perf)),
                    task_id=task_id,
                )
            elif message.get("type") == "human_response":
                handled = self.core.handle_human_response(message)
                print(f"[agent] human_response handled={handled} task_id={message.get('task_id')}")
            elif message.get("type") in {"cancel_task", "release_task"}:
                task_id = message.get("task_id")
                if not task_id:
                    await self._send_protocol_error(message, f"{message.get('type')} missing task_id")
                    continue
                task = self._tasks_by_task_id.pop(task_id, None)
                if task is not None and not task.done():
                    task.cancel()
                handled = self.core.handle_cancel_task(message)
                await self.send_json(
                    {
                        "type": "task_complete",
                        "task_id": task_id,
                        "call_id": message.get("call_id"),
                        "status": "cancelled",
                        "message": "任务已取消，Agent 已释放当前 task",
                        "timestamp": int(time.time() * 1000),
                    }
                )
                print(f"[agent] cancel_task handled={handled} task_id={task_id}")
            else:
                print(f"[agent] unsupported message ignored: {message}")

        raise ConnectionClosed(None, None)

    def _track_background_task(self, task: asyncio.Task, task_id: str | None = None) -> None:
        self._background_tasks.add(task)
        if task_id:
            self._tasks_by_task_id[task_id] = task
            task.add_done_callback(lambda _task, tracked_task_id=task_id: self._tasks_by_task_id.pop(tracked_task_id, None))
        task.add_done_callback(self._background_tasks.discard)
        task.add_done_callback(self._log_background_task_result)

    async def _cancel_background_tasks(self) -> None:
        if not self._background_tasks:
            return
        tasks = list(self._background_tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._background_tasks.clear()

    def _log_background_task_result(self, task: asyncio.Task) -> None:
        try:
            task.result()
        except asyncio.CancelledError:
            return
        except Exception as exc:
            print(f"[agent] background skill task failed: {exc}")

    async def _send_protocol_error(self, message: dict[str, Any], detail: str) -> None:
        await self.send_json(
            {
                "type": "tool_result",
                "task_id": message.get("task_id"),
                "call_id": message.get("call_id"),
                "tool_name": message.get("tool_name") or message.get("skill_name") or message.get("type"),
                "status": "failed",
                "message": "Agent 拒绝执行无效 command",
                "data": {},
                "error": {
                    "code": "PROTOCOL_ERROR",
                    "detail": detail,
                    "suggestion": "TASK_CREATED 之后的 command 必须包含 task_id 和幂等字段",
                },
                "timestamp": int(time.time() * 1000),
            }
        )
