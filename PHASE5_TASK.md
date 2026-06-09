# PHASE5_TASK.md — LEBO CLAW / 龙虾脑 Windows Agent MVP

## Phase 5：Desktop Tools / UIAutomation / desktop_snapshot / ref_map

版本：V1.2 Tencent Meeting Probe 衔接补丁终版  
最后更新：2026-06-09  
适用项目：LEBO CLAW / 龙虾脑跨屏助手  
适用阶段：Phase 5  
前置阶段：Phase 1、Phase 2、Phase 3、Phase 4 已完成  
上游规范：AGENTS.md、PHASE1_TASK.md、PHASE2_TASK.md、PHASE3_TASK.md、PHASE4_TASK.md

---

## 0. V1.2 更新说明

V1.2 是在 V1.1 基础上的 Tencent Meeting Probe 衔接补丁版，不改变 Phase 5 的阶段边界，不提前实现 Phase 6 会议业务 Skill。

V1.1 已补齐 Desktop Tools 基建实现中最容易写偏的 8 个工程歧义点。V1.2 只针对 Phase 5 与 Phase 6 之间的衔接继续补强 3 个细节：

```text
1. 修正 is_password 关键词规则，避免将 meeting code / 会议码误判为密码字段。
2. 新增 TencentMeetingProbeSkill 的 MEETING_CANDIDATE_PATTERNS 多版本匹配规则。
3. 新增 meeting_candidates 标准数据结构、confidence 计算规则与 Observation 示例。
```

V1.2 继续完整保留 V1.1 的 8 个补强点：

```text
1. DesktopRef.interactable / editable / is_password 计算公式
2. backend="uia" → backend="win32" fallback 触发、记录、source 规则
3. desktop_snapshot controls / refs_preview / controls_dump 数量上限
4. screenshot_thumbnail / screenshot_full 截图实现规范
5. TencentMeetingProbeSkill 多版本候选控件识别规则
6. desktop_verify.py 函数签名与边界
7. desktop_find_control Tool API 签名与 Skill 禁用规则
8. Phase 4 Movie_Play_Skill 回归环境兼容性验收
```

Phase 4 V1.4 已完成 `Movie_Play_Skill / 搜索热门电影并播放相关视频`，并明确下一阶段为：

```text
Phase 5：Desktop Tools / UIAutomation / desktop_snapshot / ref_map
Phase 6：Meeting Skills / 腾讯会议加入与创建
```

因此 Phase 5 的目标不是做腾讯会议业务闭环，而是补齐 Windows 桌面自动化的原子工具基建，让项目具备：

```text
1. 启动 / 激活白名单桌面应用
2. 枚举可见窗口
3. 等待指定窗口出现
4. 基于 UIAutomation 获取 desktop_snapshot
5. 生成 desktop ref_map
6. 基于 ref 执行点击、输入、读取文本
7. 关闭非敏感弹窗
8. 输出可供 Phase 6 Meeting Skills 使用的稳定 Observation
```

Phase 5 必须坚持：

```text
Phase 5 只做 Desktop Tools 基建。
Phase 5 可以做 DesktopSmokeTestSkill 验证工具链。
Phase 5 可以做 TencentMeetingProbeSkill 仅观察腾讯会议窗口。
Phase 5 不做 Meeting_Join_Skill。
Phase 5 不做 Meeting_Create_Quick_Skill。
Phase 5 不输入会议码。
Phase 5 不点击“加入会议”或“快速会议”完成真实业务流程。
Phase 5 不引入 LLM。
Phase 5 不引入开放式 ReAct。
```

---

## 1. 阶段定位

Phase 5 是 LEBO CLAW / 龙虾脑 MVP 的第二个基础能力阶段。

前置能力状态：

```text
Phase 1：通信闭环 ✅
Phase 2：基础执行框架 + 系统状态观察 ✅
Phase 3：Browser Tools / Playwright / browser_snapshot / ref ✅
Phase 4：Movie_Play_Skill / 搜索热门电影并播放相关视频 ✅
```

Phase 5 新增的是桌面应用可观察、可定位、可执行的工具层能力：

```text
Desktop Tools / UIAutomation / desktop_snapshot / desktop ref_map
```

阶段成果不是“加入腾讯会议”或“创建腾讯会议”，而是让 Windows Agent 能稳定识别桌面应用窗口和控件，为 Phase 6 的会议业务 Skill 打基础。

---

## 2. Phase 5 核心目标

Phase 5 必须实现：

```text
1. 新增 DesktopSession / DesktopRefStore
2. 新增 desktop_launch_app
3. 新增 desktop_list_windows
4. 新增 desktop_wait_for_window
5. 新增 desktop_activate_window
6. 新增 desktop_snapshot
7. 新增 desktop_print_control_identifiers
8. 新增 desktop_click_ref
9. 新增 desktop_type_ref
10. 新增 desktop_get_text_ref
11. 新增 desktop_wait_for_control
12. 新增 desktop_close_popup
13. 新增 DesktopOpenAppSkill
14. 新增 DesktopSmokeTestSkill
15. 可选新增 TencentMeetingProbeSkill，仅用于启动 / 激活 / snapshot / refs_preview
16. 后端 skill_dispatcher 增加桌面调试类指令路由
17. 手机端展示 desktop snapshot_id、ref_count、refs_preview、active_window_title、error.code
18. README 补充 Windows 桌面自动化依赖、启动、验证说明
```

Phase 5 完成后，用户在手机端输入：

```text
测试桌面自动化
```

系统应完成：

```text
1. 后端识别为 DesktopSmokeTestSkill。
2. 云端下发 skill_call。
3. Agent 启动或激活记事本。
4. Agent 等待记事本窗口出现。
5. Agent 执行 desktop_snapshot。
6. Agent 基于 snapshot 返回的 ref_map 选择可输入 Edit ref。
7. Agent 使用 desktop_type_ref 输入一段非敏感测试文本。
8. Agent 重新 desktop_snapshot。
9. Agent 返回 final_observation。
10. 手机端实时展示步骤、窗口标题、snapshot_id、ref_count、refs_preview。
```

用户在手机端输入：

```text
识别腾讯会议窗口
```

系统只允许完成：

```text
1. 启动或激活腾讯会议。
2. 等待腾讯会议窗口出现。
3. 获取 desktop_snapshot。
4. 返回控件摘要。
```

禁止在 Phase 5 中继续点击“加入会议”“快速会议”或输入会议码。

---

## 3. 绝对红线

违反以下规则将导致后续重构。

