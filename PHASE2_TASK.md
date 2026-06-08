# PHASE2_TASK.md — LEBO CLAW / 龙虾脑 Windows Agent MVP

## Phase 2：基础执行框架 + 系统状态观察

你现在是资深 Python 全栈工程师。项目 Phase 1 已经验证成功，已经打通：

```text
手机网页端 → FastAPI 后端 → WebSocket → Windows Agent → step_update / task_complete → 手机网页端实时展示
```

本次 Phase 2 的目标是：在不破坏 Phase 1 通信闭环的前提下，让 Windows Agent 从 Dummy 模拟执行，升级为具备**最小可用、可控、安全、可扩展**的基础执行框架。

Phase 2 仍然不要实现复杂 AI 大脑，不要接入 LLM，不要做真实腾讯会议控制，不要做 Playwright / pywinauto / UIAutomation，不要做真实浏览器 DOM 自动化。Phase 2 只做：

```text
1. 基础 Tool 层
2. 基础 Skill 层
3. 后端规则分发
4. 标准事件回传
5. 系统状态观察
6. 手机端反馈增强
```

请先阅读并遵守：

```text
AGENTS.md
PHASE1_TASK.md
```

AGENTS.md 是项目长期开发规范，PHASE1_TASK.md 是 Phase 1 基础。本文档是 Phase 2 的具体开发任务。

若存在冲突，Phase 2 开发以本文档为准；但不得违背 AGENTS.md 中“云端大脑 + 本地手脚”的总体架构原则。

### V1.2 相对 V1.1 的关键修正

```text
1. 明确 total_duration_ms 的计算职责归属于 EventReporter。
2. WebSocket Client 只记录 start_time_perf，不再负责传入 total_duration_ms。
3. Skill 只调用 send_task_complete，不再计算或传入 total_duration_ms。
4. EventReporter.__init__ 必须接收 start_time_perf。
5. EventReporter.send_task_complete 内部自动计算 total_duration_ms。
```

---

## 一、Phase 2 核心目标

在当前 Phase 1 工程基础上，增量实现：

```text
1. Agent Tool 层 agent/tools/
   - system_open_url
   - app_open
   - system_status_snapshot

2. Agent Skill 层 agent/skills/
   - DummySkill 保留
   - OpenUrlSkill
   - OpenAppSkill
   - SystemStatusSkill
   - UnsupportedTargetSkill

3. Agent Skill 执行上下文
   - SkillContext
   - EventReporter

4. Agent Skill Registry
   - 根据 skill_name 查找并执行 Skill
   - 未知 Skill 必须有异常闭环

5. 后端规则分发
   - 根据用户输入选择不同 Skill
   - 继续沿用 Phase 1 的 skill_call / step_update / task_complete 协议

6. 手机端展示增强
   - 展示 skill_name
   - 展示执行步骤
   - 展示执行成功 / 失败
   - 展示 final_observation
   - 展示 error.code
```

### 1.1 Phase 2 不等于真实自动化

本阶段不是做真正的浏览器 DOM 自动化，也不是做腾讯会议自动控制。

Phase 2 的定位是：

```text
让 Agent 从“只会 Dummy 模拟执行”升级为“具备安全白名单基础执行框架”。
```

这为后续阶段打基础：

```text
Phase 3：Browser Tools / Playwright / browser_snapshot / ref
Phase 4：Movie_Play_Skill
Phase 5：Desktop Tools / UIAutomation / desktop_snapshot / ref_map
Phase 6：Meeting Skills / 腾讯会议加入与创建
```

---

## 二、绝对红线

违反以下规则将导致后续重构：

### 2.1 不破坏 Phase 1

```text
1. POST /api/task 仍然可用。
2. /ws/agent 仍然可用。
3. /ws/mobile 仍然可用。
4. Dummy_Skill 仍然可用。
5. Agent 心跳、断线重连、Mobile 实时展示仍然可用。
6. 没有 Agent 在线时，前端仍然提示“Windows Agent 未连接”。
```

### 2.2 Agent 端禁止成为本地大脑

```text
1. Agent 端严禁加入 LLM。
2. Agent 端严禁 ReAct。
3. Agent 端严禁长期记忆。
4. Agent 端严禁复杂任务规划。
5. Windows Agent 仍然只是“本地手脚”。
6. 后端 Phase 2 仍然只是简单规则分发，不做真正大模型推理。
```

### 2.3 禁止任意命令执行

```text
1. 不允许 shell_exec。
2. 不允许将用户输入直接传入 subprocess。
3. 不允许 subprocess.run(..., shell=True)。
4. 不允许执行 PowerShell。
5. 不允许执行 CMD。
6. 不允许修改注册表。
7. 不允许删除文件。
8. 不允许修改系统设置。
9. 不允许自动输入密码。
10. 不允许自动支付。
```

### 2.4 Phase 2 不做真实桌面自动化

```text
1. 不要实现坐标点击。
2. 不要实现截图识别。
3. 不要实现 UI 控件识别。
4. 不要实现 desktop_find_control。
5. 不要实现 desktop_click_ref。
6. 不要实现 desktop_type_ref。
7. 不要实现 Playwright。
8. 不要实现 pywinauto。
9. 不要实现 UIAutomation。
10. 不要实现真实腾讯会议控制。
```

### 2.5 Phase 2 不做腾讯会议真实控制

