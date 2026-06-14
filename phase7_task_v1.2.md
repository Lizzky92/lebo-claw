# PHASE7_TASK.md — LEBO CLAW / 龙虾脑 Windows Agent MVP

## Phase 7：Cloud Semi-Autonomous Planner / 云端半自主 Planner

版本：V1.2  
最后更新：2026-06-14  
适用项目：LEBO CLAW / 龙虾脑跨屏助手  
适用阶段：Phase 7  
前置阶段：Phase 1、Phase 2、Phase 3、Phase 4、Phase 5、Phase 6  
上游规范：AGENTS.md、PHASE6_TASK.md  
取代版本：PHASE7_TASK.md V1.1

---

# 0. V1.2 更新说明

V1.2 不改变 Phase 7 的阶段方向，也不新增 Phase 8 / V3 能力，只在 V1.1 基础上补强 5 个协议严谨性细节，避免 Codex 实现时出现恢复动作不明确、task_id 归属不清、会议类错误码混用、错误归因丢失、异常恢复阶段无法被新任务替代等问题。

Phase 7 仍然是：

```text
云端半自主 Planner
```

不是：

```text
多模态截图理解 + OCR + 坐标点击 + 本地开放式 Computer Agent
```

V1.1 已经补充 10 个关键约束：

```text
1. 统一 human_confirmation_required 与 manual_completion_required 的事件关系；
2. 增加 SUPERSEDED 任务状态；
3. 增加 WAITING_USER_INPUT 任务状态；
4. 增加 TaskState allowed transitions 合法流转表；
5. 增加 WebSocket command/event 幂等字段；
6. 增加 ASK_USER_FOR_INPUT 前端 / 后端 / Planner 协议；
7. 增加 error.code canonical / alias 对齐表；
8. 增加 app / domain / url_scheme allowlist 具体值；
9. 增加 LLM PlannerAction + deterministic policy + ActionValidator 边界；
10. 增加 human_confirmation timeout 处理与对应测试用例。
```

V1.2 在 V1.1 基础上追加 5 个协议补丁：

```text
1. PlannerActionType 增加 SEND_HUMAN_RESPONSE / RESUME_TASK，用于用户“我已登录，继续”等恢复动作；
2. 明确 EventEnvelope.task_id 允许为空和必须非空的边界：任务创建前可为空，任务创建后必须带 task_id；
3. canonical error.code 增加 Phase 6 会议类错误：MEETING_PASSWORD_REQUIRED / DISPLAY_NAME_INPUT_REQUIRED / PRE_MEETING_SETTING_UNRESOLVED；
4. ErrorEnvelope 增加 original_error_code / canonical_error_code，策略按 canonical 处理，看板保留 original 归因；
5. allowed transitions 增加 ERROR_RECEIVED / RECOVERY_PLANNING / RETRYING -> SUPERSEDED，允许异常恢复阶段被新任务替代。
```

一句话：

```text
Phase 7 可以进入实现，但必须先把状态枚举、事件协议、错误码、幂等、用户补参和 ActionValidator 打牢。
```

---

# 1. Phase 7 立项结论

Phase 6 baseline accepted.

Phase 6 已完成确定性 Skill 框架、腾讯会议 Join/Create 的结构化尝试、URL Scheme 降级、human_confirmation_required、manual completion、continue 恢复和 partial_success 收口。

腾讯会议客户端在当前版本下仍存在 UIA / Win32 业务控件不可见问题，这是 Qt / CEF 类客户端的已知限制，不再作为 Phase 6 阻塞项。

进入 Phase 7：云端半自主 Planner。

Phase 7 的目标是：

```text
让云端真正具备“看懂任务状态、处理异常分支、理解用户多轮修正、决定下一步调度动作”的能力，
但不突破 Phase 6 的安全红线。
```

最终判断：

```text
可以进入 Phase 7。
Phase 6 定义为 baseline completed with known limitations。
Phase 7 目标是云端半自主 Planner，不是多模态电脑 Agent。
```

进入 Phase 7 前，必须补一个 Phase 6 封版小验收：

```text
human_confirmation_required(mode=manual_completion_required)
  ↓
cancel
  ↓
task_complete status=cancelled
  ↓
Agent idle
  ↓
可立即提交新任务
```

---

# 2. 文档定位

本文件用于指导 Codex 在 LEBO CLAW / 龙虾脑项目中实现 Phase 7。

Phase 7 的核心不是继续增强腾讯会议控件识别，也不是提前做通用电脑 Agent，而是在 Phase 6 已经形成的确定性 Skill 基线上，增加一个可控、可解释、可回放的云端半自主 Planner。

阶段关系：

```text
Phase 6：确定性 Skill 闭环
  - Skill 是主角
  - 云端只做简单分发
  - 异常主要由 Skill 返回 need_human / failed / partial_success

Phase 7：云端半自主 Planner
  - 云端 Planner 是主角
  - Windows Agent 仍然只是执行器
  - Skill 仍然是确定性状态机
  - Planner 根据 task_state / observation / error.code 做受控调度

Phase 8 / V3：多模态自主 Computer Agent
  - 才允许截图理解、视觉定位、候选动作生成、动作验证
```

Phase 7 不是：

```text
1. 不是多模态 Computer Agent。
2. 不是截图理解界面。
3. 不是 OCR 定位。
4. 不是图像模板匹配。
5. 不是坐标点击。
6. 不是本地 LLM Agent。
7. 不是开放式 ReAct 自动控电脑。
```

---

# 3. Phase 6 基线状态

## 3.1 已接受能力

Phase 6 可以定义为：

```text
baseline completed with known limitations
```

已具备能力：

```text
1. 后端能将“加入腾讯会议，会议码1234”分发为 Meeting_Join_Skill。
2. 后端能将“创建一个腾讯会议”分发为 Meeting_Create_Quick_Skill。
3. 会议码可以从用户输入中提取并传入真实 skill_call params。
4. 日志展示层、前端展示层可以脱敏会议码。
5. Agent 可以查找 / 激活腾讯会议窗口。
6. Agent 可以执行 desktop_snapshot。
7. Agent 可以识别结构化控件不足、CEF-like surface、URL Scheme not effective 等异常。
8. Agent 可以触发 human_confirmation_required。
9. human confirmation continue 链路已跑通。
10. 用户确认手动完成后，可以以 partial_success 收口。
11. 遇到黑盒 UI 时不再假装自动成功。
```

真实闭环示例：

```text
意图识别
  ↓
Meeting_Join_Skill
  ↓
解析会议码
  ↓
查找腾讯会议
  ↓
desktop_snapshot
  ↓
URL Scheme 尝试
  ↓
结构化控件不可见
  ↓
human_confirmation_required(mode=manual_completion_required)
  ↓
用户确认 continue / manual_done
  ↓
partial_success
```

## 3.2 已知限制

以下限制不再阻塞 Phase 7：

```text
1. 腾讯会议客户端在当前版本下可能是 Qt / CEF 类黑盒 UI。
2. UIA / Win32 只能看到外层窗口，看不到内部业务按钮。
3. desktop_snapshot 能看到窗口存在，但候选控件 candidate_count=0。
4. URL Scheme 可能无法直接完成 join / quick meeting。
5. Agent 无法自动验证真实入会状态。
```

这些限制应该交给 Phase 7 Planner 进行异常编排，而不是继续在 Phase 6 中硬补坐标点击。

## 3.3 Phase 6 封版前必须补测

必须单独回归 cancel 链路：

```text
human_confirmation_required(mode=manual_completion_required)
  ↓
用户点击 cancel
  ↓
Agent 收到 human_response selected_option=cancel
  ↓
Skill 返回 cancelled
  ↓
云端 task_state=CANCELLED
  ↓
手机端展示“任务已取消”
  ↓
Agent 状态回到 IDLE
  ↓
立即提交新任务成功
```

