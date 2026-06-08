# PHASE3_TASK.md — LEBO CLAW / 龙虾脑 Windows Agent MVP

## Phase 3：Browser Tools / Playwright / browser_snapshot / ref

版本：V2.3 Codex 稳定执行终版补丁  
最后更新：2026-06-08  
适用项目：LEBO CLAW / 龙虾脑跨屏助手  
适用阶段：Phase 3  
前置阶段：Phase 1、Phase 2 已完成  

---

## 0. V2.3 更新说明

V2.3 是在 V2.2 基础上的最终小补丁版，不改变 Phase 3 的阶段边界，不提前实现 Phase 4 / Phase 5 / Phase 6。

本次只补强 2 个 Codex 容易写偏的实现点：

```text
1. 第 11.4.3 节 Skill 层 ref 选择规则。
2. 第 15.1.1 节 搜索触发验证 4 级 fallback 策略。
```

V2.3 仍然坚持：

```text
Phase 3 只做 Browser Tools 基建。
Phase 4 才做 Movie_Play_Skill。
Phase 5 才做 Desktop Tools。
Phase 6 才做腾讯会议加入与创建。
```

---

## 1. 背景与目标

### 1.1 当前项目状态

Phase 1 已完成通信闭环：

```text
手机网页端 → FastAPI 后端 → WebSocket → Windows Agent → step_update / task_complete → 手机网页端实时展示
```

Phase 2 已完成基础执行框架：

```text
1. Agent Tool 层基础结构
2. Agent Skill 层基础结构
3. SkillContext / EventReporter
4. SkillRegistry
5. 后端规则分发
6. 系统状态观察
7. 手机端反馈增强
```

Phase 3 的目标是在不破坏 Phase 1 / Phase 2 的前提下，新增基于 Playwright 的浏览器原子工具能力。

### 1.2 Phase 3 做什么

Phase 3 只实现 Browser Tool 层与最小验证 Skill：

```text
1. BrowserSession 管理
2. browser_open
3. browser_snapshot
4. browser_click_ref
5. browser_type_ref
6. browser_press_key
7. 基础 browser_verify 工具
8. ref_map 生成、缓存、过期校验
9. URL 白名单校验
10. BrowserOpenSkill
11. BrowserSmokeTestSkill
12. 后端规则分发增强
13. 手机端展示 browser final_observation
```

### 1.3 Phase 3 明确不做什么

Phase 3 严禁提前实现以下能力：

```text
1. 不实现 Movie_Play_Skill 完整业务流程。
2. 不点击 B 站第一个视频结果。
3. 不实现 verify_video_playing。
4. 不检测 video.paused。
5. 不检测 video.currentTime。
6. 不实现腾讯会议加入。
7. 不实现腾讯会议创建。
8. 不实现 Desktop Tools。
9. 不实现 UIAutomation。
10. 不实现 pywinauto。
11. 不实现 desktop_snapshot。
12. 不实现 desktop_click_ref。
13. 不实现 desktop_type_ref。
14. 不实现 browser_click_text。
15. 不实现 browser_type_text。
16. 不实现 LLM。
17. 不实现 ReAct。
18. 不实现任意网页访问。
19. 不实现坐标点击主流程。
20. 不实现密码自动输入。
```

### 1.4 Phase 3 与 Phase 4 的边界

Phase 3 交付的是浏览器原子能力，不是电影播放业务能力。

```text
Phase 3 验收目标：
打开 B 站 → 获取 browser_snapshot → 找到搜索框 ref → 输入关键词 → 回车 → 获取搜索结果页 snapshot。

Phase 4 验收目标：
在 Phase 3 工具基础上，实现 Movie_Play_Skill：搜索热门电影并播放第一个相关视频。
```

Phase 3 不得为了演示效果提前点击视频结果，否则会污染 Phase 4 的职责边界。

---

## 2. 绝对红线

### 2.1 不破坏 Phase 1 / Phase 2

以下能力必须继续可用：

```text
1. POST /api/task
2. /ws/agent
3. /ws/mobile
4. Dummy_Skill
5. OpenUrlSkill
6. OpenAppSkill
7. SystemStatusSkill
8. UnsupportedTargetSkill
9. Agent 心跳
10. Agent 断线重连
11. Mobile 实时展示
12. 没有 Agent 在线时前端提示“Windows Agent 未连接”
13. final_observation 标准外壳
14. EventReporter 负责 total_duration_ms 计算
```

### 2.2 Agent 端禁止成为本地大脑

```text
1. Agent 端严禁加入 LLM。
2. Agent 端严禁 ReAct。
3. Agent 端严禁长期记忆。
4. Agent 端严禁复杂任务规划。
5. Agent 端严禁自行解释用户开放意图。
6. Agent 端严禁自行扩展任务范围。
```

### 2.3 禁止坐标主流程

```text
1. browser_click_ref 必须基于 ref_map 中保存的 locator 执行。
2. 主流程禁止使用固定坐标。
3. 主流程禁止使用截图识别。
4. 主流程禁止使用绝对 XPath 作为首选定位方式。
5. 坐标点击只能作为未来人工确认场景的最后兜底，Phase 3 不实现。
```

### 2.4 禁止文本降级工具

AGENTS.md 中提到的 browser_click_text / browser_type_text 属于 ref 失败后的受控兜底能力。

Phase 3 不实现这两个工具，原因：

```text
1. Phase 3 的验收核心是 browser_snapshot → ref_map → click_ref/type_ref 主链路。
2. 如果过早实现文本降级，Codex 容易绕开 ref 机制。
3. 文本降级应在 Phase 4 Movie_Play_Skill 遇到真实页面异常时按需引入。
```

Phase 4 如需引入文本降级，必须满足：

```text
1. 只能在 ref 定位失败后使用。
2. 必须记录 fallback_reason。
3. 必须受域名白名单限制。
4. 不得作为默认主流程。
```

