from __future__ import annotations

import asyncio
import json
from typing import Any

import websockets
from websockets.exceptions import ConnectionClosed

from core import AgentCore


class AgentWebSocketClient:
    def __init__(self, gateway_url: str, core: AgentCore) -> None:
        self.gateway_url = gateway_url
        self.core = core
        self._websocket: websockets.WebSocketClientProtocol | None = None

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
                self._websocket = None
                self.core.status = "idle"
                self.core.current_task_id = None

            print(f"[agent] reconnecting in {backoff_seconds}s")
            await asyncio.sleep(backoff_seconds)
            backoff_seconds = min(backoff_seconds * 2, 60)

    async def send_json(self, payload: dict[str, Any]) -> None:
        if self._websocket is None:
            raise ConnectionError("WebSocket is not connected")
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
                await self.core.handle_skill_call(message, self.send_json)
            else:
                print(f"[agent] unsupported message ignored: {message}")

        raise ConnectionClosed(None, None)