验收结果要求：

```text
1. 不遗留 stale task。
2. 不继续执行被取消的 Skill。
3. 不继续等待用户确认。
4. 不把 cancel 误判为 failed。
5. 前端状态时间线中能看到 cancelled。
6. 看板指标中 cancelled 单独统计，不计入 system failure。
```

---

# 4. Phase 7 绝对红线

## 4.1 架构红线

```text
1. Agent 端禁止内置 LLM。
2. Agent 端禁止开放式 ReAct。
3. Agent 端禁止维护长期记忆。
4. Agent 端禁止自行解释用户意图。
5. Agent 端禁止自行扩展任务目标。
6. Skill 内部禁止调用 LLM。
7. Skill 内部禁止调用 desktop_find_control。
8. Skill 必须是确定性状态机。
9. Tool 必须保持原子化。
10. Planner 只能运行在云端。
```

## 4.2 自动化红线

```text
1. Phase 7 禁止 OCR。
2. Phase 7 禁止截图理解。
3. Phase 7 禁止图像模板匹配。
4. Phase 7 禁止坐标主流程。
5. Phase 7 禁止 LLM 生成坐标点击。
6. CEF-like surface 不可识别时，不得假装成功。
7. URL Scheme 失败后不得反复重试。
8. desktop_click_ref 失败后不得直接降级为坐标点击。
9. controlled tool_call recovery 只能使用白名单工具。
```

## 4.3 安全红线

```text
1. 禁止自动输入密码。
2. 禁止自动输入验证码。
3. 禁止自动输入手机号。
4. 禁止自动扫码。
5. 禁止自动登录。
6. 禁止自动支付。
7. 禁止删除文件。
8. 禁止修改系统设置。
9. 禁止执行任意 shell 命令。
10. 禁止 shell=True。
11. 禁止 PowerShell。
12. 禁止 CMD。
13. 禁止访问非白名单应用或网站。
14. 禁止自动开启摄像头。
15. 禁止自动开启麦克风。
16. 禁止发送消息、邮件或邀请。
```

---

# 5. 核心术语统一

## 5.1 human_confirmation_required 与 manual_completion_required

Phase 7 统一事件类型：

```text
human_confirmation_required
```

`manual_completion_required` 不再作为独立事件类型，而是作为 `mode` 使用。

统一结构：

```json
{
  "type": "human_confirmation_required",
  "event_id": "evt-001",
  "task_id": "task-001",
  "session_id": "session-001",
  "sequence": 12,
  "created_at": 1781420400.123,
  "mode": "manual_completion_required",
  "reason": "CEF_LIKE_SURFACE_DETECTED",
  "message": "腾讯会议界面控件不可见，请在电脑端手动完成后选择继续、取消或我已完成。",
  "resume_point": "SNAPSHOT_MAIN_WINDOW",
  "previous_safe_checkpoint": "SNAPSHOT_MAIN_WINDOW",
  "timeout_ms": 300000,
  "options": ["continue", "cancel", "manual_done"]
}
```

处理规则：

```text
1. 前端只监听 human_confirmation_required。
2. Agent 只上报 human_confirmation_required。
3. manual_completion_required 只作为 mode 或 reason，不作为 type。
4. 旧代码中如果仍收到 type=manual_completion_required，后端必须 alias 到 human_confirmation_required。
```

## 5.2 canonical error.code 与 alias

Phase 7 必须统一错误码。不同历史阶段产生的旧 code 必须先进入 alias 归一化，再进入 ExceptionPlanner。

```python
ERROR_CODE_ALIASES = {
    "PERMISSION_DENIED": "PERMISSION_REQUIRED",
    "URL_SCHEME_FAILED": "URL_SCHEME_NOT_EFFECTIVE",
    "URL_SCHEME_NOT_VERIFIED": "URL_SCHEME_NOT_EFFECTIVE",
    "URL_SCHEME_FAILED": "URL_SCHEME_NOT_EFFECTIVE",
    "MANUAL_COMPLETION_REQUIRED": "HUMAN_CONFIRMATION_REQUIRED",
    "NEED_HUMAN": "HUMAN_CONFIRMATION_REQUIRED",
    "MAX_STEPS_EXCEEDED": "CIRCUIT_BREAKER",
}
```

canonical code 建议：

```text
HUMAN_CONFIRMATION_REQUIRED
LOGIN_REQUIRED
PERMISSION_REQUIRED
CEF_LIKE_SURFACE_DETECTED
URL_SCHEME_NOT_EFFECTIVE
WINDOW_HANDLE_INVALID
DESKTOP_LIST_WINDOWS_TIMEOUT
ELEMENT_NOT_FOUND
ELEMENT_NOT_INTERACTABLE
INVALID_MEETING_CODE
MISSING_MEETING_CODE
MEETING_PASSWORD_REQUIRED
DISPLAY_NAME_INPUT_REQUIRED
PRE_MEETING_SETTING_UNRESOLVED
NO_SEARCH_RESULT
CIRCUIT_BREAKER
CONNECTION_LOST
APP_NOT_FOUND
APP_NOT_ALLOWED
DOMAIN_NOT_ALLOWED
UNKNOWN_MEETING_STATE
TIMEOUT
```

归一化函数：

```python
def normalize_error_code(code: str | None) -> str | None:
    if not code:
        return None
    code = code.strip().upper()
    return ERROR_CODE_ALIASES.get(code, code)
```

V1.2 要求所有错误事件同时保留原始错误码和归一化错误码：

```python
@dataclass
class ErrorEnvelope:
    original_error_code: str | None
    canonical_error_code: str | None
    message: str
    detail: str | None = None
    suggestion: str | None = None
    data: dict = field(default_factory=dict)
```

处理规则：

```text
1. ExceptionPlanner 只按 canonical_error_code 做策略判断。
2. 运营看板、调试日志、错误分析必须保留 original_error_code。
3. MAX_STEPS_EXCEEDED 可以 alias 到 CIRCUIT_BREAKER，但 original_error_code 必须保留 MAX_STEPS_EXCEEDED。
4. URL_SCHEME_FAILED / URL_SCHEME_NOT_VERIFIED 可以 alias 到 URL_SCHEME_NOT_EFFECTIVE，但 original_error_code 必须用于定位具体失败原因。
5. canonical_error_code 不得覆盖原始 Agent 上报内容。
```

---

# 6. P0：TaskStateMachine

必须先做统一任务状态机。否则 Planner 会变成散乱 if/else。

新增或完善：

```text
backend/task_state.py
backend/task_store.py
backend/task_event_store.py
```

## 6.1 TaskState enum

```python
from enum import Enum

class TaskState(str, Enum):
    TASK_CREATED = "TASK_CREATED"
    INTENT_PARSING = "INTENT_PARSING"
    INTENT_PARSED = "INTENT_PARSED"
    SKILL_SELECTED = "SKILL_SELECTED"
    TOOL_PLAN_SELECTED = "TOOL_PLAN_SELECTED"
    DISPATCHING_TO_AGENT = "DISPATCHING_TO_AGENT"
    RUNNING = "RUNNING"
    WAITING_AGENT_RESULT = "WAITING_AGENT_RESULT"
    ERROR_RECEIVED = "ERROR_RECEIVED"
    RECOVERY_PLANNING = "RECOVERY_PLANNING"
    RETRYING = "RETRYING"
    WAITING_HUMAN_CONFIRMATION = "WAITING_HUMAN_CONFIRMATION"
    WAITING_USER_INPUT = "WAITING_USER_INPUT"
    HUMAN_CONFIRMED = "HUMAN_CONFIRMED"
    HUMAN_CANCELLED = "HUMAN_CANCELLED"
    HUMAN_TIMEOUT = "HUMAN_TIMEOUT"
    RESUMING = "RESUMING"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    SUPERSEDED = "SUPERSEDED"
```