### 3.1 不破坏 Phase 1 / Phase 2 / Phase 3 / Phase 4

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
9. BrowserOpenSkill
10. BrowserSmokeTestSkill
11. Movie_Play_Skill
12. Agent 心跳
13. Agent 断线重连
14. Mobile 实时展示
15. final_observation 标准外壳
16. EventReporter 负责 total_duration_ms 计算
17. Browser Tools 的 browser_snapshot / ref_map 主链路
18. Movie_Play_Skill 的视频播放验证与异常闭环
```

### 3.2 Agent 端禁止成为本地大脑

```text
1. Agent 端严禁加入 LLM。
2. Agent 端严禁 ReAct。
3. Agent 端严禁长期记忆。
4. Agent 端严禁复杂任务规划。
5. Agent 端严禁自行解释用户开放意图。
6. Agent 端严禁自行扩展任务范围。
```

Phase 5 的 DesktopSmokeTestSkill / TencentMeetingProbeSkill 都是确定性状态机，不是开放式 Agent。

### 3.3 禁止越界到 Phase 6

Phase 5 只做桌面工具与观察链路。

严禁提前实现：

```text
1. Meeting_Join_Skill
2. Meeting_Create_Quick_Skill
3. Meeting_Schedule_Skill
4. 输入会议码
5. 点击“加入会议”并进入会议
6. 点击“快速会议”并创建会议
7. 获取会议号并生成完整创建会议结果
8. 自动处理腾讯会议登录
9. 自动处理腾讯会议扫码
10. 自动输入手机号、密码、验证码
```

如果用户输入：

```text
加入腾讯会议，会议码1234
创建一个腾讯会议
```

Phase 5 仍必须返回 `UnsupportedTargetSkill` 或 Phase 5 专用未支持反馈，说明：

```text
Desktop Tools 已完成或正在验证，会议加入 / 创建将在 Phase 6 实现。
```

### 3.4 禁止坐标主流程

```text
1. 主流程必须使用 desktop_snapshot → ref_map → desktop_click_ref / desktop_type_ref。
2. 禁止固定坐标点击作为主流程。
3. 禁止截图识别作为主流程。
4. 禁止用 pyautogui 坐标替代 UIAutomation 控件定位。
5. 坐标点击如未来作为人工确认兜底，必须显式 fallback=true；Phase 5 默认不实现。
6. desktop_click_ref 失败时禁止直接降级为坐标点击。
```

### 3.5 desktop_find_control 使用边界

`desktop_find_control` 只允许作为云端 `tool_call` 的单步探测工具。

```text
1. Skill 内部禁止 import 或调用 desktop_find_control。
2. Skill 必须先调用 desktop_snapshot。
3. Skill 必须基于 snapshot 返回的 controls/ref_map 选择 ref。
4. desktop_find_control 只能暴露在 Tool Router 的 tool_call 分支中。
5. desktop_find_control 返回的 ref 仍必须写入当前 task 的 ref_map，并遵守 ref 生命周期规则。
6. 单元测试必须扫描 Skill 代码，确保没有 desktop_find_control 调用。
```

禁止写法：

```python
# 禁止
ref = desktop_find_control(name="加入会议", control_type="Button")
await desktop_click_ref(ref)
```

允许写法：

```python
# 允许
snapshot = await desktop_snapshot(window_title="记事本")
edit_ref = select_edit_ref_from_snapshot(snapshot)
await desktop_type_ref(ref=edit_ref, snapshot_id=snapshot.snapshot_id, text="LEBO CLAW desktop smoke test", clear=False)
```

### 3.6 禁止任意命令执行和敏感操作

```text
1. 不允许 shell_exec。
2. 不允许 subprocess.run(..., shell=True)。
3. 不允许执行 PowerShell。
4. 不允许执行 CMD。
5. 不允许修改注册表。
6. 不允许删除文件。
7. 不允许修改系统设置。
8. 不允许自动输入密码。
9. 不允许自动输入验证码。
10. 不允许自动支付。
11. 不允许发送消息。
12. 不允许修改会议设置。
```

---

## 4. Phase 5 与目标场景的关系

LEBO CLAW / 龙虾脑最终 MVP 要覆盖：

```text
1. 搜索一部热门电影并播放相关视频
2. 加入腾讯会议，会议码 1234
3. 创建一个腾讯会议
```

Phase 5 对三类输入的处理如下：

| 用户输入 | Phase 5 行为 |
|---|---|
| 搜索一部热门电影并播放相关视频 | 继续执行 Phase 4 的 Movie_Play_Skill |
| 测试桌面自动化 | 执行 DesktopSmokeTestSkill |
| 打开记事本并识别控件 | 执行 DesktopOpenAppSkill 或 DesktopSmokeTestSkill |
| 识别腾讯会议窗口 | 执行 TencentMeetingProbeSkill，仅观察，不加入、不创建 |
| 加入腾讯会议，会议码1234 | 返回 UnsupportedTargetSkill，提示 Phase 6 实现 |
| 创建一个腾讯会议 | 返回 UnsupportedTargetSkill，提示 Phase 6 实现 |

---

## 5. 推荐目录结构

请在 Phase 4 工程基础上增量调整为：

```text
lebo-claw/
├── AGENTS.md
├── PHASE1_TASK.md
├── PHASE2_TASK.md
├── PHASE3_TASK.md
├── PHASE4_TASK.md
├── PHASE5_TASK.md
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
│   │   ├── browser/
│   │   │   ├── __init__.py
│   │   │   ├── browser_session.py
│   │   │   ├── browser_security.py
│   │   │   ├── browser_refs.py
│   │   │   ├── browser_snapshot.py
│   │   │   ├── browser_tools.py
│   │   │   ├── browser_verify.py
│   │   │   └── browser_fallback.py
│   │   └── desktop/                         # Phase 5 新增
│   │       ├── __init__.py
│   │       ├── desktop_session.py
│   │       ├── desktop_security.py
│   │       ├── desktop_refs.py
│   │       ├── desktop_snapshot.py
│   │       ├── desktop_tools.py
│   │       ├── desktop_verify.py
│   │       └── desktop_debug.py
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
│   │   ├── browser_smoke_test_skill.py
│   │   ├── movie_play_skill.py
│   │   ├── desktop_open_app_skill.py         # Phase 5 新增
│   │   ├── desktop_smoke_test_skill.py       # Phase 5 新增
│   │   └── tencent_meeting_probe_skill.py    # Phase 5 可选，仅观察
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── style.css
├── requirements.txt
└── README.md
```

### 5.1 文件职责说明

| 文件 | 职责 |
|---|---|
| `desktop_session.py` | 管理 UIAutomation / pywinauto 连接、窗口查找、应用激活 |
| `desktop_security.py` | 应用白名单、输入文本限制、窗口标题限制、敏感控件拦截 |
| `desktop_refs.py` | DesktopRef 数据类、DesktopRefStore、snapshot_id、ref 生命周期 |
| `desktop_snapshot.py` | 从 UIAutomation 控件树生成 controls、refs_preview、ref_map |
| `desktop_tools.py` | 对外提供 desktop_launch_app / snapshot / click_ref / type_ref 等 API |
| `desktop_verify.py` | 桌面轻量验证，如 verify_window_exists、verify_text_present |
| `desktop_debug.py` | desktop_print_control_identifiers、控件树文本输出 |
| `desktop_open_app_skill.py` | 启动 / 激活白名单应用并返回 snapshot |
| `desktop_smoke_test_skill.py` | 记事本端到端验证 desktop_snapshot → ref → type_ref |
| `tencent_meeting_probe_skill.py` | 仅启动 / 激活 / 观察腾讯会议窗口，为 Phase 6 做控件调研 |

---

## 6. requirements.txt 更新

在现有依赖基础上增加：

```txt
pywinauto>=0.6.8,<0.7
comtypes>=1.2.0,<2.0
Pillow>=10.0.0,<12.0
psutil>=5.9.0,<8.0
```

说明：

```text
1. pywinauto 使用 backend="uia" 作为默认后端。
2. UIA 不稳定时允许在工具内部受控 fallback 到 backend="win32"。
3. Pillow 仅用于截图压缩或缩略图处理。
4. psutil 用于进程和系统状态辅助，不用于任意命令执行。
```

README 必须补充：

```bash
pip install -r requirements.txt
```

Windows 注意事项：

```text
1. 必须在 Windows 环境运行 Agent。
2. 建议使用 Python 3.10 或 3.11。
3. 如果 UIAutomation 无法识别部分应用，先用 desktop_print_control_identifiers 调试。
4. 不要求管理员权限；如目标应用以管理员权限运行，普通权限 Agent 可能无法控制，应返回 PERMISSION_DENIED。
```

---

## 7. 通信协议保持不变

Phase 5 必须继续沿用 Phase 1 / Phase 2 / Phase 3 / Phase 4 的通信协议。

### 7.1 Cloud → Agent：skill_call

Phase 5 新增允许的 skill_name：

```text
DesktopOpenAppSkill
DesktopSmokeTestSkill
TencentMeetingProbeSkill
```

示例：

```json
{
  "type": "skill_call",
  "task_id": "task-4f9a2c1b",
  "skill_name": "DesktopSmokeTestSkill",
  "params": {
    "app_name": "notepad",
    "text": "LEBO CLAW desktop smoke test"
  },
  "observation_level": "full",
  "timeout_ms": 90000
}
```

### 7.2 Agent → Cloud：step_update

字段名必须保持 Phase 1 / Phase 2 / Phase 3 / Phase 4 格式，不得改为驼峰：

```json
{
  "type": "step_update",
  "task_id": "task-4f9a2c1b",
  "skill_name": "DesktopSmokeTestSkill",
  "step_index": 1,
  "step_name": "启动记事本",
  "status": "done",
  "message": "已启动或激活记事本",
  "screenshot_thumbnail": null,
  "progress": {
    "current_step": 1,
    "estimated_total_steps": 5,
    "percentage": 20
  },
  "timestamp": 1717891234567
}
```

### 7.3 Agent → Cloud：task_complete

`final_observation` 必须继续使用 Phase 2 标准外壳，并允许在 `data` 中放入 desktop 结构：

```json
{
  "type": "task_complete",
  "task_id": "task-4f9a2c1b",
  "skill_name": "DesktopSmokeTestSkill",
  "status": "success",
  "message": "桌面自动化链路验证完成",
  "final_observation": {
    "level": "full",
    "screenshot_thumbnail": "data:image/webp;base64,...",
    "active_window_title": "无标题 - 记事本",
    "data": {
      "desktop": {
        "window_title": "无标题 - 记事本",
        "window_handle": 123456,
        "snapshot_id": "dsnap-0002",
        "ref_count": 8,
        "refs_preview": [
          {
            "ref": "dref_001",
            "name": "文本编辑器",
            "control_type": "Edit",
            "auto_id": "15",
            "enabled": true,
            "visible": true,
            "interactable": true
          }
        ]
      },
      "typed_text": "LEBO CLAW desktop smoke test"
    },
    "error": null,
    "timestamp": 1717891234567
  },
  "total_steps": 5,
  "total_duration_ms": 3200
}
```

### 7.4 total_steps 语义

```text
task_complete.total_steps = 实际发送的 step_update 数量。
```

不是逻辑阶段数，也不是工具调用次数。

---

## 8. Desktop ToolResult 统一结构

所有 Desktop Tools 必须复用 Phase 2 已定义的统一 ToolResult 结构。

```python
class ToolResult:
    status: str          # success | failed | timeout | error
    message: str
    data: dict
    observation: dict
    error: dict | None
    duration_ms: int
```

硬性要求：

```text
1. 禁止 Python ToolResult 返回 ok 字段。
2. 成功统一 status="success"。
3. 失败统一 status="failed" 或 status="timeout"。
4. error 必须使用结构化 dict。
5. 所有异常都必须捕获并转换为 ToolResult，不能让 Agent 崩溃。
```

---

## 9. DesktopRef 与 ref 生命周期

### 9.1 DesktopRef 数据类

在 `agent/tools/desktop/desktop_refs.py` 中定义：

```python
from dataclasses import dataclass
from typing import Optional, Any

@dataclass
class DesktopRef:
    ref: str
    snapshot_id: str
    name: Optional[str]
    control_type: Optional[str]
    auto_id: Optional[str]
    runtime_id: Optional[str]
    class_name: Optional[str]
    tree_path: list[int]
    bounding_box: dict
    window_title: str
    window_handle: int
    enabled: bool
    visible: bool
    editable: bool
    is_password: bool
    interactable: bool
    value: Optional[str]
    source: str  # "uia" | "win32" | "merged"
    raw: Any     # 内部对象，不得进入 final_observation
```

说明：

```text
1. raw 可保存 UIA wrapper / element_info / runtime info，仅在 Agent 内部使用。
2. final_observation 不得序列化 raw。
3. interactable 由 snapshot 阶段计算。
4. editable 由 control_type、pattern、class_name 等综合判断。
5. is_password 必须在 snapshot 阶段判断，type_ref 不得另写一套密码判断。
```

### 9.1.1 DesktopRef 字段计算规则（V1.1 补充）

`DesktopRef` 的 `interactable`、`editable`、`is_password` 必须在 `desktop_snapshot` 阶段统一计算，`desktop_click_ref` / `desktop_type_ref` 不得各自实现一套判断逻辑。

#### A. interactable 计算公式

```python
INTERACTABLE_CONTROL_TYPES = {
    "Button",
    "Edit",
    "CheckBox",
    "RadioButton",
    "ComboBox",
    "ListItem",
    "MenuItem",
    "TabItem",
}

interactable = (
    visible
    and enabled
    and not is_password
    and (
        control_type in INTERACTABLE_CONTROL_TYPES
        or has_invoke_pattern
        or has_value_pattern
        or has_toggle_pattern
        or has_selection_item_pattern
    )
)
```

硬性要求：

```text
1. Text / Pane / Group / Window 默认不得标记为 interactable=true。
2. Text / Pane / Group / Window 只有在明确存在可调用 UIA pattern 时，才允许 interactable=true。
3. Button 即使 name 为空，也可以 interactable=true，但 refs_preview 排序应降低。
4. Edit 如 visible=true、enabled=true 且非密码字段，通常 interactable=true。
5. disabled、offscreen、不可见、密码字段，一律 interactable=false。
```

#### B. editable 计算公式

```python
EDITABLE_CONTROL_TYPES = {"Edit", "Document", "ComboBox"}
EDITABLE_CLASS_HINTS = {"Edit", "RichEdit", "RichEditD2DPT", "TextBox"}