---

## 3. Phase 3 总体交付目标

Phase 3 完成后，用户在手机端输入：

```text
打开哔哩哔哩并识别页面
```

系统应完成：

```text
1. 后端识别为 BrowserOpenSkill。
2. 云端下发 skill_call。
3. Agent 启动受控 Chromium。
4. Agent 打开 https://www.bilibili.com。
5. Agent 校验最终 URL 仍在白名单内。
6. Agent 执行 browser_snapshot。
7. Agent 返回 ref_map 摘要。
8. 手机端看到步骤反馈与 final_observation。
```

用户在手机端输入：

```text
测试浏览器搜索
```

系统应完成：

```text
1. 打开 B 站。
2. 获取首页 snapshot。
3. 识别搜索框 ref。
4. 使用 browser_type_ref 输入“热门电影预告片”。
5. 使用 browser_press_key 发送 Enter。
6. 等待搜索结果页加载。
7. 使用基础 verify_url_contains 或 verify_title_exists 做轻量验证。
8. 重新 browser_snapshot。
9. 返回搜索结果页 ref_map 摘要。
```

注意：这里不点击视频结果，不验证视频播放。

---

## 4. 推荐目录结构

请在 Phase 2 工程基础上增量调整为：

```text
lebo-claw/
├── AGENTS.md
├── PHASE1_TASK.md
├── PHASE2_TASK.md
├── PHASE3_TASK.md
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
│   │   ├── __init__.py
│   │   ├── tool_result.py
│   │   ├── system_url.py
│   │   ├── apps.py
│   │   ├── system_status.py
│   │   └── browser/
│   │       ├── __init__.py
│   │       ├── browser_session.py
│   │       ├── browser_security.py
│   │       ├── browser_refs.py
│   │       ├── browser_snapshot.py
│   │       ├── browser_tools.py
│   │       └── browser_verify.py
│   ├── skills/
│   │   ├── __init__.py
│   │   ├── context.py
│   │   ├── base.py
│   │   ├── dummy_skill.py
│   │   ├── open_url_skill.py
│   │   ├── open_app_skill.py
│   │   ├── system_status_skill.py
│   │   ├── unsupported_target_skill.py
│   │   ├── browser_open_skill.py
│   │   └── browser_smoke_test_skill.py
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── style.css
├── requirements.txt
└── README.md
```

### 4.1 文件职责说明

| 文件 | 职责 |
|---|---|
| `browser_session.py` | 管理 Playwright、browser、context、page 生命周期 |
| `browser_security.py` | URL 协议、域名、按键、输入安全校验 |
| `browser_refs.py` | BrowserRef 数据类、ref_map、snapshot_id、过期校验、密码判定 |
| `browser_snapshot.py` | 双数据源提取页面元素，生成 ref_map 与页面摘要 |
| `browser_tools.py` | 对外提供 browser_open / click_ref / type_ref / press_key 等 API |
| `browser_verify.py` | 只提供基础页面验证，不提供视频播放验证 |
| `browser_open_skill.py` | 打开白名单网页并返回 snapshot |
| `browser_smoke_test_skill.py` | 端到端验证搜索框 ref、输入、Enter、结果页 snapshot |

---

## 5. requirements.txt 更新

在现有依赖基础上增加：

```txt
playwright>=1.40.0
```

README 中必须补充：

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

如只安装 Chromium：

```bash
python -m playwright install chromium
```

---

## 6. 通信协议保持不变

Phase 3 必须继续沿用 Phase 1 / Phase 2 的通信协议。

### 6.1 Cloud → Agent：skill_call

Phase 3 新增允许的 skill_name：

```text
BrowserOpenSkill
BrowserSmokeTestSkill
```

示例：

```json
{
  "type": "skill_call",
  "task_id": "task-4f9a2c1b",
  "skill_name": "BrowserOpenSkill",
  "params": {
    "url": "https://www.bilibili.com"
  },
  "observation_level": "light",
  "timeout_ms": 60000
}
```

### 6.2 Agent → Cloud：step_update

字段名必须保持 Phase 1 / Phase 2 格式，不得改为驼峰：

```json
{
  "type": "step_update",
  "task_id": "task-4f9a2c1b",
  "skill_name": "BrowserOpenSkill",
  "step_index": 1,
  "step_name": "打开浏览器",
  "status": "done",
  "message": "已打开 https://www.bilibili.com",
  "screenshot_thumbnail": null,
  "progress": {
    "current_step": 1,
    "estimated_total_steps": 2,
    "percentage": 50
  },
  "timestamp": 1717891234567
}
```

### 6.3 Agent → Cloud：task_complete

`final_observation` 必须继续使用 Phase 2 外壳：

```json
{
  "type": "task_complete",
  "task_id": "task-4f9a2c1b",
  "skill_name": "BrowserOpenSkill",
  "status": "success",
  "message": "浏览器页面已打开并完成结构化观察",
  "final_observation": {
    "level": "light",
    "screenshot_thumbnail": null,
    "active_window_title": null,
    "data": {
      "url": "https://www.bilibili.com",
      "title": "哔哩哔哩",
      "snapshot_id": "bsnap-0001",
      "ref_count": 42,
      "refs_preview": []
    },
    "error": null,
    "timestamp": 1717891234567
  },
  "total_steps": 2,
  "total_duration_ms": 1800
}
```

---

## 7. 新增错误码

Phase 3 新增以下错误码：