必须单独保留：

```text
PARTIAL_SUCCESS
SUPERSEDED
WAITING_USER_INPUT
```

说明：

```text
PARTIAL_SUCCESS：用户目标可能已通过人工完成，但 Agent 未能自动验证。
SUPERSEDED：旧任务被新任务取代，不等于用户主动取消。
WAITING_USER_INPUT：用户缺少必要参数，例如未提供会议码，不应下发 Agent。
RETRYING：Planner 已根据 deterministic recovery policy 选择一次受控恢复动作，正在等待重新下发或执行。
```

## 6.2 终态定义

以下状态是终态：

```python
TERMINAL_STATES = {
    TaskState.PARTIAL_SUCCESS,
    TaskState.COMPLETED,
    TaskState.FAILED,
    TaskState.CANCELLED,
    TaskState.SUPERSEDED,
}
```

终态规则：

```text
1. 终态任务不得恢复。
2. 终态任务不得重新下发 tool_call / skill_call。
3. 终态任务只允许被查询、展示、归档、统计。
4. 如果用户基于终态任务继续输入，应创建新任务或新 task_revision。
```

## 6.3 TaskRecord 数据结构

```python
from dataclasses import dataclass, field
from typing import Any

@dataclass
class TaskRecord:
    task_id: str
    session_id: str
    user_text: str
    intent: str | None
    skill_name: str | None
    state: TaskState
    params: dict[str, Any] = field(default_factory=dict)
    masked_params: dict[str, Any] = field(default_factory=dict)
    current_observation: dict[str, Any] | None = None
    last_error: dict[str, Any] | None = None
    last_result: dict[str, Any] | None = None
    retry_count_by_error: dict[str, int] = field(default_factory=dict)
    resume_point: str | None = None
    previous_safe_checkpoint: str | None = None
    confirmation_mode: str | None = None
    human_confirmation_required: bool = False
    human_confirmation_deadline_at: float | None = None
    waiting_input_schema: dict[str, Any] | None = None
    superseded_by_task_id: str | None = None
    partial_success_reason: str | None = None
    created_at: float = 0
    updated_at: float = 0
```

## 6.4 状态流转合法性表

Codex 必须实现 `assert_transition_allowed(from_state, to_state)`。

```python
ALLOWED_TRANSITIONS = {
    TaskState.TASK_CREATED: {
        TaskState.INTENT_PARSING,
        TaskState.CANCELLED,
    },
    TaskState.INTENT_PARSING: {
        TaskState.INTENT_PARSED,
        TaskState.WAITING_USER_INPUT,
        TaskState.FAILED,
        TaskState.CANCELLED,
    },
    TaskState.INTENT_PARSED: {
        TaskState.SKILL_SELECTED,
        TaskState.TOOL_PLAN_SELECTED,
        TaskState.WAITING_USER_INPUT,
        TaskState.FAILED,
        TaskState.CANCELLED,
    },
    TaskState.SKILL_SELECTED: {
        TaskState.DISPATCHING_TO_AGENT,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.TOOL_PLAN_SELECTED: {
        TaskState.DISPATCHING_TO_AGENT,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.DISPATCHING_TO_AGENT: {
        TaskState.RUNNING,
        TaskState.WAITING_AGENT_RESULT,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.RUNNING: {
        TaskState.WAITING_AGENT_RESULT,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.ERROR_RECEIVED,
        TaskState.COMPLETED,
        TaskState.PARTIAL_SUCCESS,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.WAITING_AGENT_RESULT: {
        TaskState.ERROR_RECEIVED,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.COMPLETED,
        TaskState.PARTIAL_SUCCESS,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.ERROR_RECEIVED: {
        TaskState.RECOVERY_PLANNING,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.RECOVERY_PLANNING: {
        TaskState.DISPATCHING_TO_AGENT,
        TaskState.RETRYING,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.WAITING_USER_INPUT,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.RETRYING: {
        TaskState.DISPATCHING_TO_AGENT,
        TaskState.RUNNING,
        TaskState.WAITING_AGENT_RESULT,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.ERROR_RECEIVED,
        TaskState.FAILED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.WAITING_HUMAN_CONFIRMATION: {
        TaskState.HUMAN_CONFIRMED,
        TaskState.HUMAN_CANCELLED,
        TaskState.HUMAN_TIMEOUT,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
    },
    TaskState.HUMAN_CONFIRMED: {
        TaskState.RESUMING,
        TaskState.PARTIAL_SUCCESS,
        TaskState.FAILED,
    },
    TaskState.HUMAN_CANCELLED: {
        TaskState.CANCELLED,
    },
    TaskState.HUMAN_TIMEOUT: {
        TaskState.FAILED,
    },
    TaskState.RESUMING: {
        TaskState.RUNNING,
        TaskState.WAITING_AGENT_RESULT,
        TaskState.WAITING_HUMAN_CONFIRMATION,
        TaskState.PARTIAL_SUCCESS,
        TaskState.FAILED,
        TaskState.CANCELLED,
    },
    TaskState.WAITING_USER_INPUT: {
        TaskState.INTENT_PARSED,
        TaskState.SKILL_SELECTED,
        TaskState.CANCELLED,
        TaskState.SUPERSEDED,
        TaskState.FAILED,
    },
}
```

非法流转示例：

```text
FAILED -> RUNNING              禁止
COMPLETED -> RESUMING          禁止
PARTIAL_SUCCESS -> RUNNING     禁止
CANCELLED -> RUNNING           禁止
SUPERSEDED -> RUNNING          禁止
WAITING_HUMAN_CONFIRMATION -> RUNNING  禁止，必须先 HUMAN_CONFIRMED -> RESUMING
```

## 6.5 标准流程

标准 Skill 流程：

```text
TASK_CREATED
  ↓
INTENT_PARSING
  ↓
INTENT_PARSED
  ↓
SKILL_SELECTED
  ↓
DISPATCHING_TO_AGENT
  ↓
RUNNING
  ↓
WAITING_AGENT_RESULT
  ↓
COMPLETED / PARTIAL_SUCCESS / FAILED / CANCELLED / SUPERSEDED
```

用户补参流程：

```text
TASK_CREATED
  ↓
INTENT_PARSING
  ↓
WAITING_USER_INPUT
  ↓
用户补充会议码 / 参数
  ↓
INTENT_PARSED
  ↓
SKILL_SELECTED
  ↓
DISPATCHING_TO_AGENT
```

人工确认流程：

```text
RUNNING
  ↓
WAITING_HUMAN_CONFIRMATION
  ↓
HUMAN_CONFIRMED / HUMAN_CANCELLED / HUMAN_TIMEOUT
  ↓
RESUMING / CANCELLED / FAILED
  ↓
RUNNING / WAITING_AGENT_RESULT / PARTIAL_SUCCESS
```

任务替代流程：

```text
WAITING_HUMAN_CONFIRMATION / RUNNING / WAITING_USER_INPUT / ERROR_RECEIVED / RECOVERY_PLANNING / RETRYING
  ↓
用户输入新的互斥目标
  ↓
旧任务 SUPERSEDED
  ↓
新任务 TASK_CREATED
```

---

# 7. P0：事件协议与幂等机制

Phase 7 会出现重连、重复消息、用户重复点击、恢复执行等情况，因此所有 command / event 必须具备幂等字段。

## 7.1 EventEnvelope

所有前后端、后端 Agent、Agent 后端消息统一包一层 envelope。

```python
from dataclasses import dataclass, field
from typing import Any, Literal

@dataclass
class EventEnvelope:
    type: str
    event_id: str
    task_id: str | None
    session_id: str
    sequence: int
    created_at: float
    payload: dict[str, Any] = field(default_factory=dict)
```

字段说明：