editable = (
    visible
    and enabled
    and not is_password
    and (
        control_type in EDITABLE_CONTROL_TYPES
        or has_value_pattern
        or any(hint.lower() in (class_name or "").lower() for hint in EDITABLE_CLASS_HINTS)
    )
)
```

硬性要求：

```text
1. editable=true 不等于一定可以 type_ref 成功，type_ref 仍需二次校验。
2. ComboBox editable=true 时，type_ref 只能在明确支持 ValuePattern 或可输入时执行。
3. 非测试应用中 clear=true 默认禁止。
```

#### C. is_password 计算规则（V1.2 修正）

`is_password` 必须在 `desktop_snapshot` 阶段统一判断，用于阻断密码、验证码、OTP 等敏感输入。

V1.2 明确：不得将单独的 `code`、`meeting code`、`会议码`、`会议号` 直接判定为密码字段。会议码属于会议业务参数，不是密码字段。

```python
PASSWORD_KEYWORDS = [
    "password",
    "passwd",
    "pwd",
    "密码",
    "口令",
    "verification code",
    "验证码",
    "otp",
    "one-time password",
    "one time password",
]

PASSWORD_CLASS_HINTS = [
    "password",
    "secure",
]

NON_PASSWORD_CODE_HINTS = [
    "meeting code",
    "meeting id",
    "会议码",
    "会议号",
    "邀请码",
    "invite code",
    "room code",
]

text_for_detection = " ".join([
    str(name or ""),
    str(auto_id or ""),
    str(class_name or ""),
]).lower()

looks_like_non_password_code = any(
    hint.lower() in text_for_detection
    for hint in NON_PASSWORD_CODE_HINTS
)

is_password = (
    uia_is_password is True
    or (
        not looks_like_non_password_code
        and (
            any(k.lower() in text_for_detection for k in PASSWORD_KEYWORDS)
            or any(k.lower() in (class_name or "").lower() for k in PASSWORD_CLASS_HINTS)
        )
    )
)
```

硬性要求：

```text
1. 只要 is_password=true，desktop_type_ref 必须返回 PASSWORD_INPUT_BLOCKED。
2. password / 验证码 / OTP / 手机号登录相关输入框不得进入 DesktopSmokeTestSkill 的候选输入控件。
3. is_password 判断必须避免把“会议码 / 会议号 / Meeting ID / Meeting Code”误判为密码。
4. 单独的 code 不得作为 password 关键词；只能使用 verification code / 验证码 / OTP 等明确敏感词。
5. Phase 6 输入会议码时，desktop_type_ref 可以在 meeting_code_input 且 is_password=false 的 ref 上执行。
6. 如控件同时命中 password 与 meeting code 语义，优先按 is_password=true 阻断，并要求人工确认。
```

### 9.2 ref 命名规则

```text
snapshot_id: dsnap-0001, dsnap-0002, dsnap-0003...
ref:         dref_001, dref_002, dref_003...
```

说明：

```text
1. Desktop snapshot 使用 dsnap 前缀。
2. Browser snapshot 继续使用 bsnap 前缀。
3. Desktop ref 使用 dref_ 前缀，避免和 browser bref_ 混淆。
4. ref 只在当前 task 内有效。
5. ref 不得跨 task 复用。
6. ref 不得暴露 UIA 内部对象。
```

### 9.3 snapshot_id 过期硬规则

每次执行 `desktop_snapshot`：

```text
1. 生成新的 snapshot_id。
2. 清空旧 desktop ref_map。
3. 重新从 dref_001 开始生成 ref。
4. 将所有 DesktopRef.snapshot_id 绑定为当前 snapshot_id。
5. 更新 current_snapshot_id。
6. 旧 ref 默认失效。
```

执行 `desktop_click_ref` / `desktop_type_ref` / `desktop_get_text_ref` 时必须传入：

```python
async def desktop_click_ref(ref: str, snapshot_id: str) -> ToolResult:
    ...

async def desktop_type_ref(ref: str, snapshot_id: str, text: str, clear: bool = False) -> ToolResult:
    ...

async def desktop_get_text_ref(ref: str, snapshot_id: str) -> ToolResult:
    ...
```

校验规则：

```text
1. ref 不存在，返回 REF_NOT_FOUND。
2. ref.snapshot_id != current_snapshot_id，返回 REF_EXPIRED。
3. 调用方传入 snapshot_id != current_snapshot_id，返回 REF_EXPIRED。
4. ref.snapshot_id != 调用方传入 snapshot_id，返回 REF_EXPIRED。
5. ref.window_handle 与当前窗口句柄不一致，返回 REF_EXPIRED 或 WINDOW_CHANGED。
6. 控件不可见、不可用、不可交互，返回 ELEMENT_NOT_INTERACTABLE。
7. 控件为密码字段，type_ref 返回 PASSWORD_INPUT_BLOCKED。
```

### 9.4 DesktopRefStore

建议实现：

```python
class DesktopRefStore:
    def __init__(self):
        self.current_snapshot_id = None
        self.refs = {}
        self.snapshot_counter = 0
        self.window_handle = None
        self.window_title = None

    def new_snapshot(self, window_title: str, window_handle: int) -> str:
        ...

    def add_ref(self, desktop_ref: DesktopRef) -> None:
        ...

    def get_ref(self, ref: str, snapshot_id: str) -> DesktopRef:
        ...

    def clear(self) -> None:
        ...
