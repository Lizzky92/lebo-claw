from __future__ import annotations

import argparse
import asyncio

from core import AgentCore
from websocket_client import AgentWebSocketClient


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="LEBO CLAW Phase 1 Windows Agent")
    parser.add_argument(
        "--gateway",
        required=True,
        help="Cloud gateway WebSocket URL, for example ws://127.0.0.1:8000/ws/agent",
    )
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    core = AgentCore()
    client = AgentWebSocketClient(args.gateway, core)
    await client.run_forever()


if __name__ == "__main__":
    asyncio.run(main())