| 字段 | 必填 | 说明 |
|---|---|---|
| `event_id` | 是 | 每条事件唯一 ID，用于日志和去重 |
| `call_id` | tool_call / skill_call / human_response 必填 | 一次调用或恢复动作唯一 ID，用于 Agent 幂等 |
| `task_id` | 条件必填 | 任务创建前的 user_message / task_create_request 可为空；task 创建后所有事件必须非空 |
| `session_id` | 是 | 当前会话 ID |
| `sequence` | 是 | 单 session 单调递增序号 |
| `created_at` | 是 | 事件生成时间戳 |

`task_id` 规则：

```text
1. user_message / intent_parse_request / task_create_request 可以 task_id=null，因为此时任务尚未创建。
2. TASK_CREATED 之后，所有 command / event / result / human_response / ask_user_for_input_response 必须携带 task_id。
3. 后端收到 task 创建后的无 task_id 事件，必须记录 protocol_error，不得尝试猜测归属任务。
4. Agent 收到无 task_id 的 skill_call / tool_call / human_response 必须拒绝执行并返回 PROTOCOL_ERROR。
```

## 7.2 Command 幂等规则

后端下发给 Agent 的 command 必须包含：

```json
{
  "type": "tool_call",
  "event_id": "evt-020",
  "call_id": "call-007",
  "task_id": "task-001",
  "session_id": "session-001",
  "sequence": 20,
  "created_at": 1781420400.123,
  "tool_name": "desktop_snapshot",
  "params": {},
  "observation_level": "full",
  "timeout_ms": 15000
}
```

Agent 必须维护短期 `processed_call_ids`：

```text
1. 同一个 call_id 已执行成功，再次收到时不得重复执行工具。
2. 同一个 call_id 执行中，再次收到时返回 running 或 last_result。
3. 同一个 call_id 已失败，再次收到时返回同一个失败结果，不重复执行。
4. call_id 缓存至少保留 30 分钟或当前 session 生命周期。
```

## 7.3 Event 去重规则

后端接收 Agent event 时必须去重：

```text
1. event_id 重复：忽略重复事件，但可返回 ack。
2. sequence 倒退：记录 warning，不更新 task_state。
3. task_id 不存在：记录 orphan_event，不创建新任务。
4. 终态任务收到新结果：记录 late_event，不改变终态。
```

---

# 8. P0：ExceptionPlanner

新增：

```text
backend/planner/exception_planner.py
backend/planner/recovery_policy.py
backend/planner/error_code_aliases.py
```

## 8.1 输入

```python
@dataclass
class ExceptionPlannerInput:
    task: TaskRecord
    error_code: str
    observation: dict | None
    retry_count: int
    user_context: dict
```

## 8.2 输出

```python
class PlannerActionType(str, Enum):
    DISPATCH_SKILL = "DISPATCH_SKILL"
    DISPATCH_TOOL = "DISPATCH_TOOL"
    ASK_HUMAN_CONFIRMATION = "ASK_HUMAN_CONFIRMATION"
    SEND_HUMAN_RESPONSE = "SEND_HUMAN_RESPONSE"
    RESUME_TASK = "RESUME_TASK"
    ASK_USER_FOR_INPUT = "ASK_USER_FOR_INPUT"
    MARK_PARTIAL_SUCCESS = "MARK_PARTIAL_SUCCESS"
    MARK_COMPLETED = "MARK_COMPLETED"
    MARK_FAILED = "MARK_FAILED"
    MARK_CANCELLED = "MARK_CANCELLED"
    MARK_SUPERSEDED = "MARK_SUPERSEDED"

@dataclass
class PlannerAction:
    action_type: PlannerActionType
    reason: str
    task_id: str
    skill_name: str | None = None
    tool_name: str | None = None
    params: dict = field(default_factory=dict)
    user_message: str | None = None
    next_state: TaskState | None = None
```

V1.2 恢复动作说明：

| PlannerActionType | 使用场景 | 输出协议 | 约束 |
|---|---|---|---|
| `SEND_HUMAN_RESPONSE` | 用户在人工确认卡片后说“我已经登录了，继续 / 我已处理权限 / 我已手动完成” | `human_response` | 必须携带原 task_id、call_id、selected_option、resume_policy |
| `RESUME_TASK` | 后端内部将 HUMAN_CONFIRMED 转为 RESUMING，并决定从 resume_point 恢复 | 状态更新 + 可选 skill resume command | 不能绕过 Agent 的 resume_point / previous_safe_checkpoint |

示例：

```json
{
  "type": "human_response",
  "event_id": "evt-041",
  "call_id": "human-call-003",
  "task_id": "task-001",
  "session_id": "session-001",
  "sequence": 41,
  "created_at": 1781420400.123,
  "selected_option": "continue",
  "resume_policy": "from_resume_point",
  "user_note": "我已经登录了，继续"
}
```

## 8.3 P0 异常路由表

| canonical error.code | Planner 默认动作 | 最大自动次数 | 说明 |
|---|---|---:|---|
| `MISSING_MEETING_CODE` | `ASK_USER_FOR_INPUT` | 0 | 不下发 Agent |
| `INVALID_MEETING_CODE` | `ASK_USER_FOR_INPUT` | 0 | 让用户重新输入会议码 |
| `MEETING_PASSWORD_REQUIRED` | `ASK_HUMAN_CONFIRMATION` | 0 | 会议密码禁止自动输入 |
| `DISPLAY_NAME_INPUT_REQUIRED` | `ASK_USER_FOR_INPUT` 或 `ASK_HUMAN_CONFIRMATION` | 0 | 只允许合法显示名，不输入手机号/账号 |
| `PRE_MEETING_SETTING_UNRESOLVED` | `ASK_HUMAN_CONFIRMATION` | 0 | 会前音视频设置无法判断时请用户处理 |
| `URL_SCHEME_NOT_EFFECTIVE` | `ASK_HUMAN_CONFIRMATION` | 0 | 不继续自动重试 |
| `CEF_LIKE_SURFACE_DETECTED` | `DISPATCH_TOOL(desktop_print_control_identifiers)` 或 `ASK_HUMAN_CONFIRMATION` | 1 | 不坐标点击 |
| `WINDOW_HANDLE_INVALID` | `DISPATCH_TOOL(desktop_list_windows)` + reacquire | 1 | 重获窗口 |
| `DESKTOP_LIST_WINDOWS_TIMEOUT` | retry once or manual | 1 | 窗口列表超时 |
| `ELEMENT_NOT_FOUND` | full snapshot / print controls | 1 | 重识别一次 |
| `ELEMENT_NOT_INTERACTABLE` | wait + snapshot | 1 | 控件暂不可操作 |
| `LOGIN_REQUIRED` | `ASK_HUMAN_CONFIRMATION` | 0 | 登录必须人工 |
| `PERMISSION_REQUIRED` | `ASK_HUMAN_CONFIRMATION` | 0 | 权限必须人工 |
| `CIRCUIT_BREAKER` | `ASK_HUMAN_CONFIRMATION` | 0 | 硬熔断，禁止自动重试 |
| `APP_NOT_FOUND` | `MARK_FAILED` | 0 | 提示安装白名单应用 |
| `APP_NOT_ALLOWED` | `MARK_FAILED` | 0 | 安全拦截 |
| `DOMAIN_NOT_ALLOWED` | `MARK_FAILED` | 0 | 安全拦截 |
| `TIMEOUT` | snapshot once or failed | 1 | 超时仅一次恢复 |

## 8.4 circuit_breaker 强规则

```text
1. circuit_breaker 是硬熔断事件。
2. 不进入普通 RECOVERY_PLANNING 自动重试。
3. 不允许 Planner 继续下发自动点击、输入或 URL Scheme。
4. 必须进入 WAITING_HUMAN_CONFIRMATION。
5. 前端展示 last_error、last_observation、失败步骤和建议。
6. 用户可选 continue / cancel / manual_done。
7. 如果 last_error 属于安全错误，continue 也不能继续自动执行。
```