```text
1. Phase 2 不要创建腾讯会议。
2. Phase 2 不要加入腾讯会议。
3. Phase 2 不要输入会议码。
4. Phase 2 不要控制真实会议软件。
5. Phase 2 不要提前实现 Phase 5 / Phase 6。
```

---

## 三、Phase 2 与目标场景的关系

LEBO CLAW / 龙虾脑最终 MVP 要覆盖：

```text
1. 搜索一部热门电影并播放相关视频
2. 加入腾讯会议，会议码 1234
3. 创建一个腾讯会议
```

但 Phase 2 还不实现这些真实流程。

为避免产品目标断裂，Phase 2 需要对这些目标场景提供**安全占位反馈**：

| 用户输入 | Phase 2 行为 |
|---|---|
| 搜索一部热门电影并播放相关视频 | 返回 UnsupportedTargetSkill，说明该能力将在 Phase 3/4 实现 |
| 加入腾讯会议，会议码1234 | 返回 UnsupportedTargetSkill，说明该能力将在 Phase 5/6 实现 |
| 创建一个腾讯会议 | 返回 UnsupportedTargetSkill，说明该能力将在 Phase 5/6 实现 |

占位反馈必须通过 `step_update` 和 `task_complete` 回传，不能静默失败。

---

## 四、推荐目录结构

请在现有工程基础上增量调整为：

```text
lebo-claw/
├── AGENTS.md
├── PHASE1_TASK.md
├── PHASE2_TASK.md
├── backend/
│   ├── app.py
│   ├── gateway.py
│   ├── session_manager.py
│   └── skill_dispatcher.py          # Phase 2 新增
├── agent/
│   ├── agent.py
│   ├── core.py
│   ├── websocket_client.py
│   ├── tools/                       # Phase 2 新增
│   │   ├── __init__.py
│   │   ├── tool_result.py
│   │   ├── system_url.py
│   │   ├── apps.py
│   │   └── system_status.py
│   ├── skills/                      # Phase 2 新增
│   │   ├── __init__.py
│   │   ├── context.py
│   │   ├── base.py
│   │   ├── dummy_skill.py
│   │   ├── open_url_skill.py
│   │   ├── open_app_skill.py
│   │   ├── system_status_skill.py
│   │   └── unsupported_target_skill.py
│   └── skill_registry.py            # Phase 2 新增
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
| `backend/skill_dispatcher.py` | 根据用户输入构造 skill_call，Phase 2 不接入 LLM |
| `agent/tools/tool_result.py` | 定义统一 ToolResult，对齐 AGENTS.md 错误结构 |
| `agent/tools/system_url.py` | 使用系统默认浏览器安全打开 URL，不等同于 Browser Tool |
| `agent/tools/apps.py` | 安全打开白名单 Windows 应用 |
| `agent/tools/system_status.py` | 返回系统与 Agent 运行状态，不做截图、不做 UI 控件识别 |
| `agent/skills/context.py` | 定义 SkillContext 与 EventReporter |
| `agent/skills/base.py` | 定义 Skill 基类 |
| `agent/skill_registry.py` | 根据 skill_name 查找并执行对应 Skill |

### 4.1 命名说明

本版本刻意不使用 `desktop_snapshot_light` 作为工具名。

原因：

```text
1. Phase 2 不做截图。
2. Phase 2 不做 UI 控件树。
3. Phase 2 不做 ref_map。
4. “desktop_snapshot” 在 AGENTS.md 中应保留给后续 UIAutomation / ref_map 能力。
```

因此 Phase 2 使用：

```text
system_status_snapshot
```

而不是：

```text
desktop_snapshot_light
```

---

## 五、统一通信协议要求

Phase 2 必须继续沿用 Phase 1 已验证成功的通信协议：

```text
Cloud → Agent: skill_call
Agent → Cloud: step_update
Agent → Cloud: task_complete
Cloud → Mobile: step_update / task_complete / agent_status
```

### 5.1 Cloud → Agent：skill_call

Phase 2 允许以下 skill_name：

```text
Dummy_Skill
OpenUrlSkill
OpenAppSkill
SystemStatusSkill
UnsupportedTargetSkill
```

示例：

```json
{
  "type": "skill_call",
  "task_id": "task-4f9a2c1b",
  "skill_name": "OpenUrlSkill",
  "params": {
    "url": "https://www.baidu.com"
  },
  "observation_level": "light",
  "timeout_ms": 60000
}
```

### 5.2 Agent → Cloud：step_update

必须继续使用 Phase 1 字段，不得随意改名：

```json
{
  "type": "step_update",
  "task_id": "task-4f9a2c1b",
  "skill_name": "OpenUrlSkill",
  "step_index": 1,
  "step_name": "打开网页",
  "status": "done",
  "message": "已发起打开网页：https://www.baidu.com",
  "screenshot_thumbnail": null,
  "progress": {
    "current_step": 1,
    "estimated_total_steps": 1,
    "percentage": 100
  },
  "timestamp": 1717891234567
}
```

### 5.3 Agent → Cloud：task_complete

成功示例：

```json
{
  "type": "task_complete",
  "task_id": "task-4f9a2c1b",
  "skill_name": "OpenUrlSkill",
  "status": "success",
  "message": "网页打开任务已发起",
  "final_observation": {
    "level": "light",
    "screenshot_thumbnail": null,
    "active_window_title": null,
    "data": {
      "url": "https://www.baidu.com"
    },
    "error": null,
    "timestamp": 1717891234567
  },
  "total_steps": 1,
  "total_duration_ms": 800
}
```

失败示例：

```json
{
  "type": "task_complete",
  "task_id": "task-4f9a2c1b",
  "skill_name": "OpenAppSkill",
  "status": "failed",
  "message": "应用不在白名单中",
  "final_observation": {
    "level": "light",
    "screenshot_thumbnail": null,
    "active_window_title": null,
    "data": {},
    "error": {
      "code": "APP_NOT_ALLOWED",
      "detail": "app_name=wechat 未被允许",
      "suggestion": "Phase 2 仅支持 notepad、calc、mspaint"
    },
    "timestamp": 1717891234567
  },
  "total_steps": 1,
  "total_duration_ms": 120
}
```

---

## 六、Observation 外壳要求

Phase 2 不实现截图和 UI 控件树，但必须提前固定 `final_observation` 外壳，避免后续 Phase 3 / Phase 5 重构协议。

### 6.1 标准 final_observation 结构

所有 `task_complete.final_observation` 必须使用以下结构：

```json
{
  "level": "light",
  "screenshot_thumbnail": null,
  "active_window_title": null,
  "data": {},
  "error": null,
  "timestamp": 1717891234567
}
```

字段说明：

| 字段 | Phase 2 要求 |
|---|---|
| `level` | 固定为 `light` |
| `screenshot_thumbnail` | 固定为 `null`，Phase 2 不截图 |
| `active_window_title` | 固定为 `null`，Phase 2 不识别窗口 |
| `data` | 工具或 Skill 的结果数据 |
| `error` | 失败时放结构化错误，成功时为 `null` |
| `timestamp` | 毫秒级 Unix 时间戳 |

### 6.2 不允许的做法

```text
1. 不允许 final_observation 直接等于 url 字符串。
2. 不允许 final_observation 直接等于 error dict。
3. 不允许每个 Skill 自定义完全不同的 final_observation 结构。
4. 不允许在 Phase 2 加 screenshot_full 字段。
5. 不允许伪造 active_window_title。
```

---

## 七、ToolResult 统一结构

### 7.1 重要原则

Phase 2 的 Tool 层返回结构必须提前对齐 AGENTS.md 的错误模型。禁止使用简单的 `ok: bool` 作为唯一判断依据。

必须在 `agent/tools/tool_result.py` 中定义：

```python
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class ToolResult:
    status: str  # "success" | "failed" | "timeout" | "error"
    message: str
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[Dict[str, str]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "message": self.message,
            "data": self.data,
            "error": self.error,
        }