| error.code | 场景 |
|---|---|
| `BROWSER_LAUNCH_FAILED` | Chromium 启动失败 |
| `BROWSER_RESTART_FAILED` | BrowserSession 连续重启失败 |
| `BROWSER_PAGE_CLOSED` | page 已关闭 |
| `URL_MISSING` | browser_open 缺少 URL |
| `URL_INVALID` | URL 非 http/https 或格式不合法 |
| `DOMAIN_NOT_ALLOWED` | URL 域名不在白名单 |
| `BROWSER_GOTO_FAILED` | page.goto 失败 |
| `BROWSER_SNAPSHOT_FAILED` | snapshot 失败 |
| `REF_NOT_FOUND` | ref 不存在 |
| `REF_EXPIRED` | ref 的 snapshot_id 不是当前 snapshot_id |
| `REF_NOT_INTERACTABLE` | ref 对应元素不可交互 |
| `REF_NOT_EDITABLE` | ref 对应元素不可输入 |
| `PASSWORD_INPUT_BLOCKED` | 禁止向密码字段输入 |
| `KEY_NOT_ALLOWED` | 按键不在白名单 |
| `TEXT_TOO_LONG` | 输入文本超出长度限制 |
| `SEARCH_BOX_NOT_FOUND` | BrowserSmokeTestSkill 未找到搜索框 |
| `BROWSER_VERIFY_FAILED` | 基础页面验证失败 |
| `AGENT_BUSY` | Agent 正在执行任务 |
| `SKILL_EXECUTION_ERROR` | Skill 执行异常 |

错误结构必须保持：

```json
{
  "code": "REF_EXPIRED",
  "detail": "ref=bref_003 belongs to snapshot_id=bsnap-0001, current_snapshot_id=bsnap-0002",
  "suggestion": "请重新执行 browser_snapshot 后再操作新的 ref"
}
```

---

## 8. BrowserSession 设计

### 8.1 单例模型

Phase 3 使用单 BrowserSession、单 browser、单 context、单 page 模型。

```text
1. 不支持多浏览器实例。
2. 不支持多 context。
3. 不支持多 page。
4. 不支持多标签页并发操作。
5. 同一时刻只允许一个 Browser Skill 执行。
```

### 8.2 建议类结构

```python
class BrowserSession:
    def __init__(self):
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.ref_store = BrowserRefStore()
        self.restart_fail_count = 0

    async def ensure_started(self) -> None:
        ...

    async def _start(self) -> None:
        ...

    async def _restart(self) -> None:
        ...

    async def close(self) -> None:
        ...
```

### 8.3 启动要求

```text
1. 使用 async_playwright。
2. 启动 chromium。
3. 默认 headless=False，方便 Demo 展示。
4. context 使用默认权限，不自动授权麦克风、摄像头、定位。
5. 不保存登录态。
6. 不读取用户 Chrome 个人 Profile。
7. 不自动输入账号密码。
```

### 8.4 ensure_started 健康检查

`ensure_started()` 每次调用 browser 工具前都必须执行。

伪代码：

```python
async def ensure_started(self):
    if self.playwright is None or self.browser is None or self.context is None or self.page is None:
        await self._start()
        return

    try:
        if self.page.is_closed():
            raise RuntimeError("page closed")
        _ = self.page.url
    except Exception:
        await self._restart()
```

### 8.5 _restart 安全关闭与重试上限

`_restart()` 必须先安全关闭旧资源，再重新启动。

要求：

```text
1. 关闭顺序建议：page → context → browser → playwright。
2. 关闭异常只记录日志，不阻塞重建。
3. 关闭后必须清空 page / context / browser / playwright。
4. 关闭后必须清空 ref_map。
5. 关闭后必须清空 current_snapshot_id。
6. 关闭后调用 _start() 重建。
7. 连续重启失败最多 3 次。
8. 超过 3 次返回 BROWSER_RESTART_FAILED 或 BROWSER_LAUNCH_FAILED。
9. 禁止无限重启。
```

伪代码：

```python
async def _restart(self):
    if self.restart_fail_count >= 3:
        raise RuntimeError("BROWSER_RESTART_FAILED")

    try:
        if self.page and not self.page.is_closed():
            await self.page.close()
    except Exception as exc:
        logger.warning("browser_restart_close_page_failed: %s", exc)

    try:
        if self.context:
            await self.context.close()
    except Exception as exc:
        logger.warning("browser_restart_close_context_failed: %s", exc)

    try:
        if self.browser:
            await self.browser.close()
    except Exception as exc:
        logger.warning("browser_restart_close_browser_failed: %s", exc)

    try:
        if self.playwright:
            await self.playwright.stop()
    except Exception as exc:
        logger.warning("browser_restart_stop_playwright_failed: %s", exc)

    self.playwright = None
    self.browser = None
    self.context = None
    self.page = None
    self.ref_store.clear()

    try:
        await self._start()
        self.restart_fail_count = 0
    except Exception:
        self.restart_fail_count += 1
        raise
```

---

## 9. 浏览器安全策略

### 9.1 URL 协议白名单

仅允许：

```text
http
https
```

禁止：

```text
file://
javascript:
data:
chrome://
edge://
about:
ftp://
```

### 9.2 域名白名单

Phase 3 默认允许：

```python
ALLOWED_DOMAINS = {
    "www.bilibili.com",
    "bilibili.com",
    "search.bilibili.com",
    "www.baidu.com",
    "baidu.com",
}
```

说明：

```text
1. Phase 3 主目标是 B 站浏览器工具链验证。
2. meeting.tencent.com 不作为 Phase 3 主流程域名。
3. 腾讯会议相关域名留到 Phase 6。
```

### 9.3 最终 URL 校验

`browser_open` 不仅要校验入口 URL，还必须在 `page.goto` 后校验最终落地 URL。

```text
1. 如果用户输入 URL 不在白名单，直接返回 DOMAIN_NOT_ALLOWED。
2. 如果 page.goto 后发生跳转，最终 URL 不在白名单，也返回 DOMAIN_NOT_ALLOWED。
3. 不允许通过 302 / 跳转绕过白名单。
```

### 9.4 页面内部资源请求

Phase 3 只校验主页面导航 URL，不拦截页面内部静态资源、图片、JS、CSS、XHR 请求。

原因：