---

# 9. P0：ASK_USER_FOR_INPUT 协议

`ASK_USER_FOR_INPUT` 用于缺少必要参数或参数错误，不等于人工接管电脑。

典型场景：

```text
1. 用户说“加入腾讯会议”，但没有会议码。
2. 用户提供的会议码少于 4 位或超过 15 位。
3. 腾讯会议返回会议码无效。
4. 用户多轮修改会议码。
```

## 9.1 Planner 行为

遇到 `MISSING_MEETING_CODE`：

```text
1. 不下发 Agent。
2. task_state=WAITING_USER_INPUT。
3. 前端展示补充会议码卡片。
4. 用户补充后，更新 task.params。
5. 重新进入 INTENT_PARSED / SKILL_SELECTED。
```

遇到 `INVALID_MEETING_CODE`：

```text
1. 停止当前执行或等待当前 Skill 安全退出。
2. task_state=WAITING_USER_INPUT。
3. 前端提示“会议码无效，请重新输入”。
4. 用户补充新会议码后，创建新 task_revision 或 supersede 旧任务。
```

## 9.2 前端卡片

```json
{
  "type": "ask_user_for_input",
  "event_id": "evt-030",
  "task_id": "task-001",
  "session_id": "session-001",
  "sequence": 30,
  "created_at": 1781420400.123,
  "input_schema": {
    "field": "meeting_code",
    "label": "会议码",
    "placeholder": "请输入 4-15 位腾讯会议码",
    "type": "digits",
    "min_length": 4,
    "max_length": 15,
    "required": true
  },
  "message": "你想加入腾讯会议，但还没有提供会议码。请补充会议码。"
}
```

## 9.3 用户补参事件

```json
{
  "type": "user_input_provided",
  "event_id": "evt-031",
  "task_id": "task-001",
  "session_id": "session-001",
  "sequence": 31,
  "created_at": 1781420405.123,
  "field": "meeting_code",
  "value": "123456789"
}
```

处理规则：

```text
1. 后端校验 field 是否与 waiting_input_schema 匹配。
2. 会议码只允许数字，4-15 位。
3. 更新 task.params.meeting_code。
4. 日志只写 masked_params。
5. 如果当前任务仍可继续，则进入 SKILL_SELECTED。
6. 如果当前任务已终态，则创建新任务。
```

---

# 10. P0：ActionValidator 与 allowlist

所有 PlannerAction 下发前必须通过 ActionValidator。

新增：

```text
backend/planner/action_validator.py
backend/planner/allowlists.py
```

## 10.1 具体 allowlist

```python
ALLOWED_APPS = {
    "tencent_meeting",
}

ALLOWED_DOMAINS = {
    "bilibili.com",
    "www.bilibili.com",
    "search.bilibili.com",
}

ALLOWED_URL_SCHEMES = {
    "wemeet://",
    "wemeetapp://",
}

ALLOWED_SKILLS = {
    "Movie_Play_Skill",
    "Meeting_Join_Skill",
    "Meeting_Create_Quick_Skill",
    "TencentMeetingProbeSkill",
    "UnsupportedTargetSkill",
}

ALLOWED_TOOLS = {
    "desktop_snapshot",
    "desktop_print_control_identifiers",
    "desktop_list_windows",
    "desktop_activate_window",
    "verify_meeting_entered",
    "browser_snapshot",
    "verify_video_playing",
    "system_wait",
}

CONDITIONALLY_ALLOWED_TOOLS = {
    "desktop_find_control",
}
```

`desktop_find_control` 条件：

```text
1. 只能由云端 Planner 下发。
2. 只能用于单步探测。
3. 不能由 Skill 调用。
4. 不能产生点击动作。
5. 结果必须回传 observation。
6. 连续失败后不得继续探测。
```

## 10.2 禁止参数

ActionValidator 必须拦截：

```text
1. 任何 coordinate / x / y / bbox_center 点击参数。
2. 任何 shell / cmd / powershell / script 参数。
3. 任何 password / token / cookie / otp / verification_code。
4. 非白名单 URL / domain。
5. 非 wemeet:// 或 wemeetapp:// 的 URL Scheme。
6. 自动开启摄像头 / 麦克风的参数。
7. 自动发送消息、邮件、邀请的参数。
```

## 10.3 URL 校验

```python
def validate_url(url: str) -> bool:
    """Only allow bilibili domains for Phase 7 browser tasks."""
    ...


def validate_url_scheme(url: str) -> bool:
    """Only allow wemeet:// and wemeetapp://, with whitelisted params."""
    ...
```

URL Scheme 参数白名单：

```text
meeting_code
name
```

禁止：

```text
password
token
session
cookie
phone
otp
```

---

# 11. P0：LLM Planner 使用边界

Phase 7 可以使用 LLM 理解用户多轮语义，但 LLM 不能直接控制电脑。

## 11.1 正确链路

```text
LLM propose
  ↓
Planner normalize
  ↓
Deterministic Policy decide
  ↓
ActionValidator enforce
  ↓
Agent execute
```

## 11.2 LLM 允许输出

LLM 只能输出结构化 `PlannerAction` 候选：

```json
{
  "action_type": "DISPATCH_SKILL",
  "skill_name": "Meeting_Create_Quick_Skill",
  "params": {},
  "reason": "用户将目标从加入会议改为创建会议"
}
```

允许：

```text
1. 解析“我已经登录了，继续”为 human_response continue。
2. 解析“会议码改成 123456789”为参数修正。
3. 解析“不加入了，创建一个会议”为 MARK_SUPERSEDED + 新任务。
4. 生成面向用户的状态解释。
```

## 11.3 LLM 禁止输出

禁止：

```text
1. 直接生成坐标点击。
2. 直接生成 shell / cmd / powershell。
3. 直接生成非白名单 URL。
4. 直接生成密码、验证码、token、cookie。
5. 绕过 ActionValidator。
6. 在 circuit_breaker 后继续建议自动重试。
7. 自行决定打开摄像头、麦克风、发送消息、邀请联系人。
```

如果 LLM 输出越界 action：

```text
1. ActionValidator 必须拒绝。
2. Planner 记录 policy_violation。
3. 任务进入 WAITING_HUMAN_CONFIRMATION 或 FAILED。
4. 不得下发 Agent。
```

---

# 12. P1：Controlled tool_call recovery

Phase 7 和 Phase 6 的最大区别是：云端 Planner 可以基于 Observation 发起受控探测和恢复。

允许工具：

```text
desktop_snapshot
desktop_print_control_identifiers
desktop_find_control  # 仅云端单步探测
verify_meeting_entered
desktop_list_windows
desktop_activate_window
browser_snapshot
verify_video_playing
system_wait
```

禁止工具：

```text
coordinate_click
ocr_locate
vision_locate
run_shell
powershell
cmd
send_password
send_verification_code
```

## 12.1 controlled recovery 示例

```text
Observation:
  current_app=tencent_meeting
  cef_like_surface_detected=true
  candidate_count=0
  url_scheme_effective=false

Planner 决策：
  1. 不继续自动点击；
  2. 可选 desktop_print_control_identifiers 一次；
  3. 仍无候选则进入 human_confirmation_required(mode=manual_completion_required)。
```

## 12.2 tool_call 输出必须可验证

每个 recovery tool_call 后必须重新获得 Observation 或 verification result。

```text
1. desktop_snapshot 后必须更新 task.current_observation。
2. desktop_print_control_identifiers 后必须存入 debug_observation。
3. verify_meeting_entered 后必须返回 JOINED / WAITING_ROOM / PRE_MEETING_SETTING / UNKNOWN / TIMEOUT。
4. 任何 tool_call 失败都必须进入 ExceptionPlanner，不允许静默失败。
```

---

# 13. P1：多轮用户修正