```

### 7.2 status 语义

| status | 语义 |
|---|---|
| `success` | 工具执行成功或已成功发起 |
| `failed` | 业务失败，例如不允许的应用、不合法 URL |
| `timeout` | 执行超时 |
| `error` | 程序异常或未知错误 |

### 7.3 error 结构

`error` 必须是：

```json
{
  "code": "APP_NOT_ALLOWED",
  "detail": "app_name=wechat 未被允许",
  "suggestion": "Phase 2 仅支持 notepad、calc、mspaint"
}
```

### 7.4 Phase 2 建议错误码

| code | 场景 |
|---|---|
| `URL_MISSING` | OpenUrlSkill 缺少 url |
| `URL_INVALID` | URL 非 http/https 或格式不合法 |
| `URL_OPEN_FAILED` | 默认浏览器打开失败 |
| `APP_NAME_MISSING` | OpenAppSkill 缺少 app_name |
| `APP_NOT_ALLOWED` | 应用不在白名单 |
| `APP_OPEN_FAILED` | 应用启动失败 |
| `SYSTEM_STATUS_FAILED` | 系统状态获取失败 |
| `SKILL_NOT_FOUND` | 未知 skill_name |
| `SKILL_EXECUTION_ERROR` | Skill 执行异常 |
| `AGENT_BUSY` | Agent 正在执行任务，拒绝新任务 |
| `TARGET_NOT_SUPPORTED_IN_PHASE2` | 用户命中最终目标场景，但 Phase 2 尚未实现 |

---

## 八、SkillContext 与 EventReporter

### 8.1 重要原则

Skill 不能直接依赖 WebSocket，也不能在 Skill 内部直接写：

```python
await websocket.send(...)
```

Skill 必须通过 `SkillContext.reporter` 发送事件。这样可以保证：

```text
1. Skill 是确定性执行单元。
2. Skill 不关心 WebSocket 通信细节。
3. 后续 Phase 3 做单元测试时可以 mock reporter。
4. 如果通信协议升级，不需要修改每个 Skill。
```

### 8.2 context.py 要求

在 `agent/skills/context.py` 中实现：

```python
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class SkillContext:
    task_id: str
    skill_name: str
    params: Dict[str, Any]
    reporter: "EventReporter"
    agent_core: Any
    start_time_perf: float