```

---

## 10. Desktop Tools 详细要求

### 10.1 desktop_launch_app

参数：

```json
{
  "app_name": "notepad"
}
```

允许应用白名单：

```text
notepad
calc
mspaint
tencent_meeting
```

说明：

```text
1. notepad / calc / mspaint 用于桌面能力验证。
2. tencent_meeting 仅用于 Phase 5 窗口观察和控件调研。
3. 非白名单返回 APP_NOT_ALLOWED。
4. 应用不存在返回 APP_NOT_FOUND。
5. 不允许把用户输入直接拼接到命令行。
6. Windows 应用路径必须在 desktop_security.py 中固定配置。
7. 允许使用 subprocess.Popen([...], shell=False) 启动固定路径或系统已知安全程序。
```

返回 data：

```json
{
  "app_name": "notepad",
  "launched": true,
  "process_id": 1234
}
```

### 10.2 desktop_list_windows

参数：无。

要求：

```text
1. 返回当前可见顶层窗口列表。
2. 过滤空标题窗口。
3. 返回 title、handle、process_id、class_name、visible、enabled。
4. 不返回敏感窗口内容。
```

返回 data：

```json
{
  "windows": [
    {
      "title": "无标题 - 记事本",
      "handle": 123456,
      "process_id": 2222,
      "class_name": "Notepad",
      "visible": true,
      "enabled": true
    }
  ]
}
```

### 10.3 desktop_wait_for_window

参数：

```json
{
  "title_contains": "记事本",
  "timeout_ms": 15000
}
```

要求：

```text
1. 每 500ms 检查一次窗口。
2. timeout_ms 默认 15000，最大 30000。
3. 找到窗口后返回 window_title 和 window_handle。
4. 超时返回 TIMEOUT。
```

### 10.4 desktop_activate_window

参数：

```json
{
  "window_handle": 123456
}
```

要求：

```text
1. 优先通过 handle 激活。
2. handle 缺失时可通过 title_contains 查找。
3. 激活失败返回 WINDOW_ACTIVATE_FAILED。
4. 不允许激活非白名单目标窗口执行敏感操作。
```

### 10.5 desktop_snapshot

参数：

```json
{
  "window_title": "记事本",
  "window_handle": 123456,
  "max_depth": 6,
  "include_screenshot": true
}
```

要求：

```text
1. 使用 pywinauto backend="uia" 获取窗口控件树。
2. UIA 失败时允许受控 fallback 到 backend="win32"，并在 data.fallbacks 记录。
3. 必须生成 snapshot_id，格式 dsnap-0001。
4. 必须生成 dref_001 开始的 ref。
5. 必须写入 DesktopRefStore。
6. 必须返回 controls 和 refs_preview。
7. refs_preview 最多返回前 30 个可见 / 关键控件，避免手机端过载。
8. controls 可以按 max_depth 裁剪。
9. 失败时 observation_level 必须为 full。
10. include_screenshot=true 时返回 screenshot_thumbnail，必要时返回 screenshot_full。
```

控件字段至少包括：

```json
{
  "ref": "dref_001",
  "name": "文本编辑器",
  "control_type": "Edit",
  "auto_id": "15",
  "class_name": "RichEditD2DPT",
  "runtime_id": "42.1001.3",
  "tree_path": [0, 1, 0],
  "bounding_box": {"x": 120, "y": 150, "w": 800, "h": 500},
  "enabled": true,
  "visible": true,
  "editable": true,
  "is_password": false,
  "interactable": true,
  "value": ""
}
```

### 10.5.1 desktop_snapshot 控件数量上限（V1.1 补充）

为了避免大型桌面应用 UIA 树过大，`desktop_snapshot` 必须设置明确上限。

```python
MAX_CONTROLS_IN_SNAPSHOT = 100
MAX_REFS_PREVIEW = 30
MAX_CONTROL_TEXT_LENGTH = 120
MAX_CONTROLS_DUMP_CHARS = 12000
MAX_SNAPSHOT_DURATION_MS = 8000
```

硬性要求：

```text
1. controls 最多返回 100 个经过优先级筛选的控件。
2. refs_preview 最多返回 30 个。
3. 单个控件 name/value 文本最多 120 字符，超过必须截断。
4. desktop_print_control_identifiers 的 controls_dump 最多 12000 字符，超过必须截断并标记 truncated=true。
5. 原始完整 UIA 树不得进入 final_observation。
6. 如果控件超过上限，data.desktop 必须返回 controls_truncated=true 和 total_controls_detected。
```

返回示例：

```json
{
  "desktop": {
    "snapshot_id": "dsnap-0001",
    "ref_count": 100,
    "refs_preview": [],
    "controls": [],
    "controls_truncated": true,
    "total_controls_detected": 236,
    "max_controls": 100
  }
}
```

### 10.5.2 UIA → win32 fallback 规则（V1.1 补充）

`desktop_snapshot` 必须默认使用 `backend="uia"`，只有满足明确条件时才能 fallback 到 `backend="win32"`。

#### A. fallback 触发条件

```text
允许触发 win32 fallback 的条件：
1. backend="uia" 初始化异常。
2. 目标窗口 UIA 连接失败。
3. desktop_snapshot 抛出 UIA 相关异常。
4. UIA snapshot 超时。
5. UIA controls_count == 0。
6. UIA 返回控件树但关键字段全部为空，可记录 warning；不一定立即 fallback。
```

#### B. fallback 执行流程

```python
# 1. 先尝试 backend="uia"
# 2. 如果命中允许条件，记录 fallback_reason
# 3. 再尝试 backend="win32"
# 4. win32 成功后，data.desktop.backend="win32"
# 5. 每个 win32 ref 的 source="win32"
# 6. 如 UIA 与 win32 两套数据均存在且经过去重合并，source 才允许为 "merged"
```

#### C. fallback 数据要求

```text
1. fallback 必须写入 data.desktop.fallbacks。
2. fallback_reason 必须可读，不能只写 exception object。
3. win32 缺失 automation_id / runtime_id 时填 null，不得伪造。
4. fallback 后仍必须生成 dsnap 与 dref。
5. fallback 后仍必须遵守 controls 数量上限。
6. fallback 后仍禁止坐标主流程。
```

返回示例：

```json
{
  "desktop": {
    "backend": "win32",
    "fallbacks": [
      {
        "from": "uia",
        "to": "win32",
        "reason": "UIA controls_count == 0",
        "timestamp": 1717891234567
      }
    ]
  }
}
```

### 10.5.3 screenshot 实现规范（V1.1 补充）

截图只用于手机端展示和异常辅助，不得用于主流程控件定位。

#### A. 截图优先级

```text
1. 优先活动窗口截图。
2. 活动窗口截图失败，再使用全屏截图兜底。
3. 截图失败不得影响 desktop_snapshot 的结构化 controls 返回。
4. 截图不得用于 ref 选择、点击定位、输入定位。
```

#### B. 推荐实现

```text
1. 优先使用 pywinauto wrapper.capture_as_image() 获取目标窗口截图。
2. capture_as_image 失败时，可使用 PIL.ImageGrab 兜底。
3. Windows 兼容问题较多时，可在 desktop_session.py 中封装 screenshot provider。
```

#### C. 缩略图与大小限制

```text
1. screenshot_thumbnail 最大宽度 640px，等比缩放。
2. screenshot_thumbnail 推荐 webp 格式，quality=80。
3. screenshot_thumbnail 使用 data:image/webp;base64,...。
4. screenshot_full 只在 full observation 或异常时返回。
5. screenshot_full 最大 500KB，超过则只返回 screenshot_thumbnail。
6. 截图失败时 screenshot_thumbnail=null，并在 data.desktop.screenshot_error 写入非致命错误说明。
```

### 10.6 desktop_click_ref

参数：

```json
{
  "ref": "dref_003",
  "snapshot_id": "dsnap-0001"
}
```

执行流程：

```text
1. 校验 ref 和 snapshot_id。
2. 校验窗口仍存在。
3. 激活目标窗口。
4. 重新定位 UIA 控件对象。
5. 校验 enabled / visible / interactable。
6. 优先使用 invoke pattern。
7. invoke 不可用时使用 click_input。
8. 点击失败返回 ELEMENT_NOT_INTERACTABLE，不得自动坐标点击。
9. 点击后根据 observation_level 返回 light / full observation。
```

### 10.7 desktop_type_ref

参数：

```json
{
  "ref": "dref_001",
  "snapshot_id": "dsnap-0001",
  "text": "LEBO CLAW desktop smoke test",
  "clear": false
}
```

要求：

```text
1. text 最大长度 200 字符。
2. 禁止输入密码、验证码、手机号、身份证号等敏感信息。
3. ref.is_password=true 时必须返回 PASSWORD_INPUT_BLOCKED。
4. ref.editable=false 时返回 REF_NOT_EDITABLE。
5. 优先使用 set_edit_text / type_keys 的安全方式。
6. clear=true 只允许在测试应用中使用。
7. 输入完成后可调用 desktop_get_text_ref 验证。
```

### 10.8 desktop_get_text_ref

参数：

```json
{
  "ref": "dref_001",
  "snapshot_id": "dsnap-0001"
}
```

要求：

```text
1. 优先读取 value pattern。
2. 无 value 时读取 window_text / texts。
3. 对超长文本截断到 500 字符。
4. 不读取密码字段。
```

### 10.9 desktop_wait_for_control

参数：

```json
{
  "window_title": "记事本",
  "name_contains": "文本",
  "control_type": "Edit",
  "timeout_ms": 10000
}
```

要求：

```text
1. 仅用于 Tool 层或云端 tool_call 探测。
2. Skill 主流程仍应优先通过 desktop_snapshot 返回的 controls 选择 ref。
3. 找到控件时必须写入当前 ref_map。
4. 超时返回 ELEMENT_NOT_FOUND 或 TIMEOUT。
```

### 10.10 desktop_print_control_identifiers

参数：

```json
{
  "window_title": "腾讯会议",
  "depth": 6
}
```

要求：

```text
1. 用于调试 UIA 控件树。
2. 返回纯文本 controls_dump。
3. 手机端可折叠展示。
4. 不作为 Skill 主流程默认步骤。
5. 发生 ELEMENT_NOT_FOUND 时，云端可单步调用。
```

### 10.10.1 desktop_find_control（Cloud probing only，V1.1 补充）

`desktop_find_control` 是云端单步探测工具，不是 Skill 主流程 API。

函数签名建议：

```python
async def desktop_find_control(
    window_title: str | None = None,
    window_handle: int | None = None,
    name: str | None = None,
    control_type: str | None = None,
    auto_id: str | None = None,
    timeout_ms: int = 5000,
) -> ToolResult:
    """
    Cloud probing only.
    Skill flow must not call this function.
    If found, the result must be written into current DesktopRefStore.
    """
```

调用边界：

```text
1. 只能通过 Cloud → Agent 的 tool_call 调用。
2. 不得被 DesktopSmokeTestSkill 调用。
3. 不得被 TencentMeetingProbeSkill 调用。
4. 不得被未来 Meeting_Join_Skill / Meeting_Create_Quick_Skill 直接 import。
5. 找到控件后，必须写入当前 DesktopRefStore，生成 dref。
6. 返回结果必须包含 snapshot_id、ref、source、matched_by。
7. 不允许绕过 desktop_snapshot/ref_map 直接操作返回的 raw 控件。
```

返回示例：

```json
{
  "status": "success",
  "data": {
    "snapshot_id": "dsnap-0002",
    "ref": "dref_018",
    "matched_by": {
      "name": "加入会议",
      "control_type": "Button",
      "auto_id": null
    },
    "source": "uia"
  },
  "error": null
}
```

### 10.11 desktop_close_popup

参数：

```json
{
  "popup_title_contains": "提示"
}
```

要求：

```text
1. 只允许关闭非敏感弹窗。
2. 登录、支付、权限、验证码、安全警告弹窗不得自动关闭。
3. 每个 task 最多自动关闭 1 次。
4. 关闭后必须重新 desktop_snapshot。
5. 无法判断弹窗性质时进入 human_confirmation_required。
```

---

## 11. desktop_snapshot 数据源与控件提取策略

### 11.1 总体原则

`desktop_snapshot` 必须优先使用 UIAutomation 控件树。

```text
主数据源：pywinauto backend="uia"
兜底数据源：pywinauto backend="win32"
辅助数据源：窗口截图，仅用于展示和异常辅助，不用于主流程定位
```

### 11.2 UIA 控件保留优先级

优先保留：

```text
1. Button
2. Edit
3. Text
4. CheckBox
5. RadioButton
6. ComboBox
7. List
8. ListItem
9. MenuItem
10. TabItem
11. Pane
12. Window
```

### 11.3 refs_preview 筛选规则

`refs_preview` 不应把全部控件无脑塞给手机端。

优先展示：

```text
1. visible=true 且 enabled=true 的 Button / Edit
2. name 非空的关键控件
3. auto_id 非空的关键控件
4. editable=true 的输入控件
5. control_type 属于 Button / Edit / ComboBox / CheckBox / RadioButton 的控件
```

每条 refs_preview 至少包含：

```json
{
  "ref": "dref_001",
  "name": "加入会议",
  "control_type": "Button",
  "auto_id": "joinMeetingBtn",
  "enabled": true,
  "visible": true,
  "editable": false,
  "interactable": true
}
```

### 11.4 tree_path 生成规则

```text
1. 根窗口 tree_path=[]。
2. 第一层子控件 tree_path=[0]、[1]、[2]。
3. 第二层子控件 tree_path=[0,0]、[0,1]。
4. tree_path 必须稳定反映本次 snapshot 的树结构。
5. tree_path 可作为 UIA 控件回查依据之一，但不是唯一依据。
```

### 11.5 控件去重规则

```text
1. 同一个 runtime_id 的控件只生成一个 ref。
2. runtime_id 缺失时，使用 auto_id + control_type + bounding_box + tree_path 去重。
3. 不允许仅用 name + control_type 去重，因为同名按钮可能有多个。
4. 如果 UIA 与 win32 都发现疑似同一控件，source="merged"。
```

---

### 11.6 desktop_verify.py 规范（V1.1 补充）

`desktop_verify.py` 只提供桌面工具链的轻量验证能力，不提前实现腾讯会议业务验证。

允许实现的函数：

```python
async def verify_window_exists(
    title_contains: str,
    timeout_ms: int = 5000,
) -> ToolResult:
    """验证目标窗口是否存在。"""

async def verify_control_visible(
    ref: str,
    snapshot_id: str,
) -> ToolResult:
    """验证 ref 对应控件仍可见。"""

async def verify_text_present(
    ref: str,
    snapshot_id: str,
    expected_contains: str,
) -> ToolResult:
    """验证控件文本包含期望内容，用于 DesktopSmokeTestSkill。"""