Phase 7 必须支持用户在任务运行中修改目标。

## 13.1 支持指令

```text
“我已经登录了，继续”
“我已经手动完成了”
“取消当前任务”
“会议码改成 123456789”
“换成创建会议”
“不加入了，播放电影”
“刚才点错了，重新打开”
```

## 13.2 多轮上下文规则

```text
1. 如果任务处于 WAITING_HUMAN_CONFIRMATION，优先解析为 human_response。
2. 如果任务处于 WAITING_USER_INPUT，优先解析为补参。
3. 如果用户输入新的互斥目标，旧任务进入 SUPERSEDED。
4. 同一时间只允许一个桌面控制任务 RUNNING。
5. 新任务启动前必须确保旧任务 cancelled / superseded / terminal。
6. 不允许 Join 和 Create 两个腾讯会议任务同时控制桌面。
```

## 13.3 SUPERSEDED 示例

```text
用户：加入会议 1234
系统：进入 WAITING_HUMAN_CONFIRMATION
用户：不加入了，帮我创建一个会议
```

期望：

```text
1. 旧 Join task_state=SUPERSEDED。
2. 旧任务记录 superseded_by_task_id。
3. 新 Create task_state=TASK_CREATED。
4. Agent 不再恢复旧 Join Skill。
5. 看板中 superseded 单独统计，不计入 failed。
```

---

# 14. P1：状态解释器 StateExplainer

新增：

```text
backend/planner/state_explainer.py
```

输入：

```python
@dataclass
class StateExplainInput:
    task: TaskRecord
    latest_event: dict
    observation: dict | None
```

输出：

```python
@dataclass
class StateExplainOutput:
    title: str
    message: str
    severity: str  # info | warning | error | success
    user_options: list[str]
```

示例：

```text
CEF-like surface:
标题：腾讯会议界面暂时无法被结构化识别
说明：系统已打开腾讯会议，但当前界面的按钮无法通过 UIA / Win32 读取。请在电脑端手动完成后，点击“继续”或“我已完成”。
选项：继续 / 取消 / 我已完成

PARTIAL_SUCCESS:
标题：任务可能已完成，但未能自动验证
说明：你已确认手动完成入会。由于腾讯会议控件不可见，Agent 无法自动验证会议状态，本次记录为 partial_success。
选项：完成 / 新任务
```

---

# 15. human confirmation timeout

Phase 7 必须处理人工确认超时，避免 Agent 和任务长期卡死。

## 15.1 默认超时

```python
DEFAULT_HUMAN_CONFIRMATION_TIMEOUT_MS = 300000  # 5 minutes
```

## 15.2 触发机制

```text
1. 进入 WAITING_HUMAN_CONFIRMATION 时，写入 human_confirmation_deadline_at。
2. 后端定时扫描 pending tasks。
3. 当前时间超过 deadline 后，状态进入 HUMAN_TIMEOUT。
4. HUMAN_TIMEOUT 随后进入 FAILED。
5. 后端下发 cancel_task 或 release_task 给 Agent。
6. Agent 退出等待并回到 IDLE。
7. 前端展示“等待确认超时，任务已结束”。
```

## 15.3 超时状态流

```text
WAITING_HUMAN_CONFIRMATION
  ↓ timeout
HUMAN_TIMEOUT
  ↓
FAILED
```

## 15.4 用户超时后再点击

如果用户在超时后再点击继续：

```text
1. 后端不得恢复旧任务。
2. 返回“任务已超时，请重新发起”。
3. 可以根据用户输入创建新任务。
```

---

# 16. 任务事件与运营看板

## 16.1 task_events.jsonl

每条事件必须落盘：

```json
{
  "event_id": "evt-001",
  "task_id": "task-001",
  "session_id": "session-001",
  "sequence": 1,
  "created_at": 1781420400.123,
  "event_type": "task_state_changed",
  "from_state": "RUNNING",
  "to_state": "WAITING_HUMAN_CONFIRMATION",
  "skill_name": "Meeting_Join_Skill",
  "error_code": "CEF_LIKE_SURFACE_DETECTED",
  "planner_action": "ASK_HUMAN_CONFIRMATION",
  "message": "腾讯会议控件不可见，等待用户手动处理",
  "masked_params": {
    "meeting_code": "<meeting_code:4 digits>"
  }
}
```

## 16.2 看板指标

至少统计：

```text
1. total_tasks
2. completed_count
3. partial_success_count
4. failed_count
5. cancelled_count
6. superseded_count
7. human_confirmation_count
8. human_timeout_count
9. ask_user_input_count
10. avg_steps_per_task
11. top_error_codes
12. top_recovery_actions
13. url_scheme_not_effective_count
14. cef_like_surface_count
15. circuit_breaker_count
```

---

# 17. 新增 / 修改文件清单

## 17.1 后端新增

```text
backend/task_state.py
backend/task_store.py
backend/task_event_store.py
backend/planner/__init__.py
backend/planner/planner.py
backend/planner/exception_planner.py
backend/planner/recovery_policy.py
backend/planner/action_validator.py
backend/planner/allowlists.py
backend/planner/error_code_aliases.py
backend/planner/state_explainer.py
backend/planner/idempotency_store.py
backend/planner/human_timeout_watcher.py
```

## 17.2 后端修改

```text
backend/gateway.py
backend/session_manager.py
backend/skill_dispatcher.py
backend/intent_parser.py
backend/logger_utils.py
backend/task_metrics.py
```

## 17.3 Agent 修改

```text
agent/core/command_router.py
agent/core/event_reporter.py
agent/core/agent_state.py
agent/core/idempotency_store.py
agent/skills/meeting_join_skill.py
agent/skills/meeting_create_quick_skill.py
agent/skills/meeting_common.py
```

## 17.4 前端修改

```text
frontend/app.js
frontend/style.css
```

## 17.5 测试新增

```text
tests/test_task_state_machine.py
tests/test_task_state_transitions.py
tests/test_exception_planner.py
tests/test_planner_idempotency.py
tests/test_task_superseded_flow.py
tests/test_ask_user_for_input_flow.py
tests/test_error_code_aliases.py
tests/test_human_timeout_flow.py
tests/test_action_validator_allowlists.py
tests/test_human_confirmation_protocol.py
tests/test_phase6_cancel_baseline.py
tests/test_partial_success_flow.py
tests/test_circuit_breaker_policy.py
tests/test_multi_turn_planner.py
```

---

# 18. Agent 协议要求

Phase 7 Agent 不新增本地智能，只增加协议兼容。

## 18.1 Agent 输入事件

```text
skill_call
tool_call
human_response
cancel_task
release_task
```

所有输入事件必须包含 envelope 字段：

```text
event_id
call_id  # skill_call / tool_call 必须
session_id
task_id
sequence
created_at
```

## 18.2 Agent 输出事件

```text
agent_registered
heartbeat
step_update
tool_result
skill_result
human_confirmation_required
task_complete
task_failed
task_cancelled
circuit_breaker
```

注意：

```text
manual_completion_required 不再作为独立输出事件 type。
如需表达人工完成模式，使用：
type=human_confirmation_required, mode=manual_completion_required
```

## 18.3 human_response

输入：

```json
{
  "type": "human_response",
  "event_id": "evt-040",
  "task_id": "task-001",
  "session_id": "session-001",
  "sequence": 40,
  "created_at": 1781420400.123,
  "selected_option": "continue",
  "user_note": "已完成登录",
  "resume_policy": "from_resume_point"
}
```

`selected_option`：

```text
continue
cancel
manual_done
```

处理规则：

```text
1. continue：后端状态 HUMAN_CONFIRMED → RESUMING，Agent 按 resume_point 或 previous_safe_checkpoint 恢复。
2. cancel：后端状态 HUMAN_CANCELLED → CANCELLED，Agent 终止当前 Skill。
3. manual_done：Agent 可尝试 verify 一次；无法验证但用户确认，则 partial_success。
4. 重复 human_response event_id 不得重复恢复。
5. 终态任务收到 human_response，必须拒绝恢复。
```