class EventReporter:
    def __init__(
        self,
        websocket_client,
        task_id: str,
        skill_name: str,
        start_time_perf: float,
    ):
        self.websocket_client = websocket_client
        self.task_id = task_id
        self.skill_name = skill_name
        self.start_time_perf = start_time_perf

    async def send_step_update(
        self,
        step_index: int,
        step_name: str,
        status: str,
        message: str,
        progress: Optional[Dict[str, Any]] = None,
    ) -> None:
        payload = {
            "type": "step_update",
            "task_id": self.task_id,
            "skill_name": self.skill_name,
            "step_index": step_index,
            "step_name": step_name,
            "status": status,
            "message": message,
            "screenshot_thumbnail": None,
            "progress": progress or {
                "current_step": step_index,
                "estimated_total_steps": 1,
                "percentage": 100,
            },
            "timestamp": int(time.time() * 1000),
        }
        await self.websocket_client.send_json(payload)

    def build_observation(
        self,
        data: Optional[Dict[str, Any]] = None,
        error: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        return {
            "level": "light",
            "screenshot_thumbnail": None,
            "active_window_title": None,
            "data": data or {},
            "error": error,
            "timestamp": int(time.time() * 1000),
        }

    def get_total_duration_ms(self) -> int:
        return int((time.perf_counter() - self.start_time_perf) * 1000)

    async def send_task_complete(
        self,
        status: str,
        message: str,
        final_observation: Optional[Dict[str, Any]] = None,
        total_steps: int = 1,
    ) -> None:
        payload = {
            "type": "task_complete",
            "task_id": self.task_id,
            "skill_name": self.skill_name,
            "status": status,
            "message": message,
            "final_observation": final_observation or self.build_observation(),
            "total_steps": total_steps,
            "total_duration_ms": self.get_total_duration_ms(),
        }
        await self.websocket_client.send_json(payload)
```

注意：如果当前 `websocket_client.py` 还没有 `send_json(payload: dict)` 方法，请新增一个封装方法，内部统一 `json.dumps` 后发送。

### 8.3 total_duration_ms 职责归属

`total_duration_ms` 的计算职责必须归属于 `EventReporter`，不能分散到各个 Skill，也不能在 WebSocket Client 后置拦截 payload。

职责边界如下：

```text
1. WebSocket Client：收到 skill_call 后记录 start_time_perf = time.perf_counter()。
2. WebSocket Client：构造 EventReporter(self, task_id, skill_name, start_time_perf)。
3. SkillContext：保存 start_time_perf，仅用于调试和测试，不要求 Skill 主动计算耗时。
4. EventReporter：在 send_task_complete(...) 内部自动计算 total_duration_ms。
5. Skill：只调用 ctx.reporter.send_task_complete(...)，不得传入 total_duration_ms。
```

禁止事项：

```text
1. 禁止在 Skill 中硬编码 total_duration_ms = 0。
2. 禁止每个 Skill 自己重复计算 total_duration_ms。
3. 禁止 WebSocket Client 在消息发送后再 Hack 修改 total_duration_ms。
4. 禁止使用 time.time() 计算任务耗时。
```

这样可以保证所有 Skill 的耗时计算口径一致，并避免 Codex 在不同 Skill 中生成不一致的耗时代码。

---

## 九、Agent Tool 层实现要求

### 9.1 system_open_url

文件：`agent/tools/system_url.py`

能力：使用系统默认浏览器打开指定 URL。

要求：

```text
1. 使用 Python 标准库 webbrowser.open(url)。
2. 只允许 http:// 和 https://。
3. 不允许 file://、javascript:、data: 等协议。
4. 不允许使用 Playwright、Selenium 或浏览器自动化框架。
5. 返回 ToolResult。
6. 文案必须使用“已发起打开”，不要宣称“已确认打开成功”。
```

建议实现：

```python
from urllib.parse import urlparse
import webbrowser
from .tool_result import ToolResult


def system_open_url(url: str) -> ToolResult:
    if not url:
        return ToolResult(
            status="failed",
            message="缺少 URL",
            error={
                "code": "URL_MISSING",
                "detail": "params.url 为空",
                "suggestion": "请在 skill_call.params.url 中提供 http/https URL",
            },
        )

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ToolResult(
            status="failed",
            message="URL 不合法",
            error={
                "code": "URL_INVALID",
                "detail": f"url={url}",
                "suggestion": "Phase 2 仅允许 http 或 https URL",
            },
        )

    try:
        opened = webbrowser.open(url, new=2, autoraise=True)
        if not opened:
            return ToolResult(
                status="failed",
                message="默认浏览器打开失败",
                error={
                    "code": "URL_OPEN_FAILED",
                    "detail": f"webbrowser.open 返回 False, url={url}",
                    "suggestion": "请检查 Windows 默认浏览器设置",
                },
            )

        return ToolResult(
            status="success",
            message=f"已发起打开网页：{url}",
            data={"url": url},
        )
    except Exception as exc:
        return ToolResult(
            status="error",
            message="打开网页时发生异常",
            error={
                "code": "URL_OPEN_FAILED",
                "detail": repr(exc),
                "suggestion": "请检查系统默认浏览器是否可用",
            },
        )
```

### 9.2 app_open

文件：`agent/tools/apps.py`

能力：打开 Windows 白名单应用。

要求：

```text
1. 仅支持白名单应用。
2. 禁止执行任意用户输入命令。
3. 禁止 shell=True。
4. Windows 下优先使用 os.startfile(executable) 打开 GUI 应用。
5. 非 Windows 环境可以返回 failed，说明 Phase 2 仅验证 Windows。
6. 返回 ToolResult。
7. 文案必须使用“已发起打开应用”，不要宣称“已确认应用打开成功”。
```

白名单：

```python
ALLOWED_APPS = {
    "notepad": "notepad.exe",
    "calc": "calc.exe",
    "calculator": "calc.exe",
    "mspaint": "mspaint.exe",
    "paint": "mspaint.exe",
}
```

建议实现：

```python
import os
import sys
from .tool_result import ToolResult


ALLOWED_APPS = {
    "notepad": "notepad.exe",
    "calc": "calc.exe",
    "calculator": "calc.exe",
    "mspaint": "mspaint.exe",
    "paint": "mspaint.exe",
}


def app_open(app_name: str) -> ToolResult:
    if not app_name:
        return ToolResult(
            status="failed",
            message="缺少应用名称",
            error={
                "code": "APP_NAME_MISSING",
                "detail": "params.app_name 为空",
                "suggestion": "请提供 app_name，例如 notepad / calc / mspaint",
            },
        )

    normalized = app_name.strip().lower()
    executable = ALLOWED_APPS.get(normalized)

    if not executable:
        return ToolResult(
            status="failed",
            message="应用不在白名单中",
            error={
                "code": "APP_NOT_ALLOWED",
                "detail": f"app_name={app_name} 未被允许",
                "suggestion": "Phase 2 仅支持 notepad、calc、mspaint",
            },
        )

    if sys.platform != "win32":
        return ToolResult(
            status="failed",
            message="当前平台不是 Windows",
            error={
                "code": "APP_OPEN_FAILED",
                "detail": f"sys.platform={sys.platform}",
                "suggestion": "请在 Windows 环境验证 app_open",
            },
        )

    try:
        os.startfile(executable)  # type: ignore[attr-defined]
        return ToolResult(
            status="success",
            message=f"已发起打开应用：{normalized}",
            data={"app_name": normalized, "executable": executable},
        )
    except Exception as exc:
        return ToolResult(
            status="error",
            message="打开应用时发生异常",
            error={
                "code": "APP_OPEN_FAILED",
                "detail": repr(exc),
                "suggestion": "请检查该 Windows 应用是否可从当前用户会话启动",
            },
        )
```

### 9.3 system_status_snapshot

文件：`agent/tools/system_status.py`

能力：返回系统与 Agent 轻量状态。

要求：

```text
1. 使用标准库 platform、socket、time。
2. 不要截图。
3. 不要识别窗口控件。
4. 不要调用 UIAutomation。
5. 不要伪造 active_window_title。
6. 返回 ToolResult。
7. 参数可以接收 agent_core 以读取当前 task_id 等状态。
```

注意：

执行 `SystemStatusSkill` 时，Agent 本身会处于 `executing` 状态。因此不要简单把 `agent_core.status` 展示成“电脑空闲/忙碌”的唯一结论。

必须返回：

```text
agent_runtime_status: Agent 当前真实运行状态
status_reason: executing_current_skill
```

建议实现：

```python
import platform
import socket
import time
from .tool_result import ToolResult


def system_status_snapshot(agent_core) -> ToolResult:
    try:
        data = {
            "hostname": socket.gethostname(),
            "platform": platform.platform(),
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "agent_runtime_status": getattr(agent_core, "status", "unknown"),
            "status_reason": "executing_current_skill",
            "current_task_id": getattr(agent_core, "current_task_id", None),
            "timestamp": int(time.time()),
        }
        return ToolResult(
            status="success",
            message="系统状态获取成功",
            data=data,
        )
    except Exception as exc:
        return ToolResult(
            status="error",
            message="获取系统状态时发生异常",
            error={
                "code": "SYSTEM_STATUS_FAILED",
                "detail": repr(exc),
                "suggestion": "请检查标准库调用权限",
            },
        )
```

---

## 十、Agent Skill 层实现要求

### 10.1 Skill 基类

文件：`agent/skills/base.py`

```python
from abc import ABC, abstractmethod
from .context import SkillContext


class BaseSkill(ABC):
    name: str

    @abstractmethod
    async def run(self, ctx: SkillContext) -> None:
        raise NotImplementedError
```

### 10.2 OpenUrlSkill

文件：`agent/skills/open_url_skill.py`

要求：

```text
1. 从 ctx.params["url"] 获取 URL。
2. 调用 system_open_url(url)。
3. 通过 ctx.reporter.send_step_update(...) 回传步骤。
4. 通过 ctx.reporter.send_task_complete(...) 回传最终结果。
5. Skill 内部不得直接操作 WebSocket。
6. final_observation 必须使用 ctx.reporter.build_observation(...)。
```

成功时：

```text
step_update.status = done
task_complete.status = success
message = 网页打开任务已发起
```

失败时：

```text
step_update.status = failed
task_complete.status = failed
final_observation.error = ToolResult.error
```

### 10.3 OpenAppSkill

文件：`agent/skills/open_app_skill.py`

要求：

```text
1. 从 ctx.params["app_name"] 获取应用名。
2. 调用 app_open(app_name)。
3. 只允许白名单应用。
4. 通过 reporter 回传标准事件。
5. Skill 内部不得直接操作 WebSocket。
6. final_observation 必须使用 ctx.reporter.build_observation(...)。
```

### 10.4 SystemStatusSkill

文件：`agent/skills/system_status_skill.py`

要求：

```text
1. 调用 system_status_snapshot(ctx.agent_core)。
2. 将系统状态放入 final_observation.data。
3. 通过 ctx.reporter 回传标准事件。
4. Skill 内部不得直接操作 WebSocket。
5. 前端展示时，如果 status_reason == executing_current_skill，文案可展示为“Agent 正在响应本次状态查询”。
```

### 10.5 UnsupportedTargetSkill

文件：`agent/skills/unsupported_target_skill.py`

目标：处理 Phase 2 尚未实现但属于最终目标场景的用户输入。

要求：

```text
1. 不要直接走 Dummy_Skill。
2. 不要静默失败。
3. 必须向手机端说明该能力属于后续阶段。
4. task_complete.status 可以使用 failed。
5. error.code 使用 TARGET_NOT_SUPPORTED_IN_PHASE2。
```

示例 final_observation：

```json
{
  "level": "light",
  "screenshot_thumbnail": null,
  "active_window_title": null,
  "data": {
    "target": "meeting_create",
    "planned_phase": "Phase 5 / Phase 6"
  },
  "error": {
    "code": "TARGET_NOT_SUPPORTED_IN_PHASE2",
    "detail": "Phase 2 尚未实现真实腾讯会议控制",
    "suggestion": "请在 Phase 5 / Phase 6 实现 Desktop Tools 与 Meeting Skills 后再支持"
  },
  "timestamp": 1717891234567
}
```

### 10.6 DummySkill

文件：`agent/skills/dummy_skill.py`

要求：

```text
1. 保留 Phase 1 的 Dummy_Skill。
2. 改造为 Skill 类，但行为仍然保持 Phase 1 一致。
3. 仍然回传一条 step_update 和一条 task_complete。
4. task_complete.final_observation 必须使用标准 observation 外壳。
```

---

## 十一、Skill Registry

文件：`agent/skill_registry.py`

要求：

```text
1. 根据 skill_name 查找 Skill 类。
2. 找不到时返回 None，由调用方处理异常闭环。
3. 支持以下名称：
   - Dummy_Skill
   - OpenUrlSkill
   - OpenAppSkill
   - SystemStatusSkill
   - UnsupportedTargetSkill
```

建议结构：

```python
from skills.dummy_skill import DummySkill
from skills.open_url_skill import OpenUrlSkill
from skills.open_app_skill import OpenAppSkill
from skills.system_status_skill import SystemStatusSkill
from skills.unsupported_target_skill import UnsupportedTargetSkill


SKILL_REGISTRY = {
    "Dummy_Skill": DummySkill(),
    "OpenUrlSkill": OpenUrlSkill(),
    "OpenAppSkill": OpenAppSkill(),
    "SystemStatusSkill": SystemStatusSkill(),
    "UnsupportedTargetSkill": UnsupportedTargetSkill(),
}


def get_skill(skill_name: str):
    return SKILL_REGISTRY.get(skill_name)
```

---

## 十二、Agent WebSocket Client 改造要求

文件：`agent/websocket_client.py`

在现有 Phase 1 基础上改造：

```text
1. 保持原有连接、重连、注册、心跳逻辑不变。
2. 新增 send_json(payload: dict) 方法。
3. 收到 skill_call 后读取 task_id、skill_name、params。
4. 执行期间 Agent 状态改为 executing。
5. 执行完成后 Agent 状态恢复为 idle。
6. 任何 Skill 异常都必须捕获，并回传 task_complete(status="failed")。
7. 心跳循环不能被 Skill 执行阻塞。
8. 继续禁止 time.sleep()，必须使用 await asyncio.sleep()。
```

### 12.1 任务耗时计算要求（V1.2 修正）

收到 `skill_call` 后，必须在执行 Skill 前记录开始时间：

```python
import time

start_time_perf = time.perf_counter()
```

然后将 `start_time_perf` 传入 `EventReporter`：

```python
reporter = EventReporter(
    websocket_client=self,
    task_id=task_id,
    skill_name=skill_name,
    start_time_perf=start_time_perf,
)
```

`total_duration_ms` 必须由 `EventReporter.send_task_complete(...)` 自动计算：

```python
total_duration_ms = int((time.perf_counter() - self.start_time_perf) * 1000)
```

要求：

```text
1. 不允许硬编码 total_duration_ms = 0。
2. 不建议使用 time.time() 计算耗时。
3. WebSocket Client 只负责记录 start_time_perf 并传入 EventReporter。
4. EventReporter 负责在 send_task_complete 内部自动计算 total_duration_ms。
5. Skill 调用 send_task_complete 时不得传入 total_duration_ms。
6. SkillContext 中可以保留 start_time_perf，便于调试和测试，但 Skill 不负责计算任务耗时。
```

### 12.2 skill_call 处理流程

收到 `skill_call` 后：

```text
1. 读取 task_id、skill_name、params。
2. 如果 agent_core.status == executing 且 current_task_id 不为空：
   - 不执行新 Skill。
   - 回传 task_complete(status="failed")。
   - error.code = AGENT_BUSY。
3. 记录 start_time_perf = time.perf_counter()。
4. 构造 EventReporter（传入 self, task_id, skill_name, start_time_perf）。
5. 构造 SkillContext（传入 task_id, skill_name, params, reporter, agent_core, start_time_perf）。
6. 从 skill_registry 找到 Skill。
7. 如果 Skill 为 None，进入未知 Skill 异常闭环。
8. 如果 Skill 存在，执行 await skill.run(ctx)。
9. finally 中恢复 Agent 状态为 idle，current_task_id 置空。
```

### 12.3 AGENT_BUSY 异常闭环

如果 Agent 正在执行任务，又收到新的 `skill_call`，必须返回：

```json
{
  "type": "task_complete",
  "task_id": "task-new",
  "skill_name": "OpenUrlSkill",
  "status": "failed",
  "message": "Windows Agent 正在执行其他任务，请稍后再试",
  "final_observation": {
    "level": "light",
    "screenshot_thumbnail": null,
    "active_window_title": null,
    "data": {
      "current_task_id": "task-old"
    },
    "error": {
      "code": "AGENT_BUSY",
      "detail": "Agent 当前已有任务正在执行",
      "suggestion": "请等待当前任务完成后再发起新任务"
    },
    "timestamp": 1717891234567
  },
  "total_steps": 0,
  "total_duration_ms": 1
}
```

### 12.4 未知 Skill 异常闭环

如果 Skill 为 None：

```text
1. 构造 error。
2. 调用 reporter.send_task_complete(status="failed")。
3. 恢复 Agent 状态为 idle。
4. 跳过后续执行。
```

error 示例：

```json
{
  "code": "SKILL_NOT_FOUND",
  "detail": "未知 Skill: SomeSkill",
  "suggestion": "请检查后端 skill_dispatcher.py 是否下发了 Phase 2 支持的 skill_name"
}
```

---

## 十三、后端规则分发

### 13.1 新增文件

文件：`backend/skill_dispatcher.py`

职责：根据 `user_input` 构造 `skill_call`。

注意：

```text
1. Phase 2 只是 Demo 规则分发。
2. 它不是最终云端 Intent Parser。
3. 它不接入 LLM。
4. 它不做复杂任务规划。
```

### 13.2 输入归一化

必须做轻量预处理，避免因为空格、大小写、常见标点导致匹配失败。

建议实现：

```python
import re


def normalize_user_input(user_input: str) -> str:
    text = (user_input or "").strip().lower()
    text = re.sub(r"[\s\u3000]+", "", text)
    text = re.sub(r"[。 ，,\.！!？?：:；;、]", "", text)
    return text
```

### 13.3 分发规则

`build_skill_call(task_id: str, user_input: str) -> dict` 必须返回标准 `skill_call`。

| 用户输入命中 | skill_name | params |
|---|---|---|
| 百度 或 baidu | `OpenUrlSkill` | `{"url": "https://www.baidu.com"}` |
| 必应 或 bing | `OpenUrlSkill` | `{"url": "https://www.bing.com"}` |
| 记事本 或 notepad | `OpenAppSkill` | `{"app_name": "notepad"}` |
| 计算器 或 calc 或 calculator | `OpenAppSkill` | `{"app_name": "calc"}` |
| 画图 或 paint 或 mspaint | `OpenAppSkill` | `{"app_name": "mspaint"}` |
| 电脑状态 或 系统状态 或 查看状态 | `SystemStatusSkill` | `{}` |
| 热门电影 / 播放视频 / 搜索电影 | `UnsupportedTargetSkill` | `{"target": "movie_play", "planned_phase": "Phase 3 / Phase 4"}` |
| 腾讯会议 / 加入会议 / 创建会议 / 会议码 | `UnsupportedTargetSkill` | `{"target": "meeting", "planned_phase": "Phase 5 / Phase 6"}` |
| 其他 | `Dummy_Skill` | `{}` |

建议实现：

```python
def build_skill_call(task_id: str, user_input: str) -> dict:
    cleaned = normalize_user_input(user_input)
    skill_name = "Dummy_Skill"
    params = {}

    if "百度" in cleaned or "baidu" in cleaned:
        skill_name = "OpenUrlSkill"
        params = {"url": "https://www.baidu.com"}
    elif "必应" in cleaned or "bing" in cleaned:
        skill_name = "OpenUrlSkill"
        params = {"url": "https://www.bing.com"}
    elif "记事本" in cleaned or "notepad" in cleaned:
        skill_name = "OpenAppSkill"
        params = {"app_name": "notepad"}
    elif "计算器" in cleaned or "calc" in cleaned or "calculator" in cleaned:
        skill_name = "OpenAppSkill"
        params = {"app_name": "calc"}
    elif "画图" in cleaned or "paint" in cleaned or "mspaint" in cleaned:
        skill_name = "OpenAppSkill"
        params = {"app_name": "mspaint"}
    elif "电脑状态" in cleaned or "系统状态" in cleaned or "查看状态" in cleaned:
        skill_name = "SystemStatusSkill"
        params = {}
    elif "热门电影" in cleaned or "播放视频" in cleaned or "搜索电影" in cleaned:
        skill_name = "UnsupportedTargetSkill"
        params = {"target": "movie_play", "planned_phase": "Phase 3 / Phase 4"}
    elif "腾讯会议" in cleaned or "加入会议" in cleaned or "创建会议" in cleaned or "会议码" in cleaned:
        skill_name = "UnsupportedTargetSkill"
        params = {"target": "meeting", "planned_phase": "Phase 5 / Phase 6"}

    return {
        "type": "skill_call",
        "task_id": task_id,
        "skill_name": skill_name,
        "params": params,
        "observation_level": "light",
        "timeout_ms": 60000,
    }
```

### 13.4 后端状态机要求

`session_manager` 中任务状态必须对齐 AGENTS.md 的状态词汇表。不要在 Phase 2 自创新状态名。

必须使用：

| 触发点 | task status |
|---|---|
| 创建任务 | `TASK_CREATED` |
| 下发给 Agent 前 / 中 | `DISPATCHING_TO_AGENT` |
| 收到 step_update | `RUNNING` |
| 收到 task_complete.status == success | `COMPLETED` |
| 收到 task_complete.status == failed | `FAILED` |
| Agent 不在线 | `FAILED` 或不创建任务，并返回 HTTP 503 |

要求：

```text
1. POST /api/task 创建任务后保存 TASK_CREATED。
2. 下发 skill_call 前或下发成功后更新为 DISPATCHING_TO_AGENT。
3. 收到 Agent 的 step_update 后更新为 RUNNING。
4. 收到 Agent 的 task_complete 后根据结果更新为 COMPLETED 或 FAILED。
5. 广播给 Mobile 的消息仍然沿用原始 Agent payload，不要强行改字段。
```

---

## 十四、前端展示要求

在不重做 UI 的前提下增强展示。

### 14.1 时间线每条消息展示

```text
1. skill_name
2. status
3. message
4. timestamp，如果有
```

### 14.2 收到 task_complete 后展示

```text
1. 成功 / 失败
2. message
3. final_observation
4. error.code，如果有
```

`final_observation` 如果是对象，使用：

```javascript
JSON.stringify(final_observation, null, 2)
```

以 `<pre>` 或等价方式展示。

### 14.3 SystemStatusSkill 展示规则

如果 `final_observation.data.status_reason == "executing_current_skill"`，前端文案不要简单展示为“Agent 忙碌中”，而应展示：

```text
Agent 正在响应本次状态查询
```

### 14.4 Agent 状态

收到 `agent_status` 后展示 Agent 在线 / 离线。

### 14.5 UI 风格

```text
1. 移动端优先。
2. 极简主义。
3. 克兰因蓝主色。
4. 不要复杂动画。
```

---

## 十五、README.md 更新要求

请更新 README.md，新增 Phase 2 内容：

```text
1. Phase 2 已实现能力
2. 支持的手机端输入示例
3. 启动方式
4. 验收步骤
5. 当前未实现能力
6. Phase 3 建议
```

### 15.1 支持输入示例

README 中必须包含：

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

### 15.2 当前未实现能力

README 中必须明确：

```text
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
```

### 15.3 Phase 3 建议

README 中必须说明：

```text
Phase 3 建议进入 Browser Tools：
1. browser_open
2. browser_snapshot
3. browser_click_ref
4. browser_type_ref
5. browser_press_key
6. verify_video_playing
```

---

## 十六、验收标准

完成后必须逐项自检：

```text
1. Phase 1 的 Dummy_Skill 仍然可用。
2. 后端能启动。
3. 前端页面能打开。
4. Agent 能连接后端。
5. 后端能看到 Agent register。
6. 后端能持续看到 heartbeat。
7. 手机端输入“打开百度”，Windows 默认浏览器能发起打开百度。
8. 手机端输入“打开 baidu”，Windows 默认浏览器能发起打开百度。
9. 手机端输入“打开必应”，Windows 默认浏览器能发起打开 Bing。
10. 手机端输入“打开 bing”，Windows 默认浏览器能发起打开 Bing。
11. 手机端输入“打开记事本”，Windows 能发起打开记事本。
12. 手机端输入“打开计算器”，Windows 能发起打开计算器。
13. 手机端输入“打开画图”，Windows 能发起打开画图。
14. 手机端输入“查看电脑状态”，页面能展示基础系统状态。
15. 手机端输入“搜索一部热门电影并播放相关视频”，页面能说明该能力将在 Phase 3/4 实现。
16. 手机端输入“加入腾讯会议，会议码1234”，页面能说明该能力将在 Phase 5/6 实现。
17. 手机端输入“创建一个腾讯会议”，页面能说明该能力将在 Phase 5/6 实现。
18. 所有执行结果都能通过 step_update 和 task_complete 回传到手机端。
19. 执行失败时，手机端能看到失败原因和 error.code。
20. task_complete.final_observation 使用统一 observation 外壳。
21. total_duration_ms 不是硬编码 0，而是由 EventReporter 基于 start_time_perf 和 time.perf_counter() 自动计算。
22. Agent 忙碌时再次收到 skill_call，会返回 AGENT_BUSY。
23. 后端 session_manager 状态流转符合 TASK_CREATED → DISPATCHING_TO_AGENT → RUNNING → COMPLETED / FAILED。
24. Agent 断线重连能力不受影响。
25. 没有 Agent 在线时，前端仍能提示“Windows Agent 未连接”。
26. 没有引入 LLM、Playwright、pywinauto、UIAutomation、真实腾讯会议控制。
```

---

## 十七、提交要求

完成 Phase 2 后，请不要自动推送 GitHub，除非用户明确要求。

本次 Codex 完成代码后，请输出：

```text
1. 修改了哪些文件。
2. 新增了哪些文件。
3. 如何启动后端。
4. 如何启动 Agent。
5. 如何在手机端验收。
6. 哪些 Phase 1 能力保持不变。
7. 哪些能力仍属于 Phase 3。
8. 哪些能力仍属于 Phase 5 / Phase 6。
```

---

## 十八、给 Codex 的执行要求

请现在开始基于现有工程增量实现 Phase 2。

优先级：

```text
1. 不破坏 Phase 1。
2. 能运行。
3. 安全可控。
4. ToolResult / SkillContext / EventReporter 结构清晰。
5. 后端状态机命名对齐 AGENTS.md。
6. 手机端能看到完整执行反馈。
7. 不要提前实现 Phase 3。
8. 不要提前实现 Phase 5 / Phase 6。
```

不要过度设计，不要引入数据库，不要引入新框架，不要做真实桌面自动化。
```

