# LEBO CLAW / 龙虾脑 Phase 1 MVP

LEBO CLAW / 龙虾脑 是一个跨屏 AI 电脑助手 Demo。Phase 1 只实现通信闭环：手机网页端创建任务，后端下发 `Dummy_Skill`，Windows Agent 模拟执行并回传实时状态。

## 架构说明

- 手机网页端：输入任务、展示 Agent 状态、展示任务时间线。
- 后端云端大脑：维护内存任务状态，通过 WebSocket 路由 Agent 和手机端消息。
- Windows Agent：轻量无状态执行端，只接收 `skill_call`，执行 `Dummy_Skill` 模拟步骤并回传结果。

本阶段不包含 LLM、ReAct、真实腾讯会议控制、真实浏览器控制、Playwright、pywinauto、UIAutomation 或数据库。

## 目录结构

```text
lebo-claw/
├── backend/
│   ├── app.py
│   ├── gateway.py
│   └── session_manager.py
├── agent/
│   ├── agent.py
│   ├── core.py
│   └── websocket_client.py
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── style.css
├── requirements.txt
└── README.md
```

## 安装依赖

```bash
cd lebo-claw
pip install -r requirements.txt
```

## 启动后端

```bash
cd backend
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

## 启动 Agent

另开一个终端：

```bash
cd agent
python agent.py --gateway ws://127.0.0.1:8000/ws/agent
```

## 手机访问方式

在 Windows 电脑上执行：

```bash
ipconfig
```

找到本机局域网 IP，然后在手机浏览器打开：

```text
http://电脑局域网IP:8000
```

前端 WebSocket 会通过 `window.location` 动态连接 `/ws/mobile`，不会写死 `localhost`。

## Phase 1 验收步骤

1. 启动后端并打开 `http://127.0.0.1:8000`。
2. 未启动 Agent 时发送任务，页面应提示“Windows Agent 未连接，请先启动 Agent”。
3. 启动 Agent，后端日志应看到 Agent `register`。
4. 后端日志应每 10 秒看到 `heartbeat`。
5. 手机网页端应显示 Windows Agent 已连接。
6. 输入任意任务并发送，后端应下发 `Dummy_Skill`。
7. Agent 日志应看到收到 `skill_call`。
8. Agent 回传 `step_update`，手机网页端时间线实时追加“已收到指令，模拟执行中”。
9. Agent 回传 `task_complete`，手机网页端展示“模拟任务已完成”。
10. 停止 Agent 后，手机网页端应收到 Agent 离线状态；Agent 重新启动后会自动连接。

## 当前已实现能力

- `POST /api/task` 创建任务，`task_id` 使用 UUID4 动态生成。
- `/ws/agent` 接收 Agent 注册、心跳、步骤更新和完成事件。
- `/ws/mobile` 广播 Agent 在线/离线状态和任务事件。
- 后端收到 `step_update` 和 `task_complete` 后同步更新内存任务状态。
- Agent 使用 `asyncio.gather` 并发运行心跳循环和消息接收循环。
- Agent 使用 `await asyncio.sleep()` 模拟执行并支持断线后指数退避重连。
- 移动端优先前端页面，主色使用克兰因蓝。

## 当前未实现能力

- 真实腾讯会议控制。
- 真实浏览器播放视频。
- Playwright、pywinauto、UIAutomation。
- `desktop_snapshot`、`browser_snapshot`、`desktop_find_control`。
- 坐标点击、shell 执行、密码自动输入。
- LLM、ReAct、长期记忆、复杂任务规划。
- 数据库、多租户、登录系统、运营看板。

## Phase 2 建议

- 增加截图与 observation 协议：`minimal`、`light`、`full`。
- 增加任务取消消息与 Agent 中断点。
- 增加基础任务列表接口，方便手机端刷新后恢复时间线。
- 在保持 Agent 轻量无状态的前提下，逐步接入真实 Tool 层。
