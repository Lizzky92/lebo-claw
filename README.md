# LEBO CLAW / 龙虾脑 Phase 2 MVP

LEBO CLAW / 龙虾脑 是一个跨屏 AI 电脑助手 Demo。Phase 2 在 Phase 1 通信闭环基础上，新增基础执行框架和系统级安全工具层：手机网页端创建任务，后端按规则下发 Skill，Windows Agent 执行安全白名单 Skill，并通过 WebSocket 实时回传 `step_update` 和 `task_complete`。

## 架构说明

- 手机网页端：输入任务、展示 Agent 状态、展示步骤、展示 `final_observation` 和 `error.code`。
- 后端云端大脑：维护内存任务状态，通过简单规则分发 Skill，不接入 LLM。
- Windows Agent：轻量无状态执行端，只接收 `skill_call`，执行确定性 Skill 和系统级 Tool。
- Tool 层：仅包含 `system_open_url`、`app_open`、`system_status_snapshot`，不包含浏览器 DOM 或桌面 UI 自动化。

## 目录结构

```text
lebo-claw/
├── backend/
│   ├── app.py
│   ├── gateway.py
│   ├── session_manager.py
│   └── skill_dispatcher.py
├── agent/
│   ├── agent.py
│   ├── core.py
│   ├── websocket_client.py
│   ├── skill_registry.py
│   ├── tools/
│   └── skills/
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

## Phase 2 已实现能力

- `POST /api/task` 创建任务，`task_id` 使用 UUID4 动态生成。
- `/ws/agent` 接收 Agent 注册、心跳、步骤更新和完成事件。
- `/ws/mobile` 广播 Agent 在线/离线状态和任务事件。
- 后端 `skill_dispatcher.py` 根据用户输入选择 Phase 2 Skill。
- Agent Skill Registry 支持 `Dummy_Skill`、`OpenUrlSkill`、`OpenAppSkill`、`SystemStatusSkill`、`UnsupportedTargetSkill`。
- Tool 层支持 `system_open_url`、`app_open`、`system_status_snapshot`。
- `task_complete.final_observation` 使用统一 observation 外壳。
- `total_duration_ms` 由 `EventReporter` 基于 `time.perf_counter()` 自动计算。
- Agent 执行中收到新 `skill_call` 会返回 `AGENT_BUSY`。
- 未知 Skill 会返回 `SKILL_NOT_FOUND`。

## 支持的手机端输入示例

```text
打开百度
打开 baidu
打开必应
打开 bing
打开记事本
打开计算器
打开画图
查看电脑状态
搜索一部热门电影并播放相关视频
加入腾讯会议，会议码1234
创建一个腾讯会议
随便输入一句话（应走 Dummy_Skill）
```

## 验收步骤

1. 启动后端并打开 `http://127.0.0.1:8000`。
2. 未启动 Agent 时发送任务，页面应提示“Windows Agent 未连接，请先启动 Agent”。
3. 启动 Agent，后端日志应看到 Agent `register`。
4. 后端日志应每 10 秒看到 `heartbeat`。
5. 手机网页端应显示 Windows Agent 已连接。
6. 输入“打开百度”或“打开 baidu”，Windows 默认浏览器应发起打开百度。
7. 输入“打开必应”或“打开 bing”，Windows 默认浏览器应发起打开 Bing。
8. 输入“打开记事本”“打开计算器”“打开画图”，Windows 应发起打开对应白名单应用。
9. 输入“查看电脑状态”，页面应展示基础系统状态，并显示 Agent 正在响应本次状态查询。
10. 输入“搜索一部热门电影并播放相关视频”，页面应说明该能力将在 Phase 3/4 实现。
11. 输入“加入腾讯会议，会议码1234”或“创建一个腾讯会议”，页面应说明该能力将在 Phase 5/6 实现。
12. 随便输入一句话，应继续走 `Dummy_Skill` 并完成 Phase 1 风格模拟闭环。

## 当前未实现能力

Phase 2 尚未实现：

- 真实腾讯会议控制
- 真实浏览器 DOM 自动化
- Playwright
- pywinauto
- UIAutomation
- 截图识别
- 控件 ref_map
- LLM 任务规划
- 多 Agent 调度
- 数据库持久化

## Phase 3 建议

Phase 3 建议进入 Browser Tools：

1. `browser_open`
2. `browser_snapshot`
3. `browser_click_ref`
4. `browser_type_ref`
5. `browser_press_key`
6. `verify_video_playing`

Phase 5 / Phase 6 再进入 Desktop Tools、UIAutomation、腾讯会议加入与创建 Skill。