```

禁止在 Phase 5 实现：

```text
1. verify_meeting_joined
2. verify_meeting_created
3. verify_meeting_code_input_success
4. verify_in_meeting_room
5. verify_quick_meeting_success
```

说明：上述能力属于 Phase 6 Meeting Skills。

## 12. Skill 层 ref 选择规则

Skill 层不能“看到 name 像目标元素就直接操作”，必须优先选择可交互、可执行的 ref。

以 DesktopSmokeTestSkill 查找记事本输入区为例：

```text
1. control_type="Edit" 且 visible=true、enabled=true、editable=true、interactable=true
2. name / class_name / auto_id 命中记事本文本区特征
3. bounding_box 面积较大，优先认为是主编辑区
4. is_password=false
5. 如果多个候选，选择面积最大且可编辑的 Edit 控件
6. 如果没有可编辑 ref，返回 ELEMENT_NOT_FOUND，不得用坐标点击
```

以 TencentMeetingProbeSkill 为例：

```text
1. 只识别并返回“加入会议”“快速会议”“会议号”等候选控件。
2. 不点击这些控件。
3. 不输入任何会议码。
4. 不进入真实会议流程。
5. 只把候选 controls 放入 final_observation.data.desktop.meeting_candidates。
```

---

## 13. 新增 Skill 设计

### 13.1 DesktopOpenAppSkill

文件：`agent/skills/desktop_open_app_skill.py`

目标：启动或激活白名单桌面应用，并返回窗口 snapshot。

支持输入：

```text
打开记事本
打开计算器
打开画图
识别腾讯会议窗口
```

流程：

```text
1. desktop_launch_app(app_name)
2. desktop_wait_for_window(title_contains)
3. desktop_activate_window(window_handle)
4. desktop_snapshot(window_handle, include_screenshot=true)
5. send_task_complete
```

注意：

```text
1. app_name 必须来自后端规则分发，不允许 Agent 自行猜测。
2. 非白名单应用返回 APP_NOT_ALLOWED。
3. 腾讯会议只允许打开 / snapshot，不允许操作业务按钮。
```

### 13.2 DesktopSmokeTestSkill

文件：`agent/skills/desktop_smoke_test_skill.py`

目标：端到端验证 desktop_snapshot → ref_map → type_ref → get_text_ref。

默认使用记事本。

流程：

```text
1. desktop_launch_app("notepad")
2. desktop_wait_for_window(title_contains="记事本")
3. desktop_activate_window(window_handle)
4. desktop_snapshot(window_handle, include_screenshot=true)
5. 从 snapshot.controls 中选择可编辑 Edit ref
6. desktop_type_ref(ref, snapshot_id, text="LEBO CLAW desktop smoke test", clear=False)
7. desktop_get_text_ref(ref, snapshot_id)
8. desktop_snapshot(window_handle, include_screenshot=true)
9. send_task_complete
```

禁止：

```text
1. 禁止调用 desktop_find_control。
2. 禁止坐标点击。
3. 禁止保存文件。
4. 禁止关闭记事本时自动处理“是否保存”弹窗。
5. 禁止删除或覆盖用户文件。
```

### 13.2.1 DesktopSmokeTestSkill ref 选择补充（V1.1）

DesktopSmokeTestSkill 选择输入控件时必须满足：

```text
1. control_type == "Edit" 或 editable=true。
2. visible=true。
3. enabled=true。
4. is_password=false。
5. interactable=true。
6. name / auto_id / class_name 不包含 password、密码、验证码、otp、phone、手机号等敏感词。
7. 优先选择窗口主编辑区，不选择搜索框、文件名输入框、登录输入框。
```

选择顺序建议：

```text
1. editable=true 且 control_type="Edit" 且 bounding_box 面积最大。
2. class_name 包含 RichEdit / Edit / TextBox。
3. name 包含“文本编辑器”或英文编辑区描述。
4. 仍找不到时返回 ELEMENT_NOT_FOUND，不得调用 desktop_find_control。
```

### 13.3 TencentMeetingProbeSkill（可选但推荐）

文件：`agent/skills/tencent_meeting_probe_skill.py`

目标：为 Phase 6 做腾讯会议 UI 控件调研，只观察，不执行加入 / 创建。

流程：

```text
1. desktop_launch_app("tencent_meeting")
2. desktop_wait_for_window(title_contains="腾讯会议")
3. desktop_activate_window(window_handle)
4. desktop_snapshot(window_handle, include_screenshot=true)
5. 按 §13.3.1 MEETING_CANDIDATE_PATTERNS 从 controls 中提取 meeting_candidates。
6. meeting_candidates 必须使用 §13.3.2 标准结构。
7. send_task_complete
```

硬限制：

```text
1. 不点击“加入会议”。
2. 不点击“快速会议”。
3. 不输入会议码。
4. 不处理登录。
5. meeting_candidates 只是 Phase 6 的控件调研输出，不得被 Phase 5 Skill 用于点击或输入。
6. 如出现登录 / 扫码 / 权限弹窗，返回 LOGIN_REQUIRED 或 PERMISSION_DENIED，并进入 human_confirmation_required。
```

#### 13.3.1 MEETING_CANDIDATE_PATTERNS（V1.2 新增）

`TencentMeetingProbeSkill` 必须使用显式规则表识别候选控件，禁止只用“name 包含加入/快速/会议码”的散落判断。

```python
MEETING_CANDIDATE_PATTERNS = {
    "join_meeting": {
        "name_contains": [
            "加入会议",
            "Join Meeting",
        ],
        "weak_name_contains": [
            "加入",
            "Join",
        ],
        "control_types": ["Button"],
        "exclude_name_contains": [
            "加入群",
            "加入群组",
            "Join Group",
            "Join Team",
        ],
    },
    "quick_meeting": {
        "name_contains": [
            "快速会议",
            "快速开会",
            "Quick Meeting",
            "New Meeting",
        ],
        "weak_name_contains": [
            "快速",
            "Quick",
        ],
        "control_types": ["Button"],
        "exclude_name_contains": [],
    },
    "schedule_meeting": {
        "name_contains": [
            "预定会议",
            "预约会议",
            "Schedule Meeting",
            "Schedule",
        ],
        "weak_name_contains": [
            "预定",
            "预约",
            "Schedule",
        ],
        "control_types": ["Button"],
        "exclude_name_contains": [],
    },
    "meeting_code_input": {
        "name_contains": [
            "会议号",
            "会议码",
            "Meeting ID",
            "Meeting Code",
            "Meeting Number",
        ],
        "weak_name_contains": [
            "会议",
            "ID",
            "Code",
        ],
        "control_types": ["Edit", "ComboBox"],
        "exclude_name_contains": [
            "验证码",
            "Verification Code",
            "Password",
            "密码",
        ],
    },
    "display_name_input": {
        "name_contains": [
            "您的名称",
            "显示名称",
            "Name",
            "Display Name",
        ],
        "weak_name_contains": [
            "名称",
            "Name",
        ],
        "control_types": ["Edit"],
        "exclude_name_contains": [
            "会议名称",
            "Meeting Name",
            "Password",
            "密码",
        ],
    },
}
```

匹配规则：

```text
1. control_type 必须命中对应 candidate_type 的 control_types，否则不得作为 high / medium 候选。
2. name 命中 name_contains 且未命中 exclude_name_contains，confidence=high。
3. name 只命中 weak_name_contains 且 control_type 匹配，confidence=medium。
4. 字段不完整但疑似相关，只能 confidence=low，并必须写明 matched_rule。
5. 命中 exclude_name_contains 的控件必须丢弃，不得进入 meeting_candidates。
6. is_password=true 的控件不得作为 meeting_code_input，但可以作为 password_like_blocked 诊断项放入 debug 字段，不进入主候选列表。
7. meeting_code_input 中的“会议码 / Meeting Code”不得因包含 code 被判定为 is_password。
```

#### 13.3.2 meeting_candidates 标准数据结构（V1.2 新增）

`TencentMeetingProbeSkill` 输出的每一个候选控件必须使用以下结构：

```json
{
  "candidate_type": "join_meeting",
  "ref": "dref_003",
  "snapshot_id": "dsnap-0001",
  "name": "加入会议",
  "control_type": "Button",
  "automation_id": "btnJoinMeeting",
  "class_name": "Button",
  "confidence": "high",
  "matched_rule": "candidate_type=join_meeting; name_contains='加入会议'; control_type=Button",
  "exclude_checked": true,
  "source": "uia",
  "bounding_box": {
    "x": 100,
    "y": 200,
    "width": 160,
    "height": 48
  }
}
```

字段要求：

| 字段 | 要求 |
|---|---|
| `candidate_type` | 必填，取值见 MEETING_CANDIDATE_PATTERNS 的 key |
| `ref` | 必填，必须来自当前 desktop_snapshot 的 ref_map |
| `snapshot_id` | 必填，必须等于当前 dsnap |
| `name` | 可为空字符串，不得省略 |
| `control_type` | 必填 |
| `automation_id` | 可为 null，不得伪造 |
| `class_name` | 可为 null |
| `confidence` | 必填，只能为 high / medium / low |
| `matched_rule` | 必填，说明命中的关键词与 control_type |
| `exclude_checked` | 必填，表示已执行排除词检查 |
| `source` | 必填，只能为 uia / win32 / merged |
| `bounding_box` | 可为 null；存在时必须是 x/y/width/height |

候选列表排序：

```text
1. confidence=high 在前，medium 次之，low 最后。
2. 同一 confidence 下，join_meeting / quick_meeting / meeting_code_input 优先。
3. 同一 candidate_type 下，优先 automation_id 非空、bounding_box 面积合理、visible=true 的控件。
4. 最多返回 20 个 meeting_candidates。
```

禁止输出：

```text
1. 不得输出 password / 验证码 / OTP 输入框作为 meeting_code_input。
2. 不得输出已经命中 exclude_name_contains 的控件。
3. 不得输出非当前 snapshot_id 的 ref。
4. 不得为了凑候选而调用 desktop_find_control。
5. 不得在候选提取阶段调用 desktop_click_ref / desktop_type_ref。
```

---

## 14. 后端 skill_dispatcher 更新

文件：`backend/skill_dispatcher.py`

新增规则：

```python
if user_input contains ["测试桌面", "桌面自动化", "desktop smoke"]:
    return DesktopSmokeTestSkill