## 18.4 cancel_task

输入：

```json
{
  "type": "cancel_task",
  "event_id": "evt-041",
  "task_id": "task-001",
  "session_id": "session-001",
  "sequence": 41,
  "created_at": 1781420400.123,
  "reason": "user_cancelled"
}
```

Agent 必须：

```text
1. 设置 ctx.cancelled=true。
2. 停止后续工具调用。
3. 如果当前正在等待人工确认，立即退出等待。
4. 返回 task_cancelled。
5. 清理当前 task 引用。
6. 状态回到 IDLE。
```

---

# 19. 前端要求

## 19.1 状态时间线

前端必须展示：

```text
1. 当前任务名称。
2. 当前 task_state。
3. step_update 时间线。
4. 最新电脑截图。
5. 最新错误解释。
6. 用户可选动作：继续 / 取消 / 我已手动完成。
7. ask_user_for_input 补参卡片。
8. partial_success 明确提示。
9. cancelled 明确提示。
10. superseded 明确提示。
11. human_timeout 明确提示。
```

## 19.2 人工确认卡片

卡片来源：

```text
human_confirmation_required
```

卡片字段：

```text
title
message
reason
mode
latest_screenshot
last_error
last_observation
options
timeout_remaining
```

按钮：

```text
继续
取消
我已手动完成
```

## 19.3 用户补参卡片

卡片来源：

```text
ask_user_for_input
```

要求：

```text
1. 展示字段 label / placeholder。
2. 前端做轻量格式校验。
3. 后端仍必须做最终校验。
4. 用户提交后发送 user_input_provided。
5. 不直接调用 Agent。
```

---

# 20. 验收用例

## 20.1 Phase 6 封版补测：cancel 闭环

输入：

```text
加入腾讯会议，会议码1234
```

当系统进入：

```text
human_confirmation_required(mode=manual_completion_required)
```

用户点击：

```text
取消
```

期望：

```text
1. 后端 task_state=CANCELLED。
2. Agent 返回 task_cancelled。
3. Agent 状态回到 IDLE。
4. 前端展示“任务已取消”。
5. task_events.jsonl 记录 cancelled。
6. 立即提交“搜索一部热门电影并播放相关视频”可以执行。
```

## 20.2 continue 恢复

```text
用户：创建一个腾讯会议
系统：需要登录，进入 WAITING_HUMAN_CONFIRMATION
用户：我已经登录了，继续
```

期望：

```text
1. Planner 识别为 human_response continue。
2. 后端状态 HUMAN_CONFIRMED → RESUMING。
3. Agent 从 resume_point 恢复。
4. 不新建重复任务。
```

## 20.3 manual_done partial_success

```text
用户：加入腾讯会议，会议码1234
系统：腾讯会议控件不可见，请手动完成后点击继续
用户：我手动完成了
```

期望：

```text
1. Planner 下发 human_response selected_option=manual_done。
2. Agent 可尝试 verify_meeting_entered 一次。
3. 如果 verify 不成功但用户确认完成，返回 partial_success。
4. 前端展示 partial_success，不展示 failed。
5. 看板 partial_success +1。
```

## 20.4 ASK_USER_FOR_INPUT：缺失会议码

```text
用户：加入腾讯会议
```

期望：

```text
1. 不启动 Agent。
2. task_state=WAITING_USER_INPUT。
3. 前端展示会议码补充卡片。
4. 用户输入 123456789 后，更新 task.params。
5. 启动 Meeting_Join_Skill。
```

## 20.5 ASK_USER_FOR_INPUT：会议码无效后修改

```text
用户：加入腾讯会议，会议码12
系统：会议码无效
用户：改成 123456789
```

期望：

```text
1. Planner 识别为当前 Join task 的参数修正。
2. 重新校验 123456789。
3. 日志中展示 <meeting_code:9 digits>。
4. 不把 12 继续下发 Agent。
```

## 20.6 SUPERSEDED：切换任务

```text
用户：加入会议 1234
系统：等待人工确认
用户：不加入了，帮我创建一个会议
```

期望：

```text
1. Planner 将旧 Join task 标记为 SUPERSEDED。
2. task.superseded_by_task_id 指向新 Create task。
3. 启动 Meeting_Create_Quick_Skill。
4. 不同时运行两个桌面控制任务。
```

## 20.7 circuit_breaker

模拟 Agent 返回：

```json
{
  "type": "circuit_breaker",
  "task_id": "task-001",
  "error": {
    "code": "CIRCUIT_BREAKER",
    "detail": "max consecutive failures exceeded"
  }
}
```

期望：

```text
1. 后端不进入普通重试。
2. task_state=WAITING_HUMAN_CONFIRMATION。
3. 前端展示熔断说明、last_error、last_observation。
4. 用户只能 continue / cancel / manual_done。
```

## 20.8 CEF-like surface

模拟 Observation：

```json
{
  "cef_like_surface_detected": true,
  "candidate_count": 0,
  "url_scheme_effective": false
}
```

期望：

```text
1. Planner 不下发坐标点击。
2. Planner 不调用 OCR。
3. Planner 最多下发一次 desktop_print_control_identifiers。
4. 无候选后进入 WAITING_HUMAN_CONFIRMATION。
```

## 20.9 幂等测试

重复发送同一个 `tool_call.call_id`：

```text
期望：Agent 不重复执行工具，返回缓存结果。
```

重复发送同一个 `human_response.event_id`：

```text
期望：后端不重复恢复任务。
```

## 20.10 human timeout

```text
系统进入 WAITING_HUMAN_CONFIRMATION
用户 5 分钟内无响应
```

期望：

```text
1. task_state=HUMAN_TIMEOUT → FAILED。
2. Agent 退出等待并回到 IDLE。
3. 前端展示“等待确认超时”。
4. 超时后用户再点继续，不恢复旧任务。
```

## 20.11 ActionValidator allowlist

尝试下发：

```text
非白名单 URL
坐标点击
shell 命令
password 参数
非 wemeet URL Scheme
```

期望：

```text
1. 全部被 ActionValidator 拦截。
2. 不下发 Agent。
3. 写入 policy_violation 日志。
```

---

# 21. 日志与脱敏要求

## 21.1 会议码脱敏

真实 params 可以包含：

```json
{"meeting_code": "123456789"}
```

日志、前端、task_events 只能展示：

```text
<meeting_code:9 digits>
```

禁止：

```text
1. 把脱敏后的会议码传给 Skill。
2. 在 step_update 中打印完整会议码。
3. 在异常 detail 中打印完整会议码。
4. 在 URL Scheme 日志中打印完整 meeting_code。
```

## 21.2 event 日志字段

必须记录：

```text
event_id
task_id
session_id
sequence
created_at
event_type
from_state
to_state
planner_action
error_code
canonical_error_code
retry_count
skill_name
tool_name
masked_params
policy_result
```

---

# 22. Codex 执行顺序建议

建议按以下顺序实现，避免一上来写复杂 Planner：

```text
1. 新增 TaskState / TaskRecord / allowed transitions。
2. 新增 EventEnvelope / call_id / event_id 幂等模型。
3. 统一 human_confirmation_required 协议，废弃独立 manual_completion_required type。
4. 新增 error_code_aliases。
5. 新增 allowlists 与 ActionValidator。
6. 新增 ASK_USER_FOR_INPUT 流程。
7. 新增 ExceptionPlanner P0 路由表。
8. 新增 human timeout watcher。
9. 接入 gateway / session_manager / skill_dispatcher。
10. 改造前端人工确认卡片和补参卡片。
11. 增加测试。
12. 回归 Phase 4 / Phase 5 / Phase 6。
```

