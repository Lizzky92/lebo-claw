# PHASE1_TASK.md — LEBO CLAW / 龙虾脑 Windows Agent MVP

## Phase 1：通信闭环

你现在是资深 Python 全栈工程师。我们需要开发一个跨屏 AI 电脑助手 MVP。

项目采用“云端大脑 + 本地手脚”架构：

- 云端负责任务状态机、任务调度、异常分支决策，后续可接入 LLM。
- Windows Agent 只负责观察和执行，是轻量无状态运行时。
- 手机网页端负责用户输入、状态展示、步骤反馈和人工确认。

请严格按照本文件要求，生成 **Phase 1：通信闭环** 的基础工程代码。

本阶段不要实现真实 Playwright、UIAutomation、腾讯会议控制、浏览器控制，也不要实现真正 Skill。Phase 1 只做通信闭环和 `Dummy_Skill` 模拟执行。

---

## 一、绝对红线

违反以下规则将导致后续重构：

1. **Agent 端严禁包含任何 LLM 推理、ReAct 循环或长期记忆逻辑。**  
   Agent 只是接收指令、执行工具、回传结果的无状态运行时。

2. **Skill 内部严禁调用 `desktop_find_control`。**  
   后续真实 Skill 只能依赖 `desktop_snapshot` 返回的 `ref_map` 提取 `ref`，然后调用 `desktop_click_ref` / `desktop_type_ref` 等工具执行。

3. **`circuit_breaker` 是硬熔断事件。**  
   云端收到后必须直接进入：

   ```text
   CIRCUIT_BREAK_DETECTED → WAITING_HUMAN_CONFIRMATION
   ```

   绝不进入 LLM 自动重试循环。

4. **本阶段不要写真实桌面自动化。**  
   禁止实现坐标点击、`shell_exec`、密码自动输入、真实腾讯会议控制、真实浏览器控制。

---

## 二、Phase 1 目标

打通以下链路：

```text
手机网页端
  → POST /api/task 创建任务
  → 云端保存 task
  → 云端通过 WebSocket 下发 Dummy_Skill 给 Windows Agent
  → Agent 收到 skill_call
  → Agent 回传 step_update
  → Agent 回传 task_complete
  → 云端转发给手机网页端
  → 手机网页端实时展示状态
```

验收结果：

用户打开手机网页，输入一句任务指令，点击发送后，页面能看到：

1. 任务已创建
2. Windows Agent 已收到任务
3. 模拟步骤已执行
4. 模拟任务已完成

---

## 三、推荐目录结构

请在 `lebo-claw/` 下生成代码：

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

说明：

| 文件 | 说明 |
|---|---|
| `backend/app.py` | FastAPI 主入口，挂载路由、WebSocket 和静态页面 |
| `backend/gateway.py` | 处理 Agent WebSocket、Mobile WebSocket、注册、心跳、消息路由 |
| `backend/session_manager.py` | 简单内存会话管理，保存 task 状态 |
| `agent/agent.py` | Agent 启动入口 |
| `agent/core.py` | Agent Core 状态机 |
| `agent/websocket_client.py` | 处理与云端的 WebSocket 连接、断线重连、心跳发送 |
| `frontend/index.html` | 手机端页面 |
| `frontend/app.js` | 连接云端，发送指令，接收状态 |
| `frontend/style.css` | 基础样式，极简主义，主色使用克兰因蓝 |

---

## 四、核心通信协议

请严格遵循以下 JSON 格式。

### 4.0 通信协议补充说明

1. `task_id` 必须由后端使用 UUID4 动态生成，推荐格式：`task-` + `uuid.uuid4().hex[:8]`，禁止写死为 `task-001`。
2. `timestamp` 必须使用当前 Unix 时间戳：
   - `heartbeat.timestamp` 使用秒级整数：`int(time.time())`。
   - `step_update.timestamp` 使用毫秒级整数：`int(time.time() * 1000)`，与本文档示例保持一致。
3. 所有 WebSocket 通信的 JSON 字段名必须与本文档完全一致，严禁擅自将下划线字段改成驼峰，或将驼峰字段改成下划线。
4. 本文档中的 `task-001` 仅为协议示例值，不允许作为实际运行时固定值。