if user_input contains ["打开记事本", "识别记事本"]:
    return DesktopOpenAppSkill(app_name="notepad")

if user_input contains ["打开计算器", "识别计算器"]:
    return DesktopOpenAppSkill(app_name="calc")

if user_input contains ["打开画图", "识别画图"]:
    return DesktopOpenAppSkill(app_name="mspaint")

if user_input contains ["识别腾讯会议", "腾讯会议窗口", "探测腾讯会议"]:
    return TencentMeetingProbeSkill(app_name="tencent_meeting")

if user_input contains ["加入腾讯会议", "会议码", "创建腾讯会议", "快速会议"]:
    return UnsupportedTargetSkill(planned_phase="Phase 6")
```

要求：

```text
1. 规则分发仍不接入 LLM。
2. 会议加入 / 创建类指令必须继续拦截到 UnsupportedTargetSkill。
3. 后端不得把用户输入直接透传为 app_name。
4. app_name 必须由白名单映射产生。
```

---

## 15. 手机端展示增强

文件：`frontend/app.js`、`frontend/index.html`、`frontend/style.css`

Phase 5 手机端需要展示：

```text
1. skill_name
2. step_name
3. step status
4. active_window_title
5. screenshot_thumbnail
6. snapshot_id
7. ref_count
8. refs_preview
9. meeting_candidates
10. error.code
11. error.detail
12. human_confirmation_required 卡片
```

### 15.1 refs_preview 展示格式

建议展示为折叠列表：

```text
[dref_001] Edit / 文本编辑器 / editable=true / interactable=true
[dref_002] Button / 关闭 / enabled=true
```

### 15.2 TencentMeetingProbeSkill 展示格式

如果 final_observation.data.desktop.meeting_candidates 存在，展示：

```text
候选控件：
- dref_003 / Button / 加入会议 / auto_id=...
- dref_004 / Button / 快速会议 / auto_id=...
- dref_005 / Edit / 会议号 / auto_id=...

提示：Phase 5 仅完成控件识别，Phase 6 才会执行加入或创建会议。
```

---

## 16. Observation 结构

Phase 5 的 `final_observation` 仍使用标准外壳：

```json
{
  "level": "full",
  "screenshot_thumbnail": "data:image/webp;base64,...",
  "active_window_title": "腾讯会议",
  "data": {},
  "error": null,
  "timestamp": 1717891234567
}
```

桌面信息放入：

```json
{
  "desktop": {
    "snapshot_id": "dsnap-0001",
    "window_title": "腾讯会议",
    "window_handle": 123456,
    "backend": "uia",
    "ref_count": 20,
    "refs_preview": [],
    "controls": [],
    "fallbacks": [],
    "meeting_candidates": [
      {
        "candidate_type": "join_meeting",
        "ref": "dref_003",
        "snapshot_id": "dsnap-0001",
        "name": "加入会议",
        "control_type": "Button",
        "automation_id": "btnJoinMeeting",
        "class_name": "Button",
        "confidence": "high",
        "matched_rule": "candidate_type=join_meeting; name_contains='加入会议'; control_type=Button",
        "exclude_checked": true,
        "source": "uia",
        "bounding_box": {
          "x": 100,
          "y": 200,
          "width": 160,
          "height": 48
        }
      }
    ]
  }
}
```

### 16.1 screenshot 字段

```text
1. step_update.screenshot_thumbnail 可为 null 或缩略图。
2. task_complete.final_observation.screenshot_thumbnail 建议返回活动窗口缩略图。
3. screenshot_full 只在 full observation 或异常时返回。
4. 截图仅用于展示和辅助排查，不得作为主流程定位依据。
5. screenshot_thumbnail 最大宽度 640px，webp，quality=80。
6. screenshot_full 最大 500KB，超过只返回 thumbnail。
7. 截图失败不得导致 desktop_snapshot 失败。
```

---

## 17. 新增错误码

Phase 5 新增以下内部错误码，但回传云端时必须优先映射到 AGENTS.md 标准 error.code。

如确需保留 AGENTS.md 异常分支表之外的新错误码，必须在本章节给出云端处理策略，避免 Exception Planner 无法识别。

| Phase 5 内部诊断码 | 回传云端标准 `error.code` | 场景 |
|---|---|---|
| `DESKTOP_BACKEND_INIT_FAILED` | `DESKTOP_BACKEND_FAILED` | UIA / pywinauto 初始化失败 |
| `APP_PATH_MISSING` | `APP_NOT_FOUND` | 白名单应用路径不存在 |
| `APP_LAUNCH_FAILED` | `APP_NOT_FOUND` | 应用启动失败 |
| `APP_NOT_ALLOWED` | `APP_NOT_ALLOWED` | 应用不在白名单 |
| `WINDOW_NOT_FOUND` | `ELEMENT_NOT_FOUND` | 未找到目标窗口 |
| `WINDOW_WAIT_TIMEOUT` | `TIMEOUT` | 等待窗口超时 |
| `WINDOW_ACTIVATE_FAILED` | `ELEMENT_NOT_INTERACTABLE` | 窗口无法激活 |
| `DESKTOP_SNAPSHOT_FAILED` | `ELEMENT_NOT_FOUND` | UIA 控件树获取失败 |
| `REF_NOT_FOUND` | `ELEMENT_NOT_FOUND` | ref 不存在 |
| `REF_EXPIRED` | `ELEMENT_NOT_FOUND` | ref 过期 |
| `REF_NOT_EDITABLE` | `ELEMENT_NOT_INTERACTABLE` | ref 不可输入 |
| `PASSWORD_INPUT_BLOCKED` | `PERMISSION_DENIED` | 禁止向密码字段输入 |
| `TEXT_TOO_LONG` | `PERMISSION_DENIED` | 输入文本过长 |
| `POPUP_CLOSE_BLOCKED` | `PERMISSION_DENIED` | 弹窗疑似敏感，不自动关闭 |
| `PERMISSION_REQUIRED` | `PERMISSION_DENIED` | 权限不足 |
| `LOGIN_REQUIRED` | `LOGIN_REQUIRED` | 需要人工登录或扫码 |
| `CONTROL_IDENTIFIERS_FAILED` | `ELEMENT_NOT_FOUND` | 控件树调试输出失败 |
| `AGENT_BUSY` | `AGENT_BUSY` | Agent 正在执行任务 |
| `SKILL_EXECUTION_ERROR` | `SKILL_EXECUTION_ERROR` | Skill 执行异常 |

补充处理规则：

```text
1. `DESKTOP_BACKEND_FAILED` 如云端暂未支持，必须按 `ELEMENT_NOT_FOUND` 或 `PERMISSION_DENIED` 的失败分支处理，不得自动无限重试。
2. `AGENT_BUSY` 必须提示当前 Agent 正在执行任务，可等待或取消，不得并发下发新 Skill。
3. `SKILL_EXECUTION_ERROR` 必须直接失败或进入人工确认，不得让 LLM 自由重试。
4. 所有内部错误必须写入 error.internal_code 或 detail 中的 `(internal: xxx)`。
```

错误结构必须保持：

```json
{
  "code": "ELEMENT_NOT_FOUND",
  "detail": "未找到可编辑控件 (internal: REF_NOT_EDITABLE)",
  "suggestion": "请重新 desktop_snapshot 后再试；如仍失败，使用 desktop_print_control_identifiers 调试控件树"
}
```

---

## 18. 异常恢复策略

### 18.1 Skill 内部重试规则

```text
1. 每类确定性重试最多 1 次。
2. 重试前必须重新 desktop_snapshot。
3. 同一工具连续失败 3 次触发 circuit_breaker。
4. 单个 Skill 工具调用超过 15 步触发 circuit_breaker。
5. Agent 全局 max_steps_per_task 兜底上限为 20 步。
6. Skill 层 15 步上限与 Agent 全局 20 步上限先触发者生效。
7. circuit_breaker 是硬熔断，必须进入 WAITING_HUMAN_CONFIRMATION。
```

### 18.2 异常处理表

| 错误场景 | 默认处理 | 最大次数 | 手机端表现 |
|---|---|---:|---|
| `WINDOW_WAIT_TIMEOUT` | 重新 list_windows，再 wait 一次 | 1 | “正在重新查找窗口” |
| `DESKTOP_SNAPSHOT_FAILED` | 尝试 backend="win32" fallback | 1 | “UIA 识别失败，尝试兼容模式” |
| `REF_EXPIRED` | 重新 desktop_snapshot，再选择 ref | 1 | “控件已变化，正在重新识别” |
| `REF_NOT_EDITABLE` | 重新选择可编辑 Edit ref | 1 | “正在重新查找输入区域” |
| `ELEMENT_NOT_INTERACTABLE` | 激活窗口后重新 snapshot | 1 | “窗口或控件暂不可操作，正在重试” |
| `LOGIN_REQUIRED` | human_confirmation_required | 0 | “请在电脑端完成登录或扫码后继续” |
| `PERMISSION_DENIED` | human_confirmation_required 或失败 | 0 | “需要人工处理权限” |
| `APP_NOT_ALLOWED` | 直接失败 | 0 | “不支持该应用” |
| `APP_NOT_FOUND` | 直接失败 | 0 | “未找到应用，请确认已安装” |
| `CIRCUIT_BREAKER` | 直接进入人工确认 | 0 | “执行步骤过多或连续失败，已暂停” |

### 18.3 human_confirmation_required 事件

当需要人工处理时，Agent 必须上报：

```json
{
  "type": "human_confirmation_required",
  "task_id": "task-4f9a2c1b",
  "skill_name": "TencentMeetingProbeSkill",
  "reason": "LOGIN_REQUIRED",
  "message": "检测到腾讯会议需要登录或扫码，请在电脑端完成后点击继续",
  "options": ["continue", "cancel"],
  "resume_point": "after_login_snapshot",
  "timeout_ms": 300000,
  "observation": {
    "level": "full",
    "screenshot_thumbnail": "data:image/webp;base64,...",
    "active_window_title": "腾讯会议",
    "data": {},
    "error": {
      "code": "LOGIN_REQUIRED",
      "detail": "检测到登录/扫码窗口",
      "suggestion": "用户完成登录后继续"
    },
    "timestamp": 1717891234567
  }
}
```

要求：

```text
1. timeout_ms 必须为 300000。
2. human_confirmation_required 必须带 resume_point。
3. 用户继续后，Agent 从 resume_point 恢复。
4. 用户取消则 task_complete.status="failed" 或 "cancelled"。
5. 用户超时则 task_complete.status="failed"。
```

---

## 19. Circuit Breaker 规则

Agent Core 必须继续遵守硬熔断规则：

```text
1. 同一 task 内工具调用总数超过 15 次，触发 circuit_breaker。
2. 同一工具连续失败 3 次，触发 circuit_breaker。
3. 单个 Skill 执行时间超过 timeout_ms，触发 TIMEOUT 或 circuit_breaker。
4. circuit_breaker 不允许云端普通自动重试。
5. 云端收到 circuit_breaker 后必须直接进入 WAITING_HUMAN_CONFIRMATION。
```

上报示例：

```json
{
  "type": "circuit_breaker",
  "task_id": "task-4f9a2c1b",
  "skill_name": "DesktopSmokeTestSkill",
  "reason": "MAX_STEPS_EXCEEDED",
  "message": "桌面自动化步骤超过上限，已暂停",
  "last_error": {
    "code": "ELEMENT_NOT_FOUND",
    "detail": "连续未找到可编辑控件",
    "suggestion": "请查看当前窗口截图并确认是否为记事本"
  },
  "resume_point": "before_select_edit_ref",
  "observation": {
    "level": "full",
    "screenshot_thumbnail": "data:image/webp;base64,...",
    "active_window_title": "无标题 - 记事本",
    "data": {},
    "error": null,
    "timestamp": 1717891234567
  }
}
```

---

## 20. 安全白名单

### 20.1 应用白名单

文件：`agent/tools/desktop/desktop_security.py`

```python
ALLOWED_APPS = {
    "notepad": {
        "display_name": "记事本",
        "exe_candidates": ["notepad.exe"],
        "title_keywords": ["记事本", "Notepad"],
        "allow_type": True,
        "allow_click": True,
    },
    "calc": {
        "display_name": "计算器",
        "exe_candidates": ["calc.exe"],
        "title_keywords": ["计算器", "Calculator"],
        "allow_type": False,
        "allow_click": False,
    },
    "mspaint": {
        "display_name": "画图",
        "exe_candidates": ["mspaint.exe"],
        "title_keywords": ["画图", "Paint"],
        "allow_type": False,
        "allow_click": False,
    },
    "tencent_meeting": {
        "display_name": "腾讯会议",
        "exe_candidates": ["wemeetapp.exe", "TencentMeeting.exe", "wemeet.exe"],
        "title_keywords": ["腾讯会议", "Tencent Meeting", "VooV Meeting"],
        "allow_type": False,
        "allow_click": False,
        "probe_only": True,
    },
}
```

### 20.2 输入安全限制

```text
1. DesktopSmokeTestSkill 只允许输入固定测试文本。
2. 不允许把用户自由输入直接传给 desktop_type_ref。
3. text 最大长度 200 字符。
4. 禁止输入密码字段。
5. 禁止输入疑似手机号、验证码、身份证号、银行卡号。
6. 腾讯会议 Phase 5 probe_only，不允许 type_ref。
```

### 20.3 窗口安全限制

```text
1. 只允许对白名单应用窗口执行 click/type。
2. 非白名单窗口只允许 list_windows 展示标题，不允许 snapshot 详细控件。
3. 如果当前活动窗口不是目标窗口，必须激活目标窗口或失败。
4. 如果目标窗口以管理员权限运行导致无法控制，返回 PERMISSION_DENIED。
```

---

## 21. 单元测试与静态检查

必须新增或更新测试：

```text
1. DesktopRefStore 生成 dsnap-0001 / dref_001。
2. 新 snapshot 后旧 ref 失效。
3. snapshot_id 不匹配返回 REF_EXPIRED。
4. ref 不存在返回 REF_NOT_FOUND。
5. is_password=true 时 type_ref 返回 PASSWORD_INPUT_BLOCKED。
6. TEXT_TOO_LONG 被拦截。
7. 非白名单 app 返回 APP_NOT_ALLOWED。
8. TencentMeetingProbeSkill 不调用 desktop_click_ref / desktop_type_ref。
9. DesktopSmokeTestSkill 不调用 desktop_find_control。
10. Skill 目录静态扫描无 desktop_find_control import。
11. ToolResult 不包含 ok 字段。
12. final_observation 保持标准外壳。
13. circuit_breaker 事件被 gateway 转发到手机端。
14. human_confirmation_required 携带 timeout_ms=300000 和 resume_point。
```

---

## 22. Windows 手工验收标准

### 22.1 基础启动验收

```text
1. 后端能启动。
2. 前端页面能打开。
3. Agent 能连接后端。
4. 后端日志能看到 Agent register。
5. 后端日志能持续看到 heartbeat。
6. 手机网页端能看到 Agent 在线。
```

### 22.2 Phase 4 回归验收

手机端输入：

```text
搜索一部热门电影并播放相关视频
```

期望：

```text
1. 仍执行 Movie_Play_Skill。
2. 不受 Desktop Tools 改造影响。
3. 浏览器 ref_map、播放验证、异常闭环仍可用。
```

Phase 5 新增 `pywinauto`、`comtypes`、`Pillow` 等 Windows 桌面依赖后，必须额外验证环境兼容性：

```text
1. pip install 新依赖后，Playwright Chromium 仍可启动。
2. Movie_Play_Skill 执行时 BrowserSession 不 import desktop tools。
3. BrowserSession 与 DesktopSession 生命周期互不影响。
4. BrowserRefStore 使用 bsnap/bref，DesktopRefStore 使用 dsnap/dref，二者互不覆盖。
5. 先执行 DesktopSmokeTestSkill，再执行 Movie_Play_Skill，browser ref_map 不受影响。
6. 先执行 Movie_Play_Skill，再执行 DesktopSmokeTestSkill，desktop ref_map 不受影响。
7. 前端展示 browser observation 与 desktop observation 不混淆。
8. Movie_Play_Skill 的 video playback 验证字段仍按 Phase 4 V1.4 返回。
```

### 22.3 DesktopSmokeTestSkill 验收

手机端输入：

```text
测试桌面自动化
```

期望：

```text
1. 打开或激活记事本。
2. 获取 desktop_snapshot。
3. 返回 dsnap-xxxx。
4. 返回 dref_xxx。
5. 找到可编辑 Edit ref。
6. 输入 LEBO CLAW desktop smoke test。
7. 重新 snapshot。
8. final_observation.data.desktop.ref_count > 0。
9. 手机端展示 active_window_title 和 refs_preview。
```

### 22.4 DesktopOpenAppSkill 验收

手机端输入：

```text
打开记事本并识别控件
```

期望：

```text
1. 打开或激活记事本。
2. 返回控件树摘要。
3. 不自动输入任何用户文本，除非调用 DesktopSmokeTestSkill。
```

### 22.5 TencentMeetingProbeSkill 验收

手机端输入：

```text
识别腾讯会议窗口
```

期望：

```text
1. 如本机安装腾讯会议，打开或激活腾讯会议。
2. 获取 desktop_snapshot。
3. 返回 refs_preview。
4. 如识别到“加入会议”“快速会议”“会议号”等控件，放入 meeting_candidates。
5. 不点击任何会议按钮。
6. 不输入会议码。
7. 不创建会议。
8. 不加入会议。
```

### 22.6 Phase 6 边界验收

手机端输入：

```text
加入腾讯会议，会议码1234
```

期望：

```text
1. 不执行真实加入流程。
2. 不输入 1234。
3. 返回 UnsupportedTargetSkill。
4. 明确提示：会议加入将在 Phase 6 实现。
```

手机端输入：

```text
创建一个腾讯会议
```

期望：

```text
1. 不点击快速会议。
2. 不创建会议。
3. 返回 UnsupportedTargetSkill。
4. 明确提示：会议创建将在 Phase 6 实现。
```

---

## 23. README 更新要求

README 必须补充：

```text
Phase 5 新增 Desktop Tools / UIAutomation / desktop_snapshot / ref_map。
```

补充依赖安装：

```bash
pip install -r requirements.txt
```

补充启动方式：

```bash
# 启动后端
uvicorn backend.app:app --host 0.0.0.0 --port 8000