```text
1. B 站页面会加载 hdslb.com、api.bilibili.com 等内部资源。
2. Phase 3 如果拦截所有资源请求，会导致页面无法正常加载。
3. 资源级白名单不是 Phase 3 目标。
```

如后续需要 API 级安全控制，应在独立阶段引入 request interception。

### 9.5 当前 page.url 非白名单处理规则

任何执行 `browser_snapshot`、`browser_click_ref`、`browser_type_ref`、`browser_press_key` 前，都必须检查当前 `page.url` 是否仍在白名单。

如果发现当前 `page.url` 不在白名单：

```text
1. 返回 DOMAIN_NOT_ALLOWED。
2. 不关闭页面。
3. 不生成 ref_map。
4. 不更新 current_snapshot_id。
5. 不允许后续 click_ref / type_ref / press_key 继续操作。
6. 直到用户重新调用 browser_open 打开白名单 URL。
```

---

## 10. BrowserRef 与 ref 生命周期

### 10.1 BrowserRef 数据类

在 `browser_refs.py` 中定义：

```python
from dataclasses import dataclass
from typing import Any, Optional

@dataclass
class BrowserRef:
    ref: str
    snapshot_id: str
    role: Optional[str]
    name: Optional[str]
    text: Optional[str]
    selector: Optional[str]
    source: str  # "accessibility" | "dom" | "merged"
    locator: Any
    visible: bool
    enabled: bool
    editable: bool
    element_type: Optional[str]
    is_password: bool
    interactable: bool  # = visible and enabled and (locator is not None)
说明：    
interactable 由 browser_snapshot 生成时自动计算，计算公式为 visible and enabled and locator is not None。source=“accessibility” 且无 locator 的 ref，interactable 必须为 false。
```

### 10.2 ref 命名规则

```text
snapshot_id: bsnap-0001, bsnap-0002, bsnap-0003...
ref:         bref_001, bref_002, bref_003...
```

说明：

```text
1. browser snapshot 使用 bsnap 前缀。
2. 后续 Phase 5 Desktop snapshot 可使用 dsnap 前缀，避免冲突。
3. ref 只在当前 BrowserSession 内有效。
4. ref 不得暴露 locator 内部对象。
```

### 10.3 snapshot_id 过期硬规则

每次执行 `browser_snapshot`：

```text
1. 生成新的 snapshot_id。
2. 清空旧 ref_map。
3. 重新生成 bref_001 开始的 ref。
4. 将所有 BrowserRef.snapshot_id 绑定为当前 snapshot_id。
5. 更新 current_snapshot_id。
```

执行 `browser_click_ref` 或 `browser_type_ref` 时必须传入：

```python
async def browser_click_ref(ref: str, snapshot_id: str) -> ToolResult:
    ...

async def browser_type_ref(ref: str, snapshot_id: str, text: str) -> ToolResult:
    ...
```

校验规则：

```text
1. 如果 ref 不存在，返回 REF_NOT_FOUND。
2. 如果 ref.snapshot_id != current_snapshot_id，返回 REF_EXPIRED。
3. 如果调用方传入 snapshot_id != current_snapshot_id，返回 REF_EXPIRED。
4. 如果 ref.snapshot_id != 调用方传入 snapshot_id，返回 REF_EXPIRED。
```

### 10.4 BrowserRefStore

建议实现：

```python
class BrowserRefStore:
    def __init__(self):
        self.current_snapshot_id = None
        self.refs = {}
        self.snapshot_counter = 0

    def new_snapshot(self) -> str:
        ...

    def add_ref(self, browser_ref: BrowserRef) -> None:
        ...

    def get_ref(self, ref: str, snapshot_id: str) -> BrowserRef:
        ...

    def clear(self) -> None:
        ...
```

---

## 11. browser_snapshot 双数据源设计

### 11.1 总体原则

`browser_snapshot` 必须使用双数据源：

```text
数据源 A：Playwright accessibility snapshot
数据源 B：DOM query selector 补充扫描
```

禁止只实现 accessibility tree。

### 11.2 数据源 A：accessibility tree

使用：

```python
acc_tree = await page.accessibility.snapshot()
```

从中提取：

```text
role
name
value
description
children
```

优先保留语义信息：

```text
1. role=searchbox
2. role=textbox
3. role=button
4. role=link
5. role=combobox
6. role=menuitem
```

### 11.3 数据源 B：DOM query

必须补充扫描常见可交互元素：

```python
INTERACTIVE_SELECTORS = [
    "input",
    "textarea",
    "button",
    "a[href]",
    "[role='button']",
    "[role='searchbox']",
    "[role='textbox']",
    "[contenteditable='true']",
]
```

DOM query 负责提供更稳定的可执行 locator。

### 11.4 双数据源去重策略 V2.2

去重目标：

```text
同一个页面元素如果同时被 accessibility tree 和 DOM query 发现，最终只能生成一个 ref。
```

默认策略：**优先使用元素指纹，不默认修改 DOM。**

#### 11.4.1 元素指纹

对 DOM query 发现的元素，使用 `element_handle.evaluate()` 计算指纹：

```python
fingerprint = await element_handle.evaluate("""
el => JSON.stringify({
    tag: el.tagName || "",
    type: el.getAttribute("type") || "",
    id: el.id || "",
    name: el.getAttribute("name") || "",
    placeholder: el.getAttribute("placeholder") || "",
    ariaLabel: el.getAttribute("aria-label") || "",
    role: el.getAttribute("role") || "",
    href: el.getAttribute("href") || "",
    text: (el.innerText || el.value || "").slice(0, 80),
    rect: (() => {
        const r = el.getBoundingClientRect();
        return {
            x: Math.round(r.x),
            y: Math.round(r.y),
            width: Math.round(r.width),
            height: Math.round(r.height)
        };
    })()
})
""")
```

去重时：