### 4.1 Agent → Cloud：注册

```json
{
  "type": "register",
  "agent_id": "win-agent-001",
  "hostname": "DESKTOP-ABC",
  "os_version": "Windows 11",
  "agent_version": "1.2.2",
  "capabilities": {
    "skills": [],
    "tools": [],
    "max_steps_per_task": 20
  }
}
```

### 4.2 Agent → Cloud：心跳，每 10 秒

```json
{
  "type": "heartbeat",
  "agent_id": "win-agent-001",
  "status": "idle",
  "active_window_title": "",
  "current_task_id": null,
  "timestamp": 1717891200
}
```

### 4.3 Cloud → Agent：模拟 skill_call

```json
{
  "type": "skill_call",
  "task_id": "task-001",
  "skill_name": "Dummy_Skill",
  "params": {},
  "observation_level": "light",
  "timeout_ms": 60000
}
```

### 4.4 Agent → Cloud：step_update

```json
{
  "type": "step_update",
  "task_id": "task-001",
  "skill_name": "Dummy_Skill",
  "step_index": 1,
  "step_name": "模拟步骤",
  "status": "done",
  "message": "已收到指令，模拟执行中",
  "screenshot_thumbnail": null,
  "progress": {
    "current_step": 1,
    "estimated_total_steps": 1,
    "percentage": 100
  },
  "timestamp": 1717891234567
}
```

### 4.5 Agent → Cloud：task_complete

```json
{
  "type": "task_complete",
  "task_id": "task-001",
  "skill_name": "Dummy_Skill",
  "status": "success",
  "message": "模拟任务已完成",
  "final_observation": {
    "screenshot_thumbnail": null,
    "active_window_title": ""
  },
  "total_steps": 1,
  "total_duration_ms": 1000
}
```

---

## 五、Backend 实现要求

技术栈：

- FastAPI
- WebSocket
- 内存态 Session Manager
- 不需要数据库

### 5.1 HTTP 接口

实现：

```text
POST /api/task
```

请求体：

```json
{
  "user_input": "帮我创建一个腾讯会议"
}
```

处理逻辑：

1. 创建 `task_id`。
2. 保存 task 状态为 `TASK_CREATED`。
3. Phase 1 只支持一个在线 Agent。
4. 如果当前没有 Agent 在线，返回 HTTP 503：

   ```json
   {
     "ok": false,
     "message": "Windows Agent 未连接"
   }
   ```

5. 如果有 Agent 在线，生成 `Dummy_Skill` 的 `skill_call`，通过 Agent WebSocket 下发。
6. 返回：

   ```json
   {
     "ok": true,
     "task_id": "task-001",
     "message": "任务已创建，已下发给 Windows Agent"
   }
   ```

### 5.2 Agent WebSocket

路径：

```text
/ws/agent
```

能力：

1. 接收 Agent 连接。
2. 处理 `register`。
3. 处理 `heartbeat`。
4. 接收 Agent 上报的 `step_update`。
5. 接收 Agent 上报的 `task_complete`。
6. 【重要】收到 Agent 上报的 `step_update` 后，必须调用 `session_manager.update_task(task_id, new_status)` 更新内存中的 task 状态，例如更新为 `STEP_DONE` 或 `EXECUTING`。
7. 【重要】收到 Agent 上报的 `task_complete` 后，必须调用 `session_manager.update_task(task_id, new_status)` 更新内存中的 task 状态，例如成功时更新为 `TASK_COMPLETED`，失败时更新为 `TASK_FAILED`。
8. 将 `step_update` 和 `task_complete` 实时广播给所有 Mobile WebSocket。
9. 打印关键日志。

### 5.3 Mobile WebSocket

路径：

```text
/ws/mobile
```

能力：

1. 接收手机网页连接。
2. 后端收到 Agent 的 `step_update`、`task_complete` 后，广播给手机端。
3. 手机端断开不影响 Agent。
4. Agent `register` 成功后，后端应向所有 Mobile WebSocket 广播 Agent 在线状态：

   ```json
   {
     "type": "agent_status",
     "status": "online",
     "agent_id": "win-agent-001"
   }
   ```