# 启动 Windows Agent
python agent/agent.py
```

补充手机端验证输入：

```text
测试桌面自动化
打开记事本并识别控件
识别腾讯会议窗口
搜索一部热门电影并播放相关视频
加入腾讯会议，会议码1234
创建一个腾讯会议
```

补充阶段边界说明：

```text
Phase 5 只完成桌面工具基建，不会加入或创建腾讯会议。
Phase 6 才会实现 Meeting_Join_Skill 和 Meeting_Create_Quick_Skill。
```

---

## 24. 推荐开发顺序

Codex 必须按以下顺序增量实现，避免依赖倒置：

```text
1. 更新 requirements.txt 和 README Phase 5 说明。
2. 新建 agent/tools/desktop/ 目录。
3. 实现 desktop_security.py 应用白名单和输入安全校验。
4. 实现 desktop_refs.py：DesktopRef / DesktopRefStore。
5. 实现 desktop_session.py：窗口枚举、连接、激活。
6. 实现 desktop_snapshot.py：UIA 控件树、dsnap、dref、refs_preview。
7. 实现 desktop_tools.py：launch/list/wait/activate/snapshot/click/type/get_text。
8. 实现 desktop_debug.py：print_control_identifiers。
9. 实现 DesktopOpenAppSkill。
10. 实现 DesktopSmokeTestSkill。
11. 可选实现 TencentMeetingProbeSkill，仅观察。
12. 更新 skill_registry.py。
13. 更新 backend/skill_dispatcher.py。
14. 更新 frontend 展示 desktop observation。
15. 补充单元测试和静态检查。
16. 手工验证 Phase 4 回归。
17. 手工验证 Phase 5 桌面能力。
18. 手工验证 Phase 6 边界不越界。
```

---

## 25. 给 Codex 的执行提示词

可以直接把以下内容发给 Codex：

```text
Phase 4 V1.4 已经验证通过，现在进入 Phase 5。

请严格按照 PHASE5_TASK.md 实现 Desktop Tools / UIAutomation / desktop_snapshot / ref_map。

