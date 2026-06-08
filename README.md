# LEBO CLAW / 龙虾脑 Phase 3 MVP

LEBO CLAW / 龙虾脑 是一个跨屏 AI 电脑助手 Demo。Phase 3 在 Phase 1 通信闭环和 Phase 2 基础执行框架之上，新增 Playwright Browser Tools：手机网页端创建任务，后端按规则下发 Skill，Windows Agent 启动受控 Chromium，基于 `browser_snapshot` 生成 ref，并通过 WebSocket 实时回传 `step_update` 和 `task_complete`。

## 架构说明

- 手机网页端：输入任务、展示 Agent 状态、展示步骤、展示 `final_observation` 和 `error.code`。
- 后端云端大脑：维护内存任务状态，通过简单规则分发 Skill，不接入 LLM。
- Windows Agent：轻量无状态执行端，只接收 `skill_call`，执行确定性 Skill 和 Tool。
- Tool 层：包含 Phase 2 系统工具，以及 Phase 3 Browser Tools；仍不包含桌面 UI 自动化、腾讯会议控制或 LLM。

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
│   │   └── browser/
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
python -m playwright install chromium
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

## Phase 3 新增能力

- Playwright Chromium 受控浏览器会话，默认 headed，便于 Demo 展示。
- Browser URL 白名单与最终 URL 校验，非白名单返回 `DOMAIN_NOT_ALLOWED`。
- `browser_open`、`browser_snapshot`、`browser_click_ref`、`browser_type_ref`、`browser_press_key`。
- `browser_snapshot` 使用 accessibility snapshot + DOM query 双数据源，并用元素指纹去重。
- Browser ref 使用 `bsnap-xxxx` / `bref_xxx`，旧 ref 会因 snapshot 过期返回 `REF_EXPIRED`。
- 密码输入框在 snapshot 阶段标记 `is_password=true`，`browser_type_ref` 禁止输入。
- 基础 `browser_verify.py`：页面加载、URL 包含、标题存在验证。不实现 `verify_video_playing`。
- 新增 `BrowserOpenSkill` 和 `BrowserSmokeTestSkill`。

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
打开哔哩哔哩并识别页面
测试浏览器搜索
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
10. 输入“打开哔哩哔哩并识别页面”，Chromium 应打开 B 站并返回 `snapshot_id`、`ref_count`、`refs_preview`。
11. 输入“测试浏览器搜索”，应打开 B 站、找到搜索框 ref、输入“热门电影预告片”、按 Enter，并返回搜索结果页 snapshot；不会点击视频。
12. 输入“搜索一部热门电影并播放相关视频”，页面应说明该能力将在 Phase 4 实现。
13. 输入“加入腾讯会议，会议码1234”或“创建一个腾讯会议”，页面应说明该能力将在 Phase 6 实现。
14. 随便输入一句话，应继续走 `Dummy_Skill` 并完成 Phase 1 风格模拟闭环。

## 当前未实现能力

当前尚未实现：

- 真实腾讯会议控制
- pywinauto
- UIAutomation
- 截图识别
- Desktop 控件 ref_map
- LLM 任务规划
- 多 Agent 调度
- 数据库持久化
- Movie_Play_Skill
- `verify_video_playing`
- `browser_click_text` / `browser_type_text`

## Phase 3 浏览器验收

首次运行需要：

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

测试指令：

```text
手机端输入：打开哔哩哔哩并识别页面
手机端输入：测试浏览器搜索
```

Phase 3 不会播放视频，不会创建或加入腾讯会议。Phase 4 才会实现电影播放 Skill，Phase 6 才会实现腾讯会议 Skills。
