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
                    print(f"[agent] skill_call without task_id ignored: {message}")
                    continue

                if not self.core.reserve_task(task_id):
                    self._track_background_task(asyncio.create_task(self.core.reject_busy(message, self)))
                    continue

                start_time_perf = time.perf_counter()
                self._track_background_task(
                    asyncio.create_task(self.core.execute_reserved_skill_call(message, self, start_time_perf))
                )
            elif message.get("type") == "tool_call":
                task_id = message.get("task_id")
                if not task_id:
                    print(f"[agent] tool_call without task_id ignored: {message}")
                    continue
                if not self.core.reserve_task(task_id):
                    self._track_background_task(asyncio.create_task(self.core.reject_busy(message, self)))
                    continue
                start_time_perf = time.perf_counter()
                self._track_background_task(
                    asyncio.create_task(self.core.execute_reserved_tool_call(message, self, start_time_perf))
                )
            elif message.get("type") == "human_response":
                handled = self.core.handle_human_response(message)
                print(f"[agent] human_response handled={handled} task_id={message.get('task_id')}")
            else:
                print(f"[agent] unsupported message ignored: {message}")

        raise ConnectionClosed(None, None)

    def _track_background_task(self, task: asyncio.Task) -> None:
        self._background_tasks.add(task)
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