重点注意：
1. 不要破坏 Phase 1 / Phase 2 / Phase 3 / Phase 4 已验证通过的通信链路、Browser Tools 和 Movie_Play_Skill。
2. Phase 5 只实现桌面工具基建，不实现腾讯会议加入或创建。
3. 新增 DesktopSession、DesktopRefStore、desktop_snapshot、desktop_click_ref、desktop_type_ref、desktop_get_text_ref 等原子工具。
4. desktop_snapshot 必须生成 dsnap-xxxx 和 dref_xxx，并维护 ref_map 生命周期。
5. desktop_click_ref / desktop_type_ref / desktop_get_text_ref 必须显式传入 snapshot_id，并校验 REF_EXPIRED。
6. Skill 内部禁止调用 desktop_find_control。
7. desktop_find_control 只能作为云端 tool_call 的单步探测工具，不能作为 Skill 主流程 API。
8. 主流程禁止坐标点击，禁止截图识别定位。
9. DesktopSmokeTestSkill 使用记事本验证 snapshot → ref → type_ref → get_text_ref。
10. TencentMeetingProbeSkill 只允许启动/激活/观察腾讯会议窗口，不点击加入会议，不点击快速会议，不输入会议码。
11. 加入腾讯会议、创建腾讯会议类用户输入必须继续返回 UnsupportedTargetSkill，并提示 Phase 6 实现。
12. 所有 ToolResult 必须统一 status:"success" / "failed"，禁止返回 ok 字段。
13. final_observation 必须保持 Phase 2 标准外壳。
14. human_confirmation_required 必须携带 timeout_ms=300000 和 resume_point。
15. circuit_breaker 是硬熔断，云端必须直接进入 WAITING_HUMAN_CONFIRMATION。
16. README 必须补充 Phase 5 Windows 运行和验证说明。
17. 必须按 V1.1 补丁实现 interactable / editable / is_password 计算公式。
18. 必须按 V1.1 补丁实现 UIA → win32 fallback 触发与记录规则。
19. 必须按 V1.1 补丁限制 controls、refs_preview、controls_dump 数量。
20. 必须按 V1.1 补丁实现截图缩略图规范。
21. 必须按 V1.1 补丁完善 TencentMeetingProbeSkill 多版本候选规则。
22. 必须按 V1.1 补丁补齐 desktop_verify.py 和 desktop_find_control API 边界。
23. 必须执行 Phase 4 Movie_Play_Skill 环境兼容性回归。

完成后请给出：
1. 修改文件清单。
2. 启动命令。
3. 手机端验证输入。
4. 预期成功链路。
5. Phase 4 回归验证方式。
6. Phase 6 边界验证方式。
```

---

## 26. Codex 防踩坑补丁汇总

以下是 Phase 5 的硬约束汇总：

```text
1. Phase 5 不实现 Meeting_Join_Skill。
2. Phase 5 不实现 Meeting_Create_Quick_Skill。
3. Phase 5 不输入会议码。
4. Phase 5 不点击腾讯会议“加入会议”。
5. Phase 5 不点击腾讯会议“快速会议”。
6. TencentMeetingProbeSkill 只观察，不操作业务流程。
7. DesktopSmokeTestSkill 只能使用记事本固定测试文本。
8. 用户自由输入不得直接传给 desktop_type_ref。
9. desktop_snapshot 必须生成 dsnap 前缀 snapshot_id。
10. desktop ref 必须使用 dref_ 前缀。
11. 重新 desktop_snapshot 后旧 ref 必须失效。
12. desktop_click_ref / desktop_type_ref / desktop_get_text_ref 必须传入 snapshot_id。
13. desktop_type_ref 必须拦截 is_password=true。
14. desktop_find_control 禁止在 Skill 内部使用。
15. desktop_find_control 只能作为云端 tool_call 探测工具。
16. 主流程禁止坐标点击。
17. 主流程禁止截图识别定位。
18. pywinauto 默认 backend="uia"。
19. backend="win32" 只能作为受控 fallback，并记录 fallback_reason。
20. ToolResult 禁止 ok 字段。
21. final_observation 保持标准外壳。
22. total_steps 等于实际 step_update 数量。
23. human_confirmation_required 必须带 timeout_ms=300000。
24. human_confirmation_required 必须带 resume_point。
25. circuit_breaker 是硬熔断，禁止自动无限重试。
26. 非白名单应用返回 APP_NOT_ALLOWED。
27. 应用不存在返回 APP_NOT_FOUND。
28. 权限不足返回 PERMISSION_DENIED。
29. 登录 / 扫码场景返回 LOGIN_REQUIRED 并请求人工确认。
30. README 必须说明 Phase 5 不会加入或创建腾讯会议。
31. 单元测试必须覆盖 Skill 内部无 desktop_find_control。
32. 单元测试必须覆盖 TencentMeetingProbeSkill 不调用 click/type。
33. Phase 4 Movie_Play_Skill 必须回归验证，不得被桌面工具改造破坏。
34. 手机端必须展示 desktop snapshot_id、ref_count、refs_preview。
35. Phase 6 边界输入必须继续 UnsupportedTargetSkill。
36. DesktopRef.interactable 必须按 V1.1 公式计算，Text/Pane/Group/Window 默认不可交互。
37. DesktopRef.editable 必须按 V1.1 公式计算，密码/验证码相关输入框不得 editable=true。
38. is_password 必须在 snapshot 阶段统一判断，type_ref 不得另写一套密码判断。
39. desktop_snapshot controls 最多返回 100 个，refs_preview 最多返回 30 个。
40. desktop_print_control_identifiers controls_dump 最多 12000 字符。
41. UIA fallback 到 win32 只能在明确失败条件触发，并记录 fallback_reason。
42. win32 ref 的 source 必须为 "win32"，不得伪造 automation_id/runtime_id。
43. 只有 UIA 与 win32 去重合并后的控件，source 才允许为 "merged"。
44. screenshot_thumbnail 最大宽度 640px，webp，quality=80。
45. screenshot_full 最大 500KB，且只在 full observation 或异常时返回。
46. 截图失败不得导致 desktop_snapshot 失败。
47. TencentMeetingProbeSkill 候选控件必须支持中文/英文多版本规则。
48. TencentMeetingProbeSkill meeting_candidates 只能输出候选，不得点击或输入。
49. desktop_verify.py 不得实现会议加入/创建类验证函数。
50. desktop_find_control 必须只通过 Cloud tool_call 调用，不得被任何 Skill import。
51. Phase 4 Movie_Play_Skill 必须验证 Playwright 与 Desktop 依赖共存。
52. BrowserRefStore 与 DesktopRefStore 必须互不干扰。
53. Skill 15 步上限与 Agent 20 步全局上限必须说明并实现先触发者生效。
54. is_password 关键词不得包含单独的 code，必须避免将 Meeting Code / 会议码误判为密码。
55. TencentMeetingProbeSkill 必须使用 MEETING_CANDIDATE_PATTERNS 规则表，不得散落硬编码判断。
56. meeting_candidates 每一项必须包含 candidate_type、confidence、matched_rule、exclude_checked。
57. meeting_candidates 必须执行 exclude_name_contains 排除词检查。
58. meeting_candidates 最多返回 20 个，且按 confidence 与 candidate_type 排序。
59. meeting_code_input 候选必须允许 Meeting Code / 会议码，但不得允许 Verification Code / 验证码。
```

---

## 27. V1.1 / V1.2 补丁验收清单

V1.1 / V1.2 相比 V1.0 必须额外通过以下验收：

```text
1. 查看 desktop_refs.py，确认 interactable / editable / is_password 有统一计算函数。
2. 查看 desktop_snapshot.py，确认 controls 上限 100、refs_preview 上限 30。
3. 制造 UIA controls_count == 0 或 UIA 异常，确认可 fallback 到 win32 并记录 fallback_reason。
4. 查看 win32 ref，确认 source="win32"，缺失字段为 null。
5. include_screenshot=true 时，确认 screenshot_thumbnail 宽度不超过 640px。
6. 截图失败时，desktop_snapshot 仍返回 controls 或结构化错误，不崩溃。
7. 查看 TencentMeetingProbeSkill，确认只生成 meeting_candidates，不调用 click/type。
8. 查看 meeting_candidates，确认包含 candidate_type、confidence、matched_rule。
9. 查看 desktop_verify.py，确认不包含 verify_meeting_joined / verify_meeting_created。
10. 全局搜索 desktop_find_control，确认 skills/ 目录无 import、无调用。
11. 先执行 DesktopSmokeTestSkill，再执行 Movie_Play_Skill，两个 ref_store 不互相污染。
12. 先执行 Movie_Play_Skill，再执行 DesktopSmokeTestSkill，前端 observation 展示不混淆。
13. 输入“加入腾讯会议，会议码1234”，仍返回 UnsupportedTargetSkill。
14. 输入“创建一个腾讯会议”，仍返回 UnsupportedTargetSkill。
15. 查看 is_password 计算规则，确认 password_keywords 不包含单独的 code。
16. 构造 name="Meeting Code" / "会议码" 的 Edit 控件，确认 is_password=false。
17. 构造 name="Verification Code" / "验证码" 的 Edit 控件，确认 is_password=true。
18. 查看 TencentMeetingProbeSkill，确认存在 MEETING_CANDIDATE_PATTERNS 规则表。
19. 查看 meeting_candidates，确认每项包含 candidate_type、confidence、matched_rule、exclude_checked。
20. 构造“加入群组 / Join Group”控件，确认不会进入 join_meeting candidates。
21. 构造英文版 Join Meeting / Quick Meeting / Meeting ID 控件，确认可识别为候选。
22. 确认 meeting_candidates 最多返回 20 个，并按 confidence 排序。
```

---

## 28. 阶段边界声明

Phase 5 完成后，项目进度应为：

```text
Phase 1：通信闭环 ✅
Phase 2：基础执行框架 + 系统状态观察 ✅
Phase 3：Browser Tools / Playwright / browser_snapshot / ref ✅
Phase 4：Movie_Play_Skill / 搜索热门电影并播放相关视频 ✅
Phase 5：Desktop Tools / UIAutomation / desktop_snapshot / ref_map ✅
Phase 6：Meeting Skills / 腾讯会议加入与创建 ← 下一阶段
```

Phase 5 不承担腾讯会议加入或创建能力。