```text
1. 优先以元素指纹作为 key。
2. 不允许仅用 role + name 去重，因为同名按钮或链接可能有多个。
3. 指纹中 rect 可以帮助区分同名元素。
4. 如果指纹完全一致，认为是同一元素。
```

#### 11.4.2 accessibility 与 DOM 合并

如果 accessibility 节点和 DOM 元素疑似对应同一元素：

```text
1. 最终只生成一个 ref。
2. role / name / text 优先使用 accessibility 信息。
3. selector / locator / editable / enabled / is_password 优先使用 DOM 信息。
4. source 标记为 "merged"。
```

如 accessibility 节点无法可靠关联到 DOM 元素：

```text
1. 可以单独生成 source="accessibility" 的 ref。
2. 但如果没有可执行 locator，该 ref 不得用于 click_ref / type_ref。
3. 不可交互 ref 必须在 refs_preview 中标记 interactable=false。
```

#### 11.4.3 Skill 层 ref 选择规则（V2.3 补充）

Skill 层不能“看到 role/name 像目标元素就直接操作”，必须优先选择可交互、可执行的 ref。

以 BrowserSmokeTestSkill 查找搜索框为例，候选 ref 选择优先级必须是：

```text
1. source="merged" 且 visible=true、enabled=true、editable=true、interactable=true
2. source="dom" 且 visible=true、enabled=true、editable=true、interactable=true
3. source="accessibility" 且 interactable=true、editable=true
4. source="accessibility" 且 interactable=false 的 ref 仅用于 refs_preview 展示，不得作为默认操作候选
```

规则：

```text
1. source="accessibility" 且 interactable=false 的 ref 只能说明页面语义结构，不代表可点击或可输入。
2. browser_click_ref / browser_type_ref 收到不可交互 ref 时，必须返回 REF_NOT_INTERACTABLE 或 REF_NOT_EDITABLE。
3. BrowserSmokeTestSkill 如果只找到不可交互的 searchbox ref，应继续寻找下一个候选 ref。
4. 如果所有候选均不可交互，则返回 SEARCH_BOX_NOT_FOUND 或 REF_NOT_INTERACTABLE，并在 final_observation.error 中说明原因。
5. 禁止 Skill 为了绕过不可交互 ref 而使用坐标点击或自由 XPath。
```

#### 11.4.4 data-lebo-ref-candidate-id 规则

`data-lebo-ref-candidate-id` 只能作为可选增强，不得作为默认方案或唯一方案。

```text
1. 默认不得修改页面 DOM。
2. 优先使用元素指纹去重。
3. 只有在元素指纹不足以稳定关联，且页面允许时，才可考虑临时属性标记。
4. 如果使用临时属性，任务结束或 snapshot 完成后必须清理。
5. 不得依赖该属性作为长期状态。
```

### 11.5 B 站搜索框识别策略

搜索框识别必须支持多策略 fallback：

```text
1. role == "searchbox"
2. input[type="search"]
3. input[placeholder*="搜索"]
4. input.nav-search-input
5. input[class*="search"]
6. input[aria-label*="搜索"]
7. textarea / contenteditable 且周围语义包含“搜索”
```

禁止：

```text
1. 写死绝对 XPath。
2. 使用固定坐标点击。
3. 只匹配一个 CSS 类名。
4. 找不到搜索框时静默成功。
```

找不到搜索框必须返回：

```text
SEARCH_BOX_NOT_FOUND
```

### 11.6 密码字段判定统一规则

密码字段判定必须统一在 `browser_snapshot` 阶段完成。

建议在 `browser_refs.py` 中实现统一函数：

```python
def detect_is_password(element_info: dict) -> bool:
    ...
```

判定规则：

```text
1. input[type="password"] → true
2. name 包含 password / passwd / pwd / 密码 → true
3. id 包含 password / passwd / pwd / 密码 → true
4. aria-label 包含 password / passwd / pwd / 密码 → true
5. placeholder 包含 password / passwd / pwd / 密码 → true
6. autocomplete 包含 current-password / new-password → true
```

`BrowserRef.is_password` 必须在 snapshot 时写入。

`browser_type_ref` 不得重新实现一套密码判断逻辑，只能读取：

```python
if browser_ref.is_password:
    return ToolResult(
        status="failed",
        message="禁止向密码字段输入",
        error={
            "code": "PASSWORD_INPUT_BLOCKED",
            "detail": f"ref={ref} is password field",
            "suggestion": "请用户手动处理登录或密码输入"
        }
    )
```

---

## 12. browser_tools.py 对外 API

### 12.1 browser_open

签名：

```python
async def browser_open(url: str) -> ToolResult:
    ...
```

流程：

```text
1. 校验 url 是否存在。
2. 校验协议。
3. 校验入口域名白名单。
4. ensure_started。
5. page.goto(url, wait_until="domcontentloaded", timeout=15000)。
6. 校验最终 page.url 是否仍在白名单。
7. 返回当前 url / title。
```

### 12.2 browser_snapshot

签名：

```python
async def browser_snapshot() -> ToolResult:
    ...
```

流程：

```text
1. ensure_started。
2. 校验当前 page.url 是否在白名单。
3. 如果不在白名单，返回 DOMAIN_NOT_ALLOWED，不生成 ref_map，不更新 snapshot_id。
4. 生成新 snapshot_id。
5. 清空旧 ref_map。
6. 读取 accessibility tree。
7. 执行 DOM query 补充扫描。
8. 使用元素指纹进行双数据源去重。
9. 生成 BrowserRef。
10. 返回 snapshot 摘要。
```

返回 data 示例：

```json
{
  "url": "https://www.bilibili.com",
  "title": "哔哩哔哩",
  "snapshot_id": "bsnap-0001",
  "ref_count": 42,
  "refs_preview": [
    {
      "ref": "bref_001",
      "snapshot_id": "bsnap-0001",
      "role": "searchbox",
      "name": "搜索",
      "text": "",
      "source": "merged",
      "element_type": "input",
      "visible": true,
      "enabled": true,
      "editable": true,
      "is_password": false,
      "interactable": true
    }
  ]
}
```