5. Agent WebSocket 断开后，后端应向所有 Mobile WebSocket 广播 Agent 离线状态：

   ```json
   {
     "type": "agent_status",
     "status": "offline"
   }
   ```

### 5.4 静态文件

挂载 `frontend/` 目录为静态文件。

注意：`backend/app.py` 运行目录可能是 `backend/`，所以挂载 `frontend` 时必须使用：

```python
Path(__file__).resolve().parent.parent / "frontend"
```

不要写死：

```python
StaticFiles(directory="frontend")
```

`/` 路由返回 `frontend/index.html`。

### 5.5 后端导入方式兼容要求

README 中要求使用以下方式启动后端：

```bash
cd backend
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

因此，`backend/` 内部模块导入必须兼容该启动方式。推荐使用同级绝对导入：

```python
from gateway import ...
from session_manager import ...
```

不要使用会导致 `cd backend && uvicorn app:app` 启动失败的包相对导入，例如：

```python
from .gateway import ...
```

---

## 六、Windows Agent 实现要求

技术栈：

- Python
- websockets
- argparse
- asyncio

### 6.1 启动参数

支持：

```bash
python agent.py --gateway ws://127.0.0.1:8000/ws/agent
```

### 6.2 连接与重连与主循环

1. 启动后连接云端。
2. 连接成功后发送 `register`。
3. 连接成功后，必须使用 `asyncio.gather` 并发运行以下协程：
   - `send_heartbeat_loop()`：每 10 秒发送心跳。
   - `receive_message_loop()`：主循环接收 WebSocket 消息。
4. 任何断开连接、心跳发送失败、接收循环异常，都应退出当前连接上下文并触发重连逻辑。
5. 如果断开，按指数退避重连：
   - 1s
   - 2s
   - 4s
   - 8s
   - 最大 60s
6. 严禁因为 `receive_message_loop()` 阻塞而导致 `send_heartbeat_loop()` 停止发送心跳。

### 6.3 心跳

1. 后台协程每 10 秒发送 `heartbeat`。
2. `heartbeat` 中包含当前 Agent 状态：
   - `idle`
   - `executing`
   - `waiting_human`
   - `failed`

### 6.4 指令接收

主循环接收 WebSocket 消息。

如果收到：

```json
{
  "type": "skill_call",
  "skill_name": "Dummy_Skill"
}
```

则执行模拟逻辑：

1. Agent 状态改为 `executing`。
2. 打印日志。
3. 使用 `await asyncio.sleep(0.5)` 模拟耗时，严禁使用 `time.sleep()` 阻塞事件循环。
4. 回传一条 `step_update`。
5. 再次使用 `await asyncio.sleep(0.5)` 模拟耗时，保证后续真实任务可以被取消或中断。
6. 回传一条 `task_complete`。
7. Agent 状态恢复为 `idle`。

### 6.5 Agent Core

`core.py` 中定义最小 Agent Core：

- `agent_id`
- `hostname`
- `os_version`
- `status`
- `current_task_id`
- `capabilities`
- `build_register_message()`
- `build_heartbeat_message()`
- `handle_skill_call()`

不要在 Agent Core 中写：

- LLM
- ReAct
- 长期记忆
- 任务规划
- 用户意图理解

---

## 七、Frontend 实现要求

页面要简单、能跑、适合手机访问。

### 7.1 UI 元素

1. 标题：`LEBO CLAW / 龙虾脑`
2. 输入框：输入自然语言任务
3. 发送按钮
4. 状态区域
5. Agent 连接状态展示
6. 任务时间线展示

### 7.2 交互逻辑

1. 页面加载后动态连接 WebSocket，禁止写死 IP、`localhost` 或 `127.0.0.1`，必须使用 `window.location` 动态拼接，并兼容 `http/https`：

   ```javascript
   const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
   const wsUrl = `${wsProtocol}//${window.location.host}/ws/mobile`;
   // 连接 wsUrl
   ```

2. 点击发送按钮后：

   ```text
   POST /api/task
   ```

3. POST 成功后，立即在状态区展示：

   ```text
   任务已创建，等待 Windows Agent 执行
   ```

   同时必须立即向任务时间线追加一条本地事件：

   ```text
   任务已创建，已下发给 Windows Agent
   ```

4. 如果返回 503，展示：

   ```text
   Windows Agent 未连接，请先启动 Agent
   ```

5. 收到 `step_update` 后，把 `message` 追加到时间线。
6. 收到 `task_complete` 后，展示任务完成状态。

### 7.3 UI 风格

- 极简主义
- 主色使用克兰因蓝
- 移动端优先
- 不要复杂动画

---

## 八、requirements.txt

请包含，并锁定主版本范围，避免依赖大版本不兼容：

```text
fastapi>=0.100.0,<1.0.0
uvicorn[standard]>=0.23.0
websockets>=11.0,<13.0
jinja2>=3.1.2
python-dotenv>=1.0.0
```

---

## 九、启动命令

请在 `README.md` 中写清楚以下命令。

### 9.1 安装依赖

```bash
cd lebo-claw
pip install -r requirements.txt
```

### 9.2 启动后端

```bash
cd backend
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