---

# 23. 不要做的事情

Phase 7 期间不要做：

```text
1. 不要接入 OCR。
2. 不要接入截图理解。
3. 不要做坐标点击。
4. 不要把 Agent 改成本地 ReAct Agent。
5. 不要让 Skill 调 Planner。
6. 不要让 LLM 直接生成 tool_call params。
7. 不要支持任意网站。
8. 不要支持任意应用。
9. 不要自动登录腾讯会议。
10. 不要自动输入密码 / 验证码。
11. 不要自动打开摄像头 / 麦克风。
12. 不要自动发送会议邀请。
13. 不要在 circuit_breaker 后自动重试。
14. 不要把 SUPERSEDED 记成 FAILED。
15. 不要把 WAITING_USER_INPUT 误当成 WAITING_HUMAN_CONFIRMATION。
```

---

# 24. Phase 7 验收标准

Phase 7 验收通过条件：

```text
1. TaskStateMachine 存在，并强制合法流转。
2. PARTIAL_SUCCESS、SUPERSEDED、WAITING_USER_INPUT 均可被正确记录和展示。
3. human_confirmation_required 与 manual_completion_required 关系统一。
4. 所有 command/event 具备 event_id / call_id / task_id / session_id / sequence / created_at。
5. 重复 call_id 不会导致重复执行。
6. MISSING_MEETING_CODE / INVALID_MEETING_CODE 进入 ASK_USER_FOR_INPUT，不下发 Agent。
7. error.code alias 能归一化到 canonical code。
8. ActionValidator 能拦截非白名单 app/domain/scheme、坐标、shell、敏感参数。
9. LLM 只能输出 PlannerAction 候选，不能绕过 policy 和 validator。
10. circuit_breaker 必须进入 WAITING_HUMAN_CONFIRMATION，不自动重试。
11. human timeout 能从 WAITING_HUMAN_CONFIRMATION → HUMAN_TIMEOUT → FAILED。
12. 用户切换互斥任务时，旧任务进入 SUPERSEDED，新任务正常启动。
13. Phase 6 cancel baseline 回归通过。
14. Movie_Play_Skill、Meeting_Join_Skill、Meeting_Create_Quick_Skill 回归不退化。
15. 前端能展示人工确认、用户补参、partial_success、cancelled、superseded、timeout。
```

---

# 25. 交付物

Codex 完成 Phase 7 V1.1 后，应交付：

```text
1. 后端 TaskStateMachine 与 TaskStore。
2. EventEnvelope 与幂等处理。
3. human_confirmation_required 统一协议。
4. ASK_USER_FOR_INPUT 协议与前端卡片。
5. ExceptionPlanner P0。
6. ActionValidator 与 allowlists。
7. error.code alias 归一化。
8. human timeout watcher。
9. 多轮修正和 SUPERSEDED 流程。
10. task_events.jsonl 与看板指标。
11. Phase 7 测试用例。
12. Phase 4 / Phase 5 / Phase 6 回归结果。
```

---

# 26. 最终结论

Phase 7 V1.1 可以进入实现。

但实现顺序必须先协议、状态、安全，再 Planner：

```text
状态机先于 Planner；
事件协议先于恢复流程；
错误码先于异常路由；
ActionValidator 先于 tool_call recovery；
用户补参先于多轮自由修正；
幂等机制先于 WebSocket 重连；
human timeout 先于长期等待人工确认。
```

Phase 7 的边界再次确认：

```text
云端半自主 Planner：可以做受控异常编排。
多模态电脑 Agent：留到 Phase 8 / V3。
```


---

# 27. V1.2 追加实现补丁清单

Codex 在实现 V1.2 时，必须在 V1.1 基础上补以下 5 项，不得改变 Phase 7 的阶段边界。

## 27.1 PlannerActionType 恢复动作

必须新增：

```python
class PlannerActionType(str, Enum):
    SEND_HUMAN_RESPONSE = "SEND_HUMAN_RESPONSE"
    RESUME_TASK = "RESUME_TASK"
```

使用规则：

```text
1. 用户说“我已登录，继续 / 权限处理好了 / 我已手动完成”时，Planner 输出 SEND_HUMAN_RESPONSE。
2. SEND_HUMAN_RESPONSE 生成 human_response 协议，不重新创建 skill_call。
3. 后端收到 human_response 并合法校验后，状态从 WAITING_HUMAN_CONFIRMATION -> HUMAN_CONFIRMED -> RESUMING。
4. RESUME_TASK 只能从 resume_point 或 previous_safe_checkpoint 恢复。
5. 终态任务禁止 SEND_HUMAN_RESPONSE / RESUME_TASK。
```

## 27.2 task_id 必填边界

```text
1. 任务创建前的 user_message / task_create_request 可以 task_id=null。
2. TASK_CREATED 之后，所有事件、命令、结果、人工确认响应、用户补参响应必须携带 task_id。
3. Agent 不允许执行 task_id 为空的 command。
4. 后端不允许把 task_id 为空的结果写入某个活跃任务。
```

## 27.3 会议类 canonical error.code

新增 canonical code：

```text
MEETING_PASSWORD_REQUIRED
DISPLAY_NAME_INPUT_REQUIRED
PRE_MEETING_SETTING_UNRESOLVED
```

处理规则：

```text
MEETING_PASSWORD_REQUIRED -> ASK_HUMAN_CONFIRMATION，禁止自动输入密码。
DISPLAY_NAME_INPUT_REQUIRED -> ASK_USER_FOR_INPUT 或 ASK_HUMAN_CONFIRMATION，只能处理显示名，不能输入手机号、账号、密码。
PRE_MEETING_SETTING_UNRESOLVED -> ASK_HUMAN_CONFIRMATION，不自动开启麦克风或摄像头。
```

URL Scheme 历史错误继续 alias：

```text
URL_SCHEME_FAILED -> URL_SCHEME_NOT_EFFECTIVE
URL_SCHEME_NOT_VERIFIED -> URL_SCHEME_NOT_EFFECTIVE
```

## 27.4 original_error_code / canonical_error_code

所有错误事件必须同时包含：

```json
{
  "original_error_code": "MAX_STEPS_EXCEEDED",
  "canonical_error_code": "CIRCUIT_BREAKER"
}
```

策略层只读 canonical，看板和日志同时展示 original 与 canonical。

## 27.5 异常恢复阶段可被 SUPERSEDED

状态流转必须允许：

```text
ERROR_RECEIVED -> SUPERSEDED
RECOVERY_PLANNING -> SUPERSEDED
RETRYING -> SUPERSEDED
```

典型场景：

```text
系统正在处理加入会议异常
用户输入：算了，换成创建会议
旧任务：SUPERSEDED
新任务：TASK_CREATED -> Meeting_Create_Quick_Skill
```

---

# 28. V1.2 追加测试用例

必须新增或补充：

```text
tests/test_planner_human_response_action.py
tests/test_event_envelope_task_id_rules.py
tests/test_meeting_error_canonical_codes.py
tests/test_error_envelope_original_canonical.py
tests/test_superseded_during_recovery.py
```

验收点：

```text
1. 用户“我已经登录了，继续”必须生成 SEND_HUMAN_RESPONSE，而不是重新 dispatch skill。
2. TASK_CREATED 之后的事件如果缺少 task_id，必须被拒绝并记录 protocol_error。
3. MEETING_PASSWORD_REQUIRED / DISPLAY_NAME_INPUT_REQUIRED / PRE_MEETING_SETTING_UNRESOLVED 都能进入正确 PlannerAction。
4. MAX_STEPS_EXCEEDED alias 到 CIRCUIT_BREAKER 时，original_error_code 仍然保留。
5. ERROR_RECEIVED / RECOVERY_PLANNING / RETRYING 阶段收到互斥新任务时，旧任务进入 SUPERSEDED。
```
