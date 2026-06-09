# LEBO CLAW / 龙虾脑 Phase 6 MVP

LEBO CLAW / 龙虾脑 是一个跨屏 AI 电脑助手 Demo。Phase 6 在 Phase 1-5 通信闭环、Browser Tools、`Movie_Play_Skill`、Desktop Tools / UIAutomation / `desktop_snapshot` / desktop `ref_map` 之上，新增腾讯会议加入与快速创建两个确定性 Skill：`Meeting_Join_Skill` 和 `Meeting_Create_Quick_Skill`。

## 架构说明

- 手机网页端：输入任务、展示 Agent 状态、展示步骤、展示 `final_observation` 和 `error.code`。
- 后端云端大脑：维护内存任务状态，通过简单规则分发 Skill，不接入 LLM。
- Windows Agent：轻量无状态执行端，只接收 `skill_call`，执行确定性 Skill 和 Tool。
- Tool 层：包含 Phase 2 系统工具、Phase 3 Browser Tools、Phase 4 `browser_try_play_video`、Phase 5 Desktop Tools，以及 Phase 6 `verify_meeting_entered` / URL Scheme 安全降级；仍不包含 LLM。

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
│   │   ├── browser/
│   │   └── desktop/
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

Windows 桌面自动化依赖包含 `pywinauto`、`comtypes`、`Pillow`、`psutil`。Desktop Tools 必须在 Windows 环境运行，建议 Python 3.10 或 3.11；如果目标应用以管理员权限运行，普通权限 Agent 可能返回 `PERMISSION_DENIED`。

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

## Phase 4 新增能力

- 新增 `Movie_Play_Skill`，只实现“搜索热门电影并播放相关视频”。
- 后端规则分发可将“搜索一部热门电影并播放相关视频”“帮我播放热门电影预告片”路由到 `Movie_Play_Skill`。
- `browser_try_play_video(snapshot_id, allow_muted_fallback=False)` 会先尝试点击播放按钮 ref，再执行受控 `video.play()` 并等待 Promise。
- 播放验证会检查 main frame 和 child frames，跨 frame 探测异常会被捕获跳过。
- `VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED` 映射为 `PERMISSION_DENIED`，会触发 `human_confirmation_required`，默认超时 300000ms。
- `ToolResult` 继续统一使用 `status="success"` / `status="failed"`，不返回 Python 层 `ok` 字段。
- B 站白名单包含 `www.bilibili.com`、`search.bilibili.com`、`m.bilibili.com`。

## Phase 5 新增能力

- 新增 `agent/tools/desktop/`：`desktop_launch_app`、`desktop_list_windows`、`desktop_wait_for_window`、`desktop_activate_window`、`desktop_snapshot`、`desktop_print_control_identifiers`、`desktop_click_ref`、`desktop_type_ref`、`desktop_get_text_ref`、`desktop_wait_for_control`、`desktop_close_popup`、`desktop_find_control`。
- `desktop_snapshot` 使用 `dsnap-xxxx`，Desktop ref 使用 `dref_xxx`，并在新 snapshot 后让旧 ref 失效；Browser 的 `bsnap/bref` 链路不受影响。
- 默认使用 pywinauto `backend="uia"`，必要时受控 fallback 到 `backend="win32"`，并在 `data.desktop.fallbacks` 记录。
- 新增 `DesktopOpenAppSkill`：启动或激活白名单桌面应用并返回控件摘要。
- 新增 `DesktopSmokeTestSkill`：打开记事本，执行 `desktop_snapshot -> ref_map -> desktop_type_ref -> desktop_get_text_ref -> desktop_snapshot`。
- 新增 `TencentMeetingProbeSkill`：只启动/激活/观察腾讯会议窗口，返回 `meeting_candidates`；不点击“加入会议”，不点击“快速会议”，不输入会议码。
- `desktop_find_control` 仅允许云端 `tool_call` 单步探测，Skill 内部禁止调用。
- `task_complete.total_steps` 表示逻辑步骤数，`step_events_count` 表示实际发送的 `step_update` 事件数量。

## Phase 6 新增能力