### 12.3 browser_click_ref

签名：

```python
async def browser_click_ref(ref: str, snapshot_id: str) -> ToolResult:
    ...
```

流程：

```text
1. ensure_started。
2. 校验当前 page.url 是否在白名单。
3. 校验 ref 是否存在。
4. 校验 snapshot_id 是否当前有效。
5. 校验 locator 是否存在。
6. 校验元素 visible / enabled。
7. locator.click(timeout=5000)。
8. 返回成功。
```

点击后如果页面可能变化，调用方必须重新执行 browser_snapshot。

### 12.4 browser_type_ref

签名：

```python
async def browser_type_ref(ref: str, snapshot_id: str, text: str) -> ToolResult:
    ...
```

流程：

```text
1. ensure_started。
2. 校验当前 page.url 是否在白名单。
3. 校验 ref 是否存在。
4. 校验 snapshot_id 是否当前有效。
5. 校验 locator 是否存在。
6. 校验元素 editable。
7. 检查 BrowserRef.is_password。
8. 如果 is_password=true，返回 PASSWORD_INPUT_BLOCKED。
9. 校验 text 长度。
10. locator.fill(text) 或 locator.type(text)。
11. 返回成功。
```

文本长度限制：

```text
最大 200 字符。
```

### 12.5 browser_press_key

签名：

```python
async def browser_press_key(key: str) -> ToolResult:
    ...
```

Phase 3 允许按键：

```python
ALLOWED_KEYS = {
    "Enter",
    "Tab",
    "Escape",
    "Backspace",
    "ArrowUp",
    "ArrowDown",
    "ArrowLeft",
    "ArrowRight",
}
```

不允许任意组合键，不允许 Ctrl+L、Alt+F4 等高风险按键。

---

## 13. browser_verify.py 基础验证工具

### 13.1 定位

`browser_verify.py` 是 Phase 3 的基础页面验证工具，只用于验证页面是否打开、URL 是否变化、标题是否存在。

Phase 3 不实现视频播放验证。

### 13.2 允许实现的函数

```python
async def verify_page_loaded() -> ToolResult:
    ...

async def verify_url_contains(text: str) -> ToolResult:
    ...

async def verify_title_exists() -> ToolResult:
    ...
```

### 13.3 verify_page_loaded

验证逻辑：

```text
1. ensure_started。
2. 校验当前 page.url 是否在白名单。
3. 等待 document.readyState 至少为 interactive 或 complete。
4. 返回 success。
```

建议实现：

```python
ready_state = await page.evaluate("document.readyState")
if ready_state in {"interactive", "complete"}:
    success
else:
    failed
```

### 13.4 verify_url_contains

验证逻辑：

```text
1. ensure_started。
2. 校验当前 page.url 是否在白名单。
3. 检查 text 是否出现在 page.url 中。
4. 成功返回当前 URL。
5. 失败返回 BROWSER_VERIFY_FAILED。
```

用于 BrowserSmokeTestSkill 中判断搜索是否触发，例如：

```text
search
keyword
热门电影
```

### 13.5 verify_title_exists

验证逻辑：

```text
1. ensure_started。
2. 校验当前 page.url 是否在白名单。
3. 获取 page.title()。
4. 如果 title 非空，返回 success。
5. 如果 title 为空，返回 BROWSER_VERIFY_FAILED。
```

### 13.6 明确禁止 verify_video_playing

Phase 3 不允许实现：

```python
async def verify_video_playing():
    ...
```

以下逻辑全部留到 Phase 4：

```text
1. 查询 video 元素。
2. 检测 video.paused。
3. 检测 video.currentTime。
4. 点击播放按钮。
5. 判断视频是否真正播放。
```

---

## 14. BrowserOpenSkill

### 14.1 目标

打开白名单网页，并完成一次 browser_snapshot。

### 14.2 输入

```json
{
  "url": "https://www.bilibili.com"
}
```

### 14.3 状态机

```text
START
  ↓
OPEN_BROWSER
  ↓
VERIFY_PAGE_LOADED
  ↓
SNAPSHOT_PAGE
  ↓
SUCCESS / FAILED
```

### 14.4 执行流程

```text
1. reporter.send_step_update：启动浏览器。
2. browser_open(url)。
3. 若失败，task_complete failed。
4. reporter.send_step_update：验证页面加载。
5. verify_page_loaded()。
6. reporter.send_step_update：获取页面结构。
7. browser_snapshot()。
8. task_complete success，final_observation.data 放 snapshot 摘要。
```

---

## 15. BrowserSmokeTestSkill

### 15.1 目标

验证 Phase 3 Browser Tool 链路是否可用。

### 15.2 输入

```json
{
  "url": "https://www.bilibili.com",
  "keyword": "热门电影预告片"
}
```

### 15.3 状态机

```text
START
  ↓
OPEN_BILIBILI
  ↓
VERIFY_PAGE_LOADED
  ↓
SNAPSHOT_HOME
  ↓
FIND_SEARCHBOX_REF
  ↓
TYPE_KEYWORD
  ↓
PRESS_ENTER
  ↓
WAIT_RESULT
  ↓
VERIFY_SEARCH_TRIGGERED
  ↓
SNAPSHOT_RESULT
  ↓
SUCCESS / FAILED
```

### 15.4 执行流程

```text
1. browser_open("https://www.bilibili.com")
2. verify_page_loaded()
3. browser_snapshot()
4. 从 refs_preview / ref_store 中按 B 站搜索框识别策略选择 searchbox ref
5. browser_type_ref(searchbox_ref, snapshot_id, keyword)
6. browser_press_key("Enter")
7. system_wait(2000)
8. 按 V2.3 搜索触发验证策略执行轻量验证，失败不一定终止，但必须记录 warning step_update
9. browser_snapshot()
10. 返回 result snapshot
```