### 9.3 启动 Agent

另开一个终端：

```bash
cd agent
python agent.py --gateway ws://127.0.0.1:8000/ws/agent
```

### 9.4 手机访问

在 Windows 电脑上执行：

```bash
ipconfig
```

找到本机局域网 IP，然后在手机浏览器打开：

```text
http://电脑局域网IP:8000
```

---

## 十、验收标准

代码生成完成后，必须满足：

1. 后端能启动。
2. 前端页面能打开。
3. Agent 能连接后端。
4. 后端日志能看到 Agent `register`。
5. 后端日志能持续看到 `heartbeat`。
6. 前端输入任务并点击发送后，后端能下发 `Dummy_Skill`。
7. Agent 能收到 `skill_call`。
8. Agent 能回传 `step_update`。
9. Agent 能回传 `task_complete`。
10. 手机网页端能实时展示 `step_update` 和 `task_complete`。
11. 没有 Agent 在线时，前端能提示“Windows Agent 未连接”。
12. Agent 断线后能自动重连。

---

## 十一、README.md 要求

请生成 `README.md`，包含：

1. 项目简介
2. 架构说明
3. 目录结构
4. 安装依赖
5. 启动后端
6. 启动 Agent
7. 手机访问方式
8. Phase 1 验收步骤
9. 当前已实现能力
10. 当前未实现能力
11. Phase 2 建议

---

## 十二、本次不要做的事情

本次 Phase 1 禁止实现：

1. 真实腾讯会议控制
2. 真实浏览器播放视频
3. Playwright
4. pywinauto
5. UIAutomation
6. `desktop_snapshot`
7. `browser_snapshot`
8. `desktop_find_control`
9. 坐标点击
10. LLM 接入
11. 数据库
12. 登录系统
13. 多租户
14. 复杂运营看板

---

## 十三、给 Codex 的执行要求

请开始生成 Phase 1 的全部代码，优先保证：

1. 能运行
2. 能联调
3. 能看到通信闭环
4. 代码结构清晰
5. README 可直接指导启动

不要过度设计，不要提前实现 Phase 2 及以后内容。

---

## 十四、Codex 防踩坑补丁汇总

以下要求是对前文各章节的强约束，Codex 生成代码时必须全部满足：

1. 前端 WebSocket 地址禁止写死 `localhost`、`127.0.0.1` 或具体 IP，必须使用 `window.location` 动态构造。
2. `task_id` 必须使用 UUID4 动态生成，禁止写死 `task-001`。
3. `timestamp` 生成必须遵循本文档规则：`heartbeat` 用秒级整数，`step_update` 用毫秒级整数。
4. 后端收到 `step_update` / `task_complete` 后，必须同步更新 `session_manager` 中的 task 状态，不能只做消息转发。
5. Agent 必须使用 `asyncio.gather` 并发运行心跳发送循环与消息接收循环。
6. Agent 异步代码严禁使用 `time.sleep()`，所有模拟等待必须使用 `await asyncio.sleep()`。
7. `requirements.txt` 必须锁定主版本范围，避免依赖大版本不兼容。
8. 后端模块导入必须兼容 `cd backend && uvicorn app:app` 启动方式。
9. Agent 上线与离线必须向 Mobile WebSocket 广播 `agent_status`。
10. `POST /api/task` 成功后，前端必须立即向任务时间线追加本地任务创建事件。