- 新增 `Meeting_Join_Skill`：校验并脱敏会议码，打开/激活腾讯会议，通过 `desktop_snapshot -> dref -> desktop_click_ref / desktop_type_ref` 主链路点击加入会议、输入会议码并验证状态。
- 新增 `Meeting_Create_Quick_Skill`：打开/激活腾讯会议，通过 dref 点击“快速会议 / 创建会议 / 发起会议”，处理会前设置页并验证是否进入会议。
- 新增 `agent/skills/meeting_common.py`：集中处理腾讯会议窗口关键词、登录/权限检测、CEF-like surface 检测、候选控件选择、入会名称和会前设置页识别。
- 新增 `verify_meeting_entered`：基于结构化 desktop controls 判断 `JOINED / WAITING_ROOM / PRE_MEETING_SETTING / INVALID_MEETING_CODE / MEETING_PASSWORD_REQUIRED / LOGIN_REQUIRED / PERMISSION_REQUIRED / UNKNOWN / TIMEOUT`。
- 新增 `backend/intent_parser.py`：支持 4-15 位会议码提取与校验，`1234` Demo 兼容并输出 `MEETING_CODE_TOO_SHORT` warning。
- 预约/预定腾讯会议、填写会议主题仍走 `UnsupportedTargetSkill`，计划后续 Phase 实现。

## 支持的手机端输入示例

```text
打开百度
打开 baidu
打开必应
打开 bing
打开记事本
打开记事本并识别控件
打开计算器
打开画图
查看电脑状态
打开哔哩哔哩并识别页面
测试浏览器搜索
搜索一部热门电影并播放相关视频
帮我播放热门电影预告片
测试桌面自动化
识别腾讯会议窗口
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
8. 输入“打开记事本并识别控件”“打开计算器”“打开画图”，Windows 应发起打开对应白名单应用并返回 desktop snapshot 摘要。
9. 输入“查看电脑状态”，页面应展示基础系统状态，并显示 Agent 正在响应本次状态查询。
10. 输入“打开哔哩哔哩并识别页面”，Chromium 应打开 B 站并返回 `snapshot_id`、`ref_count`、`refs_preview`。
11. 输入“测试浏览器搜索”，应打开 B 站、找到搜索框 ref、输入“热门电影预告片”、按 Enter，并返回搜索结果页 snapshot；不会点击视频。
12. 输入“搜索一部热门电影并播放相关视频”，Chromium 应打开 B 站、输入“热门电影预告片”、进入搜索结果页、点击第一个安全视频结果、进入视频页并尝试播放验证。
13. 输入“测试桌面自动化”，Windows Agent 应打开或激活记事本，返回 `snapshot_id`、`ref_count`、`refs_preview`，并输入固定测试文本。
14. 输入“识别腾讯会议窗口”，Agent 只返回腾讯会议窗口控件摘要和候选控件，不加入、不创建、不输入会议码。
15. 输入“加入腾讯会议，会议码1234”，应进入 `Meeting_Join_Skill`，会议码在日志和前端中显示为 `<meeting_code:4 digits>`，并输出 `MEETING_CODE_TOO_SHORT` warning。
16. 输入“创建一个腾讯会议”，应进入 `Meeting_Create_Quick_Skill`，通过 dref 优先点击“快速会议 / 创建会议 / 发起会议”。
17. 输入“预约一个主题为项目评审的腾讯会议”，应继续进入 `UnsupportedTargetSkill`，不点击预定会议、不填写会议主题。
18. 随便输入一句话，应继续走 `Dummy_Skill` 并完成 Phase 1 风格模拟闭环。

## Phase 4 验证

启动命令沿用 Phase 3：

```bash
pip install -r requirements.txt
python -m playwright install chromium
uvicorn backend.app:app --host 0.0.0.0 --port 8000
python agent/agent.py --gateway ws://127.0.0.1:8000/ws/agent
```

手机端或本机浏览器输入：

```text
搜索一部热门电影并播放相关视频
```

预期成功链路：

```text
打开 B 站 → 识别首页搜索框 → 输入热门电影预告片 → 触发搜索 → 识别搜索结果 → 点击第一个视频 → 识别视频页 → 尝试播放并验证
```

可接受的异常闭环：

- 找不到搜索框：`SEARCH_BOX_NOT_FOUND` 映射为 `ELEMENT_NOT_FOUND`。
- 找不到视频结果：`VIDEO_RESULT_NOT_FOUND` 映射为 `NO_SEARCH_RESULT`。
- 自动播放被阻止：`VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED` 映射为 `PERMISSION_DENIED`，前端展示人工确认卡片。
- 视频需要登录：`VIDEO_PLAY_FAILED_LOGIN_REQUIRED` 映射为 `LOGIN_REQUIRED`，前端展示人工确认卡片。
- 视频页加载超时：`VIDEO_PAGE_LOAD_TIMEOUT` 映射为 `TIMEOUT`。

## 当前未实现能力

当前尚未实现：

- 预约/预定腾讯会议
- 设置会议主题
- 自动复制会议邀请信息
- 截图识别
- LLM 任务规划
- 多 Agent 调度
- 数据库持久化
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

Phase 4 会尝试播放视频。Phase 6 已新增腾讯会议加入和快速创建 Skills，但仍不实现预约会议。