#### 15.1.1 搜索触发验证策略（V2.3 补充）

BrowserSmokeTestSkill 不得仅依赖 `verify_url_contains("search")` 判断搜索是否触发，因为 `search` 可能只是域名的一部分，语义不够稳定。

搜索前必须记录 `before_search_url`。按下 Enter 后，按以下优先级验证：

```text
1. 优先调用 verify_url_contains("keyword=")。
2. 如果失败，检查 current_url != before_search_url。
3. 如果仍失败，检查 page.title 或 refs_preview 中是否出现用户输入关键词。
4. 如果仍失败，不立即判定任务失败，但必须回传 status="warning" 的 step_update。
5. warning message 示例："已输入关键词并回车，但未确认搜索结果页 URL 变化，请查看 snapshot。"
```

说明：

```text
1. 搜索触发验证是 Smoke Test 的辅助确认，不是 Phase 4 的业务成功判定。
2. Phase 3 不要求点击搜索结果、不要求进入视频页、不要求播放视频。
3. verify_video_playing 仍然禁止在 Phase 3 实现。
```

注意：

```text
1. 按 Enter 后必须重新 browser_snapshot。
2. 不点击搜索结果。
3. 不点击视频。
4. 不验证视频播放。
```

---

## 16. 后端 skill_dispatcher.py 增强

### 16.1 规则分发

在 Phase 2 规则基础上新增：

| 用户输入命中 | skill_name | params |
|---|---|---|
| 打开哔哩哔哩 / 打开B站 / 打开 bilibili | BrowserOpenSkill | `{"url":"https://www.bilibili.com"}` |
| 测试浏览器搜索 / 测试B站搜索 / 浏览器 smoke test | BrowserSmokeTestSkill | `{"url":"https://www.bilibili.com", "keyword":"热门电影预告片"}` |

### 16.2 最终目标场景仍返回占位

以下输入仍然不得进入真实业务流程：

| 用户输入 | Phase 3 行为 |
|---|---|
| 搜索一部热门电影并播放相关视频 | UnsupportedTargetSkill，说明 Phase 4 实现 |
| 加入腾讯会议，会议码1234 | UnsupportedTargetSkill，说明 Phase 6 实现 |
| 创建一个腾讯会议 | UnsupportedTargetSkill，说明 Phase 6 实现 |

---

## 17. 前端展示增强

手机端需要能展示 Browser final_observation：

```text
1. skill_name
2. 当前步骤
3. 当前 URL
4. 页面标题
5. snapshot_id
6. ref_count
7. refs_preview
8. error.code
9. error.detail
10. error.suggestion
```

展示 `refs_preview` 时只展示摘要，不展示 locator 内部对象。

---

## 18. 代码质量要求

### 18.1 异步与超时

```text
1. 所有 Playwright 调用必须 async。
2. 不得阻塞 heartbeat loop。
3. 长操作必须设置 timeout。
4. page.goto timeout 建议 15000ms。
5. locator.click timeout 建议 5000ms。
6. locator.fill/type timeout 建议 5000ms。
```

### 18.2 日志要求

必须打印关键日志：

```text
1. browser_start
2. browser_restart
3. browser_open url
4. browser_open final_url
5. browser_snapshot snapshot_id ref_count
6. browser_ref_created ref role name source
7. browser_ref_dedup merged_count
8. browser_click_ref ref snapshot_id
9. browser_type_ref ref snapshot_id text_length
10. browser_press_key key
11. browser_verify result
12. REF_EXPIRED
13. DOMAIN_NOT_ALLOWED
14. PASSWORD_INPUT_BLOCKED
```

### 18.3 异常处理

```text
1. Playwright 异常必须转换为 ToolResult。
2. Skill 执行异常必须返回 task_complete failed。
3. 不允许异常直接导致 Agent 进程退出。
4. 不允许无限重试。
5. 不允许吞掉异常后返回 success。
```

---

## 19. 测试与验收

### 19.1 手工验收命令

启动后端：

```bash
cd backend
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

启动 Agent：

```bash
cd agent
python agent.py --gateway ws://127.0.0.1:8000/ws/agent
```

手机或浏览器打开：

```text
http://电脑局域网IP:8000
```

### 19.2 验收用例

#### 用例 1：Phase 1/2 回归

输入：

```text
测试一下
```

期望：

```text
Dummy_Skill 正常执行。
```

#### 用例 2：打开 B 站并识别页面

输入：

```text
打开哔哩哔哩并识别页面
```

期望：

```text
1. BrowserOpenSkill 执行。
2. Chromium 打开。
3. 页面进入 https://www.bilibili.com。
4. browser_snapshot 成功。
5. final_observation.data 中包含 snapshot_id、ref_count、refs_preview。
```

#### 用例 3：测试浏览器搜索

输入：

```text
测试浏览器搜索
```

期望：

```text
1. BrowserSmokeTestSkill 执行。
2. 打开 B 站。
3. 找到搜索框 ref。
4. 输入“热门电影预告片”。
5. 按 Enter。
6. 触发搜索。
7. 重新 snapshot。
8. 不点击任何视频。
```

#### 用例 4：非白名单 URL

输入：

```text
打开 https://example.com
```

期望：

```text
DOMAIN_NOT_ALLOWED
```

#### 用例 5：snapshot_id 过期

流程：

```text
1. browser_snapshot 得到 bsnap-0001 / bref_001。
2. 再次 browser_snapshot 得到 bsnap-0002。
3. 使用 bsnap-0001 / bref_001 调用 browser_click_ref。
```

期望：

```text
REF_EXPIRED
```

#### 用例 6：密码字段保护

构造含 password input 的白名单测试页或临时测试页面。

期望：

```text
1. browser_snapshot 阶段 BrowserRef.is_password=true。
2. browser_type_ref 读取 is_password。
3. 返回 PASSWORD_INPUT_BLOCKED。
4. type_ref 内部不得重新实现另一套密码判断。
```

#### 用例 7：双数据源去重

构造或选择一个同时能被 accessibility 和 DOM query 发现的 input。

期望：

```text
1. 只生成一个 ref。
2. source="merged"。
3. role/name 优先来自 accessibility。
4. locator/editable/is_password 优先来自 DOM。
```

#### 用例 8：DOM query 补充

构造 accessibility tree 不稳定但 DOM query 能发现的 input/button。

期望：

```text
仍可生成 ref。
```

#### 用例 9：同名元素不能粗暴去重

页面中存在多个同名按钮或链接。

期望：

```text
不能仅因 role/name 相同就合并。
需要通过元素指纹和 rect 区分。
```

#### 用例 10：BrowserSession 重启

手动关闭 Chromium 页面或模拟 page closed。

期望：

```text
1. 下一次调用 ensure_started 自动重建。
2. 旧 ref_map 被清空。
3. current_snapshot_id 被清空。
4. 不无限重启。
```

#### 用例 11：当前 URL 非白名单后 snapshot

让当前页面跳转到非白名单 URL 后调用 browser_snapshot。

期望：

```text
1. 返回 DOMAIN_NOT_ALLOWED。
2. 不关闭页面。
3. 不生成 ref_map。
4. 不更新 current_snapshot_id。
5. 后续 click/type/press_key 禁止继续。
```

#### 用例 12：基础 browser_verify

输入：

```text
测试浏览器搜索
```

期望：

```text
1. verify_page_loaded 被调用。
2. 搜索后优先调用 verify_url_contains("keyword=")。
3. 如 URL 未包含 keyword=，继续按 current_url 变化、page.title 或 refs_preview 关键词、warning step_update 的 4 级 fallback 验证。
4. 不调用 verify_video_playing。
```

---

## 20. README 更新要求

README 必须补充：

```text
Phase 3 新增 Playwright 浏览器能力。
首次运行需要执行：

pip install -r requirements.txt
python -m playwright install chromium
```

并补充测试指令：

```text
手机端输入：打开哔哩哔哩并识别页面
手机端输入：测试浏览器搜索
```

说明：

```text
Phase 3 不会播放视频。
Phase 3 不会创建或加入腾讯会议。
Phase 4 才会实现电影播放 Skill。
Phase 6 才会实现腾讯会议 Skills。
```

---

## 21. 推荐开发顺序

Codex 必须按以下顺序增量实现，避免依赖倒置：

```text
1. 更新 requirements.txt 和 README。
2. 实现 browser_security.py。
3. 实现 browser_refs.py，包括 BrowserRef、BrowserRefStore、detect_is_password。
4. 实现 browser_session.py。
5. 实现 browser_snapshot.py 双数据源提取与元素指纹去重。
6. 实现 browser_verify.py 基础验证。
7. 实现 browser_tools.py 对外 API。
8. 实现 BrowserOpenSkill。
9. 实现 BrowserSmokeTestSkill。
10. 更新 skill_registry.py。
11. 更新 backend/skill_dispatcher.py。
12. 更新 frontend 展示。
13. 做 Phase 1/2 回归测试。
14. 做 Phase 3 验收测试。
```

不得先写 BrowserSmokeTestSkill 再倒逼补工具层。

---

## 22. 最终验收标准

Phase 3 通过标准：

```text
1. Phase 1/2 功能全部不回归。
2. Agent 可启动 Playwright Chromium。
3. browser_open 可打开 B 站白名单 URL。
4. page.goto 后会校验最终 URL。
5. browser_snapshot 使用 accessibility + DOM 双数据源。
6. 双数据源去重不默认修改 DOM。
7. ref_map 可生成 bref_xxx。
8. snapshot_id 使用 bsnap-xxxx。
9. 旧 ref 会因 snapshot_id 不一致返回 REF_EXPIRED。
10. B 站搜索框可通过多策略识别。
11. browser_type_ref 可向搜索框输入关键词。
12. browser_press_key 可发送 Enter。
13. BrowserSmokeTestSkill 可完成搜索页 snapshot。
14. browser_verify 基础验证可用。
15. 密码输入字段在 snapshot 阶段标记 is_password。
16. browser_type_ref 禁止向 is_password=true 的 ref 输入。
17. 非白名单 URL 返回 DOMAIN_NOT_ALLOWED。
18. BrowserSession 崩溃后可受控重建。
19. 手机端可展示 snapshot_id、ref_count、refs_preview。
20. 不实现 Movie_Play_Skill。
21. 不点击视频结果。
22. 不实现 verify_video_playing。
23. 不实现腾讯会议。
```

---

## 23. 给 Codex 的最终指令

请基于当前已完成的 Phase 2 工程，严格按照本文件增量实现 Phase 3。

必须遵守：

```text
1. 不破坏 Phase 1 / Phase 2。
2. 只实现 Browser Tools。
3. 不实现 Movie_Play_Skill。
4. 不实现腾讯会议。
5. 不实现 Desktop Tools。
6. 不实现 LLM / ReAct。
7. 不实现 browser_click_text / browser_type_text。
8. 不实现 verify_video_playing。
9. browser_snapshot 必须双数据源。
10. ref 过期必须使用 snapshot_id。
11. browser_click_ref / browser_type_ref 必须显式传入 snapshot_id。
12. 双数据源去重默认使用元素指纹，不默认修改 DOM。
13. 密码判定统一在 snapshot 阶段完成。
14. BrowserSession 必须有健康检查和重启上限。
15. 所有错误必须通过 ToolResult 和 task_complete 返回，不能让 Agent 崩溃。
```

交付完成后，请更新 README，并说明如何在 Windows 上运行 Phase 3 Demo。
