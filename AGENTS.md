# AGENTS.md — LEBO CLAW / 龙虾脑 Windows Agent 架构与执行规范

版本：V1.2.3 能力演进边界版
最后更新：2026-06-13
对应产品：LEBO CLAW / 龙虾脑跨屏助手

### V1.2.3 补充说明

本次补充不改变 V1.2.2 的执行边界，只明确“自主决策”能力的阶段归属，避免 Codex 在 Phase 6 过早引入开放式 Planner 或多模态点击逻辑：

```text
1. Phase 6 只做可控 Skill 闭环，不引入自主决策
2. Phase 7 才引入云端半自主 Planner
3. Phase 8 / V3 才引入多模态自主 Computer Agent
```

### V1.2.2 补充说明

本次补充不改变 V1.2.1 的总体架构，只针对 Codex 生成代码时可能产生混淆的 2 个边界点做明确约束：

```text
1. desktop_find_control 仅用于云端 ReAct 单步探测，Skill 内部禁止使用
2. circuit_breaker 是硬熔断事件，云端状态机必须直接进入人工确认
```

### V1.2.1 补充说明

V1.2.1 不改变 V1.2 的总体架构，只增强工程落地时最容易卡住的 4 个关键点：

```text
1. Desktop ref 生成、缓存与失效机制
2. Browser ref 失败后的受控文本降级工具
3. Cloud Brain 任务编排状态机与异常分支策略
4. human_confirmation 后的 Skill 暂停、恢复与 resume_point 机制
```

---

## 0. 项目目标

LEBO CLAW / 龙虾脑 是一个跨屏 AI 电脑助手 Demo。

用户在手机网页端输入一句自然语言指令，系统驱动一台 Windows 电脑完成任务，并在手机端实时反馈执行状态、电脑截图、成功结果、失败原因和人工确认请求。

本阶段目标不是做完整通用电脑 Agent，而是交付一个**可运行、可演示、可解释、可扩展**的 MVP。

MVP 必须覆盖：

```text
1. 搜索一部热门电影并播放相关视频
2. 加入腾讯会议，会议码 1234
3. 创建一个腾讯会议
```

---

## 1. 核心架构原则

### 1.1 一句话原则

```text
云端是大脑，Windows Agent 是双手和眼睛。
```

### 1.2 职责边界

| 模块 | 职责 |
|---|---|
| 手机端 | 用户输入、语音输入、多轮对话、状态查看、截图查看、人工确认、停止任务 |
| 云端大脑 | 意图理解、上下文管理、ReAct 编排、LLM 决策、异常分支决策、任务调度 |
| Windows Agent | 接收云端指令，执行 Skill 或 Tool，采集 Observation，回传结果 |
| Skill 层 | 本地确定性状态机，用于固定场景快速执行，不调用 LLM |
| Tool 层 | 浏览器、桌面、系统原子工具，不包含业务逻辑 |

### 1.3 必须遵守的原则

1. **LLM 决策引擎必须在云端**
   - Windows Agent 内部不放开放式 LLM 决策循环。
   - Windows Agent 不做长期记忆。
   - Windows Agent 不做全局任务规划。

2. **Windows Agent 是轻量无状态执行器**
   - 负责通信、路由、工具调用、观察采集、状态回传。
   - 可以执行确定性 Skill 状态机。
   - 不允许自行扩展任务目标。

3. **Skill 是确定性状态机**
   - Skill 内部禁止调用 LLM。
   - Skill 不做开放式 ReAct。
   - Skill 只按预设流程执行固定场景。
   - Skill 遇到异常时，必须返回结构化错误和 Observation，由云端决定下一步。

4. **Tool 必须原子化**
   - 一个 Tool 只做一件事。
   - Tool 不写业务流程。
   - Tool 不理解“加入会议”“播放电影”这类业务目标。

5. **结构化观察优先**
   - 浏览器侧：Accessibility Tree + ref。
   - 桌面侧：UIAutomation + automation_id / name + control_type。
   - 截图只用于展示、异常辅助和视觉兜底。

6. **严禁坐标优先**
   - 坐标点击只能作为最后兜底。
   - 默认不得依赖固定坐标完成主流程。

7. **实时反馈**
   - 每个关键步骤必须回传 step_update。
   - 手机端必须能看到当前 Windows 界面截图或缩略图。
   - 出错时必须展示失败原因和建议。

8. **安全可控**
   - MVP 只允许访问白名单网站和白名单应用。
   - 禁止文件删除、系统设置修改、支付、任意 shell 命令、自动输入密码。

---

## 2. 总体架构

```text
┌───────────────┐         WebSocket / HTTP        ┌────────────────────────────────────────┐
│    手机端      │ ◄────────────────────────────► │                云端大脑                 │
│               │                                │                                        │
│ - 语音输入     │                                │ - Session Manager                      │
│ - 文本输入     │                                │ - 对话上下文                            │
│ - 多轮修正     │                                │ - 意图识别                              │
│ - 状态时间线   │                                │ - LLM ReAct 编排器                      │
│ - 截图查看     │                                │ - Skill / Tool 调度                     │
│ - 人工确认     │                                │ - 异常分支决策                          │
│ - 停止任务     │                                │ - 运营看板                              │
└───────────────┘                                └────────────────┬───────────────────────┘
                                                                  │
                                                                  │ WebSocket
                                                                  │ skill_call / tool_call
                                                                  ▼
┌─────────────────────────────────────────────────────────────────────────────────────┐
│                        Windows Agent Runtime                                         │
│                   轻量无状态执行器：只负责观察和执行                                  │
│                                                                                     │
│  ┌───────────────────────────────────────────────────────────────────────────────┐  │
│  │                            Agent Core                                          │  │
│  │                                                                               │  │
│  │  - WebSocket Client：连接云端、注册、心跳、重连                                │  │
│  │  - Command Router：接收 skill_call / tool_call / cancel_task                  │  │
│  │  - Skill Executor：启动确定性 Skill 状态机                                     │  │
│  │  - Tool Router：调用原子化工具                                                  │  │
│  │  - Observation Collector：按 minimal / light / full 采集状态                   │  │
│  │  - Event Reporter：回传 step_update / tool_result / task_complete / error     │  │
│  │  - Circuit Breaker：步数上限、连续失败熔断                                      │  │
│  │                                                                               │  │
│  │  注意：Agent Core 不包含 LLM 决策引擎，不包含长期记忆，不做全局规划。              │  │
│  └──────────────────────────────────────┬────────────────────────────────────────┘  │
│                                         │                                           │
│  ┌──────────────────────────────────────▼────────────────────────────────────────┐  │
│  │                              Skills 层                                         │  │
│  │                         确定性状态机，无 LLM                                    │  │
│  │                                                                               │  │
│  │  - Movie_Play_Skill                                                           │  │
│  │    open_browser → snapshot → type_ref → click_ref → verify_video_playing       │  │
│  │                                                                               │  │
│  │  - Meeting_Join_Skill                                                         │  │
│  │    launch_app → snapshot → click_join → input_code → click_join → verify       │  │
│  │                                                                               │  │
│  │  - Meeting_Create_Quick_Skill                                                  │  │
│  │    launch_app → snapshot → click_quick_meeting → verify → return_info          │  │
│  │                                                                               │  │
│  │  - Meeting_Schedule_Skill                                                      │  │
│  │    open_web → login_check → fill_form → submit → verify                        │  │
│  └──────────────────────────────────────┬────────────────────────────────────────┘  │
│                                         │                                           │
│  ┌──────────────────────────────────────▼────────────────────────────────────────┐  │
│  │                               Tools 层                                         │  │
│  │                            原子化执行能力                                      │  │
│  │                                                                               │  │
│  │  - Browser Tool：Playwright / CDP，snapshot + ref 定位                         │  │
│  │  - Desktop Tool：UIAutomation / pywinauto，automation_id 优先                   │  │
│  │  - System Tool：截图、剪贴板、进程、等待、系统状态                              │  │
│  └──────────────────────────────────────┬────────────────────────────────────────┘  │
│                                         │                                           │
│                                     Windows OS                                      │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. 云端大脑职责

云端是唯一拥有完整任务上下文和 LLM 决策能力的模块。

### 3.1 云端模块

| 模块 | 职责 |
|---|---|
| API Gateway | 手机端和 Agent 的连接入口 |
| Session Manager | 保存用户对话、任务状态、多轮上下文 |
| Intent Parser | 将自然语言解析为任务类型和参数 |
| ReAct Orchestrator | 基于 Observation 决定下一步 tool_call 或 skill_call |
| Skill Dispatcher | 判断是否可以调用本地确定性 Skill |
| Exception Planner | 根据 error.code / error.suggestion 决定重试、改参、人工确认或失败 |
| Event Streamer | 将 Agent 状态实时推送给手机端 |
| Dashboard Service | 聚合任务数据和运行指标 |

### 3.2 云端可以下发两类指令

#### A. skill_call

用于固定场景，减少网络往返和 token 消耗。

```json
{
  "type": "skill_call",
  "task_id": "task-001",
  "skill_name": "Meeting_Join_Skill",
  "params": {
    "meeting_code": "1234"
  },
  "observation_level": "light",
  "max_steps": 10
}
```

#### B. tool_call

用于调试、异常恢复、云端 ReAct 精细控制。

```json
{
  "type": "tool_call",
  "task_id": "task-001",
  "call_id": "call-003",
  "tool_name": "desktop_snapshot",
  "params": {
    "window_title": "腾讯会议"
  },
  "observation_level": "full",
  "timeout_ms": 15000
}
```

### 3.3 云端任务编排状态机（V1.2.1 补充）

云端大脑必须维护每个 task 的生命周期状态，不能只做简单消息转发。

```text
TASK_CREATED
  ↓
INTENT_PARSING
  ↓
INTENT_PARSED
  ↓
SKILL_SELECTED / TOOL_PLAN_SELECTED
  ↓
DISPATCHING_TO_AGENT
  ↓
RUNNING
  ↓
WAITING_AGENT_RESULT
  ↓
COMPLETED / FAILED / CANCELLED
```

当任务进入需要人工处理或异常恢复时，状态机进入分支：

```text
RUNNING
  ↓
WAITING_HUMAN_CONFIRMATION
  ↓
HUMAN_CONFIRMED / HUMAN_CANCELLED / HUMAN_TIMEOUT
  ↓
RESUMING / CANCELLED / FAILED
```

异常恢复分支：

```text
WAITING_AGENT_RESULT
  ↓
ERROR_RECEIVED
  ↓
RECOVERY_PLANNING
  ↓
RETRYING / ASKING_HUMAN / FAILING
  ↓
RUNNING / WAITING_HUMAN_CONFIRMATION / FAILED
```

硬熔断分支（V1.2.2 补充）：

```text
WAITING_AGENT_RESULT
  ↓
CIRCUIT_BREAK_DETECTED
  ↓
WAITING_HUMAN_CONFIRMATION
  ↓
HUMAN_CONFIRMED / HUMAN_CANCELLED / HUMAN_TIMEOUT
  ↓
RESUMING / CANCELLED / FAILED
```

`circuit_breaker` 不属于普通可恢复错误。云端收到 Agent 上报的 `circuit_breaker` 事件后，禁止进入普通 `RECOVERY_PLANNING` 再让 LLM 决定是否重试，必须直接进入 `WAITING_HUMAN_CONFIRMATION`。

处理规则：

```text
1. circuit_breaker 是硬熔断事件，不允许云端继续自动重试。
2. 云端必须向手机端展示最后一次 full observation、last_error、失败步骤和建议。
3. 用户选择继续后，云端只能下发 human_response，由 Agent 按 resume_point 或 previous_safe_checkpoint 恢复。
4. 用户取消则进入 CANCELLED。
5. 用户超时则进入 FAILED。
6. 如果 last_error.code 属于 APP_NOT_ALLOWED、DOMAIN_NOT_ALLOWED、PERMISSION_DENIED 等安全类错误，则禁止自动继续。
```

### 3.4 云端异常分支决策表（V1.2.1 补充）

云端收到 `task_failed`、`tool_result.status=failed` 或 `circuit_breaker` 后，必须依据 `error.code` 做确定性处理，避免 LLM 陷入无限 ReAct。

其中 `circuit_breaker` 是硬熔断事件，优先级高于普通 `error.code` 恢复策略。它不能被解释为“再规划一次重试”，只能进入暂停与人工确认。

| error.code | 云端默认处理 | 最大次数 | 手机端表现 |
|---|---|---:|---|
| `POPUP_DETECTED` | 下发 `desktop_close_popup`，随后重新 `desktop_snapshot` | 1 | 展示“正在处理弹窗” |
| `ELEMENT_NOT_FOUND` | 下发 full snapshot；桌面场景追加 `desktop_print_control_identifiers` | 1 | 展示“正在重新识别界面” |
| `ELEMENT_NOT_INTERACTABLE` | 等待 1 秒后重新 snapshot，再重试点击/输入 | 1 | 展示“控件暂不可操作，正在重试” |
| `TIMEOUT` | 重新 snapshot；若窗口/页面无变化则失败 | 1 | 展示“页面或应用响应较慢” |
| `LOGIN_REQUIRED` | 转入 `WAITING_HUMAN_CONFIRMATION` | 1 | 展示登录/扫码处理卡片 |
| `PERMISSION_DENIED` | 转入 `WAITING_HUMAN_CONFIRMATION` | 1 | 展示权限处理卡片 |
| `APP_NOT_FOUND` | 直接失败 | 0 | 提示用户安装白名单应用 |
| `APP_NOT_ALLOWED` | 安全拦截，直接失败 | 0 | 提示不支持该应用 |
| `DOMAIN_NOT_ALLOWED` | 安全拦截，直接失败 | 0 | 提示不支持该网站 |
| `INVALID_MEETING_CODE` | 询问用户重新输入会议码，不自动猜测 | 0 | 展示会议码错误卡片 |
| `NO_SEARCH_RESULT` | 允许云端改写搜索词一次，再失败 | 1 | 展示“未找到结果，尝试换一种搜索方式” |
| `CONNECTION_LOST` | 等待 Agent 重连；超时后失败 | 1 | 展示“电脑端连接中断” |
| `MAX_STEPS_EXCEEDED` | 触发熔断并暂停 | 0 | 展示“执行步骤过多，已暂停” |
| `CIRCUIT_BREAKER` | 进入 `CIRCUIT_BREAK_DETECTED`，直接暂停并请求用户确认是否继续 | 0 | 展示熔断说明、last_error 与截图 |

### 3.5 云端 ReAct 使用边界（V1.2.1 补充）

MVP 阶段云端可以使用 LLM 辅助理解用户意图和选择 Skill，但不能让 LLM 直接自由控制电脑。

```text
允许：
1. 将“帮我开个腾讯会议”解析为 Meeting_Create_Quick_Skill。
2. 将“加入会议 1234”解析为 Meeting_Join_Skill + meeting_code=1234。
3. 在 NO_SEARCH_RESULT 时将“热门电影”改写为“热门电影 预告片”。
4. 根据结构化 error.code 选择预设恢复策略。

禁止：
1. LLM 直接生成任意坐标点击。
2. LLM 绕过白名单访问任意网站或应用。
3. LLM 自行决定输入密码、支付、发送消息、删除文件。
4. LLM 在 Agent 连续失败后无限重试。
```

### 3.6 能力演进边界：Phase 6 / Phase 7 / Phase 8（V1.2.3 补充）

LEBO CLAW 的自主能力必须分阶段演进。Phase 6 当前目标是稳定交付 MVP，不引入开放式自主决策；Phase 7 才引入云端半自主 Planner；Phase 8 / V3 才引入多模态自主 Computer Agent。

#### A. Phase 6：确定性 Skill 闭环

Phase 6 的目标是“能跑通、能录屏、能解释、不会失控”。本阶段必须坚持确定性 Skill 状态机，不引入本地 LLM，不引入开放式 Planner，不允许 Windows Agent 自行规划任务。

Phase 6 允许：

```text
1. 云端根据用户输入选择固定 Skill。
2. Skill 按预设状态机执行 Join / Create / Movie 等固定场景。
3. UIA / Win32 可见时，优先通过 snapshot 返回的 ref 执行点击和输入。
4. UIA / Win32 不可见时，按白名单和安全规则尝试受控降级。
5. URL Scheme 无效、登录、权限、CEF-like surface 等场景进入 human_confirmation_required。
6. 用户 continue/cancel 后，Agent 按 resume_point 或 previous_safe_checkpoint 恢复或取消。
7. 每个关键步骤回传 step_update、截图、结构化 error 和建议。
```

Phase 6 禁止：

```text
1. 禁止在 Agent 或 Skill 内部引入 LLM 自主决策。
2. 禁止 Skill 问 LLM “下一步做什么”。
3. 禁止让 LLM 生成任意坐标点击。
4. 禁止用截图理解、OCR、图像模板匹配作为主流程定位方式。
5. 禁止 CEF-like surface 不可识别时假装成功。
6. 禁止连续失败后自动无限重试。
7. 禁止绕过白名单、登录、权限和敏感输入限制。
```

Phase 6 验收重点：

```text
1. Join / Create / Movie 能正确分发。
2. meeting_code 等真实参数只在日志展示层脱敏，不污染实际 skill_call params。
3. UIA / Win32 不可见时能给出明确 reason、message、resume_point。
4. human_confirmation continue/cancel 闭环。
5. Agent 不因等待人工确认而错误释放任务或出现 idle stale task。
6. 失败时不假成功，手机端能看到最后一次 observation 和建议。
```

#### B. Phase 7：云端半自主 Planner

Phase 7 可以引入云端 Planner，但 Planner 只负责基于 Observation 做受控规划，不直接绕过安全边界操作电脑。Windows Agent 仍是轻量执行器，Skill 仍是确定性状态机。

Phase 7 Planner 可以做：

```text
1. 理解多轮上下文和用户修正指令。
2. 根据 task state、observation、error.code 判断下一步。
3. 在预设策略内选择重试、换 Skill、下发 tool_call、请求人工确认或失败。
4. 根据结构化 Observation 生成面向用户的状态解释。
5. 将“继续 Join / 切换 Create / 取消当前任务”等多轮意图映射为明确调度动作。
```

Phase 7 Planner 禁止：

```text
1. 禁止直接生成任意坐标点击。
2. 禁止绕过白名单网站、白名单应用和安全策略。
3. 禁止自动输入密码、验证码、支付信息或敏感身份信息。
4. 禁止将 Windows Agent 升级为本地开放式 ReAct Agent。
5. 禁止在连续失败、熔断或安全错误后继续自动尝试。
```

Phase 7 的典型决策示例：

```text
Observation:
  current_page=unknown
  cef_like_surface_detected=true
  candidate_count=0
  url_scheme_effective=false

Planner 决策:
  不继续自动点击
  进入 human_confirmation_required
  要求用户在电脑端处理后点击继续
```

#### C. Phase 8 / V3：多模态自主 Computer Agent

Phase 8 / V3 才允许引入截图理解、视觉定位、候选动作生成和动作验证，用于向通用电脑 Agent 演进。

V3 必须满足：

```text
1. 每一步动作前必须有 Observation。
2. 每一步动作后必须验证结果。
3. 高风险动作必须人工确认。
4. 不允许连续盲点或连续未验证点击。
5. 用户必须能随时中断任务。
6. 所有动作、原因、输入、结果都必须记录日志。
7. 多模态 Planner 必须融合截图、控件树、窗口状态和安全策略，而不是只看截图。
```

V3 仍然禁止：

```text
1. 自动输入密码、验证码、支付信息。
2. 自动执行删除文件、修改系统设置、支付、发送敏感消息等高风险动作。
3. 绕过白名单和人工确认。
4. 无 Observation 的盲目操作。
```

### 3.7 云端 Resume 指令（V1.2.1 补充）

当 Agent 因 `human_confirmation_required` 暂停 Skill 后，云端收到用户点击“继续执行”时，应优先下发 `human_response`，由 Agent 按本地 `resume_point` 恢复。

```json
{
  "type": "human_response",
  "task_id": "task-001",
  "selected_option": "continue",
  "user_note": "已完成登录",
  "resume_policy": "from_resume_point"
}
```

`resume_policy` 可选值：

| 值 | 含义 |
|---|---|
| `from_resume_point` | 从 Skill 暂停点继续，默认策略 |
| `from_previous_safe_checkpoint` | 从上一个安全检查点继续 |
| `restart_skill` | 仅在 Skill 明确支持幂等重启时使用 |
| `cancel` | 用户取消任务 |

---

## 4. Windows Agent Core

Windows Agent Core 是轻量执行运行时，不是本地大脑。

### 4.1 Agent Core 允许做的事情

```text
1. 注册到云端
2. 维持 WebSocket 长连接
3. 发送心跳
4. 接收云端 skill_call / tool_call
5. 路由到 Skill 或 Tool
6. 采集 Observation
7. 回传 step_update / tool_result / task_complete / task_failed
8. 执行局部确定性重试
9. 触发 human_confirmation_required
10. 执行安全拦截和熔断
```

### 4.2 Agent Core 禁止做的事情

```text
1. 禁止内置 LLM 决策引擎
2. 禁止执行开放式 ReAct 循环
3. 禁止维护长期用户记忆
4. 禁止自行解释用户意图
5. 禁止自行扩展任务范围
6. 禁止访问非白名单网站或应用
7. 禁止执行任意 shell 命令
8. 禁止自动输入密码
```

### 4.3 Agent 状态机

```text
OFFLINE
  ↓
STARTING
  ↓
REGISTERING
  ↓
IDLE
  ↓
EXECUTING_SKILL / EXECUTING_TOOL
  ↓
WAITING_HUMAN_CONFIRMATION
  ↓
IDLE / FAILED / CANCELLED
```

---

## 5. Skill 层规范

### 5.1 Skill 定义

Skill 是运行在 Windows Agent 内部的**确定性状态机**。

它用于把固定场景中的多步工具调用封装为一个本地流程，从而降低云端和 Agent 的往返次数。

### 5.2 Skill 的价值

```text
不用 Skill：
云端需要连续下发 8-12 次 tool_call，延迟高，token 消耗高。

使用 Skill：
云端下发 1 次 skill_call，本地按确定性流程执行，中途持续回传 step_update。
```

### 5.3 Skill 禁止事项

```text
1. Skill 内部禁止调用 LLM
2. Skill 内部禁止开放式自主决策
3. Skill 不允许改变任务目标
4. Skill 不允许访问白名单外资源
5. Skill 遇到不确定情况必须上报云端或请求人工确认
```

### 5.4 Skill 允许的局部判断

Skill 可以做有限、确定性的局部判断：

```text
1. 等待窗口出现
2. 检查控件是否存在
3. 判断是否检测到登录弹窗
4. 判断是否进入会议界面
5. 页面加载失败后重新 snapshot 一次
6. 弹窗出现后尝试 close_popup 一次
```

### 5.5 Skill 不允许的局部判断

```text
1. 不允许问 LLM “下一步做什么”
2. 不允许自行搜索新的网页路径
3. 不允许根据截图自由点击未知区域
4. 不允许绕过安全限制
5. 不允许无限重试
```

### 5.6 Skill 统一接口

```python
class SkillContext:
    task_id: str
    skill_name: str
    params: dict
    tools: ToolRegistry
    reporter: EventReporter
    observation_level: str
    max_steps: int
    cancelled: bool

class SkillResult:
    status: str  # success | failed | need_human | cancelled
    message: str
    data: dict
    error: dict | None
    final_observation: dict | None

async def execute(ctx: SkillContext) -> SkillResult:
    pass
```

---

## 6. MVP Skills

### 6.1 Movie_Play_Skill

#### 目标

在 B 站搜索指定关键词，并播放第一个相关视频。

#### 输入

```json
{
  "keyword": "热门电影预告片"
}
```

#### 状态机

```text
START
  ↓
OPEN_BILIBILI
  ↓
SNAPSHOT_HOME
  ↓
FIND_SEARCH_BOX
  ↓
TYPE_KEYWORD
  ↓
PRESS_ENTER
  ↓
WAIT_SEARCH_RESULT
  ↓
SNAPSHOT_RESULT
  ↓
CLICK_FIRST_VIDEO
  ↓
WAIT_VIDEO_PAGE
  ↓
VERIFY_VIDEO_PLAYING
  ↓
SUCCESS / FAILED
```

#### 工具调用流程

```text
1. browser_open("https://www.bilibili.com")
2. browser_snapshot()
3. 从 snapshot 中寻找 role=searchbox 或 name 包含“搜索”的 ref
4. browser_type_ref(ref, keyword)
5. browser_press_key("Enter")
6. system_wait(2000)
7. browser_snapshot()
8. 从 snapshot 中寻找第一个 role=link 且疑似视频结果的 ref
9. browser_click_ref(ref)
10. system_wait(3000)
11. verify_video_playing()
12. 返回成功状态
```

#### 成功判定

```text
1. video 元素存在
2. paused=false
3. currentTime > 0
4. 或页面明确处于视频播放页
```

#### 异常处理

| 异常 | 处理 |
|---|---|
| 搜索框找不到 | 重新 browser_snapshot 一次，仍失败则返回 ELEMENT_NOT_FOUND |
| 无搜索结果 | 返回 NO_SEARCH_RESULT |
| 视频未自动播放 | 尝试点击播放按钮一次 |
| 需要登录 | human_confirmation_required 或返回 LOGIN_REQUIRED |
| 域名跳转异常 | 返回 DOMAIN_NOT_ALLOWED |

---

### 6.2 Meeting_Join_Skill

#### 目标

打开腾讯会议客户端，输入会议码并加入会议。

#### 输入

```json
{
  "meeting_code": "1234"
}
```

#### 状态机

```text
START
  ↓
LAUNCH_TENCENT_MEETING
  ↓
WAIT_MAIN_WINDOW
  ↓
SNAPSHOT_MAIN_WINDOW
  ↓
CHECK_LOGIN_REQUIRED
  ↓
CLICK_JOIN_MEETING
  ↓
WAIT_CODE_INPUT
  ↓
TYPE_MEETING_CODE
  ↓
CLICK_JOIN_BUTTON
  ↓
WAIT_MEETING_WINDOW
  ↓
VERIFY_MEETING_ENTERED
  ↓
SUCCESS / FAILED / NEED_HUMAN
```

#### 工具调用流程

```text
1. desktop_launch_app("腾讯会议")
2. desktop_wait_for_window("腾讯会议", timeout_ms=15000)
3. desktop_snapshot(window_title="腾讯会议")
4. 如果检测到登录 / 扫码 / 手机号输入，则触发 human_confirmation_required
5. 查找“加入会议”按钮
6. desktop_click_ref(join_meeting_ref)
7. desktop_wait_for_control(name="会议号", control_type="Edit")
8. desktop_type_ref(meeting_code_input_ref, meeting_code)
9. 查找“加入”按钮
10. desktop_click_ref(join_button_ref)
11. system_wait(3000)
12. verify_meeting_entered()
13. 返回成功或失败
```

#### 成功判定

满足任一条件：

```text
1. 检测到“麦克风”控件
2. 检测到“摄像头”控件
3. 检测到“共享屏幕”控件
4. 检测到“成员”控件
5. 检测到“离开会议”控件
6. 窗口标题进入会议中状态
```

#### 异常处理

| 异常 | 处理 |
|---|---|
| 腾讯会议未安装 | 返回 APP_NOT_FOUND |
| 需要登录 | human_confirmation_required |
| 找不到加入会议按钮 | 返回 ELEMENT_NOT_FOUND，并附 desktop_snapshot |
| 会议码格式异常 | 返回 INVALID_MEETING_CODE |
| 会议不存在 | 返回 INVALID_MEETING_CODE |
| 弹窗遮挡 | desktop_close_popup 一次，然后重新 snapshot |
| UIA 无法识别控件 | 调用 desktop_print_control_identifiers 并返回给云端 |

---

### 6.3 Meeting_Create_Quick_Skill

#### 目标

打开腾讯会议客户端，快速创建一个即时会议。

#### 输入

```json
{}
```

#### 状态机

```text
START
  ↓
LAUNCH_TENCENT_MEETING
  ↓
WAIT_MAIN_WINDOW
  ↓
SNAPSHOT_MAIN_WINDOW
  ↓
CHECK_LOGIN_REQUIRED
  ↓
CLICK_QUICK_MEETING
  ↓
WAIT_MEETING_WINDOW
  ↓
VERIFY_MEETING_ENTERED
  ↓
TRY_GET_MEETING_INFO
  ↓
SUCCESS / NEED_HUMAN / FAILED
```

#### 工具调用流程

```text
1. desktop_launch_app("腾讯会议")
2. desktop_wait_for_window("腾讯会议", timeout_ms=15000)
3. desktop_snapshot(window_title="腾讯会议")
4. 如果检测到登录，则 human_confirmation_required
5. 查找“快速会议”按钮
6. desktop_click_ref(quick_meeting_ref)
7. system_wait(3000)
8. verify_meeting_entered()
9. 尝试读取会议号 / 邀请信息
10. 返回成功状态和截图
```

#### 成功判定

```text
1. 进入会议中窗口
2. 出现麦克风 / 摄像头 / 成员 / 共享屏幕 / 离开会议控件
```

#### 可选增强

```text
1. 自动打开邀请弹窗
2. 复制会议邀请信息
3. 将会议号回传手机端
```

---

### 6.4 Meeting_Schedule_Skill

#### 目标

通过腾讯会议网页版或客户端预定一个会议。

#### 输入

```json
{
  "subject": "周会",
  "start_time": "2026-06-09 10:00",
  "end_time": "2026-06-09 11:00"
}
```

#### MVP 优先级

低于：

```text
1. Movie_Play_Skill
2. Meeting_Join_Skill
3. Meeting_Create_Quick_Skill
```

#### 处理原则

```text
如果网页版需要登录，必须 human_confirmation_required。
Skill 不自动输入密码。
```

---

## 7. Tool 层规范

Tool 是最小粒度原子能力。

Tool 不知道业务目标，只执行明确动作。

所有 Tool 返回统一结构：

```python
class ToolResult:
    status: str          # success | failed | timeout | error
    message: str         # 可直接展示给手机端
    data: dict           # 工具特有数据
    observation: dict    # minimal / light / full
    error: dict | None   # 结构化错误
    duration_ms: int
```

---

## 8. Browser Tool 规范

### 8.1 技术栈

```text
Playwright + Chromium + CDP
```

### 8.2 定位优先级

```text
第一优先级：browser_snapshot 返回的 ref
第二优先级：可见文本 / ARIA label
第三优先级：CSS selector，且仅作为内部兜底
第四优先级：坐标点击，仅限调试和最后兜底
```

### 8.3 强制要求

```text
1. 主流程禁止直接使用 XPath 作为主要交互方式
2. 主流程禁止硬编码坐标
3. 点击和输入必须优先使用 ref
4. 每次页面关键变化后必须重新 browser_snapshot
5. verify_video_playing 必须基于 DOM video 状态，而不是只看截图
```

### 8.4 Browser Tools 列表

| 工具名 | 参数 | 说明 |
|---|---|---|
| `browser_open` | `url` | 打开受控 Chrome 并访问白名单 URL |
| `browser_snapshot` | 无 | 获取 Accessibility Tree，返回 ref、role、name、visible、disabled |
| `browser_click_ref` | `ref` | 点击 ref 对应元素 |
| `browser_type_ref` | `ref, text, clear` | 输入文本 |
| `browser_press_key` | `key` | 发送键盘按键 |
| `browser_scroll` | `direction, amount` | 滚动页面 |
| `browser_get_text_ref` | `ref` | 获取元素文本 |
| `browser_wait_for_url` | `pattern, timeout_ms` | 等待 URL 匹配 |
| `verify_video_playing` | 无 | 检测 video.paused 和 currentTime |
| `browser_click_text` | `text, exact, fallback` | 按可见文本点击，仅允许 ref 失败后的受控兜底 |
| `browser_type_text` | `label_text, input_text, clear, fallback` | 按标签文本定位输入框并输入，仅允许 ref 失败后的受控兜底 |

### 8.5 Browser 文本降级工具限制（V1.2.1 补充）

浏览器主流程仍必须优先使用 `browser_snapshot` 返回的 `ref`。文本降级工具只用于动态页面 ref 失效、元素重新渲染或 snapshot 中 ref 不稳定的情况。

```text
使用条件：
1. 已执行过 browser_snapshot。
2. browser_click_ref 或 browser_type_ref 明确失败。
3. 当前域名仍在 allowed_domains 白名单内。
4. Skill 或云端指令显式传入 fallback=true。
5. 降级点击/输入后必须重新 browser_snapshot。

禁止：
1. 禁止把文本降级作为主流程默认方案。
2. 禁止用文本降级点击未知广告、支付、登录密码、发送消息等敏感控件。
3. 禁止在非白名单域名使用文本降级。
4. 禁止文本降级失败后继续坐标点击，除非进入人工确认或调试模式。
```

示例：

```json
{
  "type": "tool_call",
  "task_id": "task-001",
  "call_id": "call-009",
  "tool_name": "browser_click_text",
  "params": {
    "text": "搜索",
    "exact": false,
    "fallback": true
  },
  "observation_level": "light",
  "timeout_ms": 5000
}
```

### 8.6 browser_snapshot 返回示例

```json
{
  "status": "success",
  "message": "页面快照已获取，共 42 个可交互元素",
  "data": {
    "page_url": "https://search.bilibili.com/all?keyword=热门电影预告片",
    "page_title": "热门电影预告片 - 搜索结果",
    "elements": [
      {
        "ref": "b1",
        "role": "searchbox",
        "name": "搜索",
        "visible": true,
        "disabled": false
      },
      {
        "ref": "b2",
        "role": "button",
        "name": "搜索",
        "visible": true,
        "disabled": false
      },
      {
        "ref": "b3",
        "role": "link",
        "name": "热门电影预告片合集",
        "visible": true,
        "disabled": false,
        "bounding_box": {
          "x": 120,
          "y": 320,
          "w": 320,
          "h": 180
        }
      }
    ]
  }
}
```

---

## 9. Desktop Tool 规范

### 9.1 技术栈

```text
UIAutomation + pywinauto
```

### 9.2 定位优先级

```text
第一优先级：automation_id
第二优先级：name + control_type
第三优先级：模糊文本匹配
第四优先级：坐标点击兜底
```

### 9.3 强制要求

```text
1. 默认使用 backend="uia"
2. UIA 无法识别时，可回退 backend="win32"
3. 必须实现 desktop_print_control_identifiers 调试工具
4. 腾讯会议相关操作必须先 desktop_snapshot
5. 桌面点击必须优先使用 ref
6. 坐标点击必须显式标记 fallback=true
7. Agent 必须在 desktop_snapshot 时生成并缓存 ref → UIA 控件对象 / 控件路径 / runtime_id 的映射
8. desktop_click_ref、desktop_type_ref、desktop_get_text_ref 必须基于 ref_map 执行
```

### 9.4 Desktop ref 生成、缓存与失效机制（V1.2.1 补充）

UIAutomation 原生不提供可直接跨步骤稳定使用的 `ref`。因此 Desktop Tool 必须在每次 `desktop_snapshot` 时生成本地 `ref_map`。

#### A. ref 生成规则

```text
1. 每次 desktop_snapshot 生成一组临时 ref：d1、d2、d3...
2. ref 必须对应一个可定位的 UIA 控件。
3. ref_map 至少保存：ref、name、control_type、auto_id、runtime_id、bounding_box、tree_path、window_handle、created_at。
4. 如果控件存在 automation_id，优先保存 automation_id。
5. 如果没有 automation_id，则保存 name + control_type + tree_path + bounding_box 作为回查依据。
```

#### B. ref 生命周期

```text
1. ref 默认只在当前 task 内有效。
2. 窗口标题变化、窗口句柄变化、重新 desktop_snapshot 后，旧 ref 默认失效。
3. desktop_click_ref 执行前必须校验 ref 是否仍在当前 ref_map 中。
4. 控件不可见、不可用、窗口句柄不一致时，必须返回 ELEMENT_NOT_INTERACTABLE 或 ELEMENT_NOT_FOUND。
5. 禁止跨任务复用 ref。
```

#### C. desktop_click_ref 执行流程

```text
1. 接收 ref。
2. 从 ref_map 查询控件记录。
3. 校验窗口仍存在并处于前台或可激活。
4. 优先通过 runtime_id / automation_id 找回 UIA 控件对象。
5. 校验 enabled=true 且 visible=true。
6. 执行 click_input 或 invoke。
7. 点击后根据 observation_level 回传截图或 UI 树。
8. 失败时返回结构化错误，不允许直接改用坐标点击。
```

#### D. ref_map 示例

```json
{
  "task_id": "task-001",
  "snapshot_id": "snap-006",
  "window_title": "腾讯会议",
  "window_handle": 123456,
  "refs": {
    "d1": {
      "name": "快速会议",
      "control_type": "Button",
      "auto_id": "quickMeetingBtn",
      "runtime_id": "42.1001.3",
      "tree_path": [0, 2, 1],
      "bounding_box": {"x": 240, "y": 180, "w": 120, "h": 48},
      "enabled": true,
      "visible": true
    }
  }
}
```

### 9.5 Desktop Tools 列表

| 工具名 | 参数 | 说明 |
|---|---|---|
| `desktop_launch_app` | `app_name` | 启动或激活白名单应用 |
| `desktop_list_windows` | 无 | 返回可见窗口列表 |
| `desktop_wait_for_window` | `title, timeout_ms` | 等待窗口出现 |
| `desktop_snapshot` | `window_title` | 获取窗口 UIA 控件树 |
| `desktop_print_control_identifiers` | `window_title, depth` | 打印控件树文本，调试必备 |
| `desktop_find_control` | `name, control_type, auto_id` | 查找控件并返回 ref |
| `desktop_click_ref` | `ref` | 点击控件 |
| `desktop_type_ref` | `ref, text, clear` | 输入文本 |
| `desktop_get_text_ref` | `ref` | 获取文本 |
| `desktop_wait_for_control` | `name, control_type, auto_id, timeout_ms` | 等待控件出现 |
| `desktop_close_popup` | `popup_title` | 尝试关闭前景弹窗 |
| `desktop_activate_window` | `title` | 激活指定窗口 |
| `verify_meeting_entered` | 无 | 验证是否进入腾讯会议会议中状态 |

### 9.5.1 desktop_find_control 使用边界（V1.2.2 补充）

`desktop_find_control` 仅用于云端 ReAct 模式下的单步控件探测，不作为 Skill 内部主流程工具。

使用规则：

```text
1. Skill 内部禁止调用 desktop_find_control。
2. Skill 必须先调用 desktop_snapshot，并基于 snapshot 返回的 controls/ref_map 选择 ref。
3. desktop_find_control 只允许云端通过 tool_call 显式调用，用于异常恢复、调试探测或临时确认控件是否存在。
4. desktop_find_control 返回的 ref 仍必须写入当前 task 的 ref_map，并遵守 ref 生命周期规则。
5. 如果已经有可用的 desktop_snapshot 结果，优先从 snapshot 的 controls 中查找，不重复调用 desktop_find_control。
```

推荐使用场景：

```text
1. 云端收到 ELEMENT_NOT_FOUND 后，想单独探测某个 name/control_type 是否存在。
2. 调试腾讯会议版本差异时，临时查询“加入会议”“快速会议”等控件。
3. 云端 ReAct 模式下做一次轻量验证，而不是拉取 full snapshot。
```

禁止使用场景：

```text
1. Meeting_Join_Skill 内部直接 find_control("加入会议")。
2. Meeting_Create_Quick_Skill 内部直接 find_control("快速会议")。
3. 用 find_control 替代 snapshot + ref_map。
4. find_control 失败后直接坐标点击。
```

Codex 实现要求：

```text
1. Skill 代码中不得 import 或调用 desktop_find_control。
2. desktop_find_control 只能暴露在 Tool Router 的 tool_call 分支中。
3. 单元测试必须覆盖：Skill 内部无 desktop_find_control 调用。
4. 代码注释中必须标明：desktop_find_control is cloud probing only, not skill flow API。
```

### 9.6 desktop_snapshot 返回示例

```json
{
  "status": "success",
  "message": "已获取腾讯会议窗口控件树",
  "data": {
    "window_title": "腾讯会议",
    "controls": [
      {
        "ref": "d1",
        "name": "快速会议",
        "control_type": "Button",
        "auto_id": "quickMeetingBtn",
        "enabled": true,
        "visible": true
      },
      {
        "ref": "d2",
        "name": "加入会议",
        "control_type": "Button",
        "auto_id": "joinMeetingBtn",
        "enabled": true,
        "visible": true
      },
      {
        "ref": "d3",
        "name": "会议号",
        "control_type": "Edit",
        "auto_id": "meetingCodeEdit",
        "enabled": true,
        "visible": true,
        "value": ""
      }
    ]
  }
}
```

---

## 10. System Tool 规范

| 工具名 | 参数 | 说明 |
|---|---|---|
| `system_screenshot` | `region` | 截取全屏或活动窗口 |
| `system_get_clipboard` | 无 | 获取剪贴板文本 |
| `system_set_clipboard` | `text` | 设置剪贴板文本 |
| `system_get_info` | 无 | 获取 CPU、内存、网络状态 |
| `system_wait` | `duration_ms` | 等待指定时间 |
| `system_get_active_window` | 无 | 获取当前活动窗口 |
| `system_compress_image` | `image, max_size_kb` | 压缩截图 |

### 10.1 MVP 禁止实现

```text
shell_exec
file_delete
registry_edit
system_setting_modify
password_autofill
payment_submit
```

---

## 11. Observation 观察协议

### 11.1 观察分级

| 等级 | 内容 | 用途 |
|---|---|---|
| `minimal` | 只返回工具执行结果 | 高频低风险操作 |
| `light` | 工具结果 + 活动窗口 + 截图缩略图 | 默认步骤反馈 |
| `full` | 工具结果 + 活动窗口 + 截图 + UI 树 + 焦点元素 | 关键判断、异常排查、云端 ReAct 决策 |

### 11.2 默认规则

```text
1. 普通点击 / 输入：light
2. snapshot 工具：full
3. verify 工具：full
4. 失败结果：full
5. system_wait：minimal
6. browser_scroll：minimal 或 light
```

### 11.3 Observation 结构

```json
{
  "level": "full",
  "screenshot_thumbnail": "data:image/webp;base64,...",
  "screenshot_full": "data:image/webp;base64,...",
  "active_window_title": "腾讯会议",
  "active_window_handle": 123456,
  "browser_context": {
    "current_url": "https://search.bilibili.com/all?keyword=...",
    "page_title": "搜索结果",
    "viewport_size": [1280, 720]
  },
  "ui_tree": {
    "type": "desktop_uia",
    "window": "腾讯会议",
    "children": [
      {
        "ref": "d1",
        "name": "加入会议",
        "control_type": "Button",
        "auto_id": "joinMeetingBtn",
        "enabled": true,
        "visible": true
      }
    ]
  },
  "focused_element": {
    "ref": "d1",
    "name": "加入会议",
    "control_type": "Button"
  },
  "timestamp": 1717891234567
}
```

### 11.4 性能要求

```text
1. screenshot_thumbnail 最大宽度 640px
2. screenshot_full 默认不超过 500KB
3. ui_tree 默认只返回可见控件前 80 个
4. full observation 只在关键步骤或异常时使用
```

---

## 12. 通信协议

Agent 与云端通过 WebSocket 长连接通信。

### 12.1 Agent 注册

Agent → 云端：

```json
{
  "type": "register",
  "agent_id": "win-agent-001",
  "hostname": "DESKTOP-ABC123",
  "os_version": "Windows 11",
  "agent_version": "1.2.0",
  "capabilities": {
    "skills": [
      "Movie_Play_Skill",
      "Meeting_Join_Skill",
      "Meeting_Create_Quick_Skill",
      "Meeting_Schedule_Skill"
    ],
    "tools": [
      "browser_open",
      "browser_snapshot",
      "browser_click_ref",
      "browser_type_ref",
      "browser_press_key",
      "verify_video_playing",
      "desktop_launch_app",
      "desktop_snapshot",
      "desktop_print_control_identifiers",
      "desktop_find_control",
      "desktop_click_ref",
      "desktop_type_ref",
      "desktop_wait_for_window",
      "desktop_wait_for_control",
      "verify_meeting_entered",
      "system_screenshot",
      "system_wait"
    ],
    "max_steps_per_task": 20
  }
}
```

### 12.2 心跳

Agent → 云端：

```json
{
  "type": "heartbeat",
  "agent_id": "win-agent-001",
  "status": "idle",
  "active_window_title": "腾讯会议",
  "current_task_id": null,
  "timestamp": 1717891200
}
```

### 12.3 skill_call

云端 → Agent：

```json
{
  "type": "skill_call",
  "task_id": "task-001",
  "skill_name": "Meeting_Join_Skill",
  "params": {
    "meeting_code": "1234"
  },
  "observation_level": "light",
  "timeout_ms": 60000,
  "max_steps": 10
}
```

### 12.4 tool_call

云端 → Agent：

```json
{
  "type": "tool_call",
  "task_id": "task-001",
  "call_id": "call-001",
  "tool_name": "desktop_snapshot",
  "params": {
    "window_title": "腾讯会议"
  },
  "observation_level": "full",
  "timeout_ms": 15000
}
```

### 12.5 tool_result

Agent → 云端：

```json
{
  "type": "tool_result",
  "task_id": "task-001",
  "call_id": "call-001",
  "tool_name": "desktop_snapshot",
  "status": "success",
  "message": "已获取腾讯会议窗口控件树",
  "data": {
    "controls_count": 23
  },
  "observation": {
    "level": "full",
    "active_window_title": "腾讯会议",
    "ui_tree": {}
  },
  "error": null,
  "duration_ms": 318
}
```

### 12.6 step_update

Agent → 云端：

```json
{
  "type": "step_update",
  "task_id": "task-001",
  "skill_name": "Meeting_Join_Skill",
  "step_index": 4,
  "step_name": "输入会议码",
  "status": "done",
  "message": "已输入会议码 1234",
  "screenshot_thumbnail": "data:image/webp;base64,...",
  "progress": {
    "current_step": 4,
    "estimated_total_steps": 8,
    "percentage": 50
  },
  "timestamp": 1717891234567
}
```

### 12.7 task_complete

Agent → 云端：

```json
{
  "type": "task_complete",
  "task_id": "task-001",
  "skill_name": "Meeting_Join_Skill",
  "status": "success",
  "message": "已成功加入腾讯会议",
  "final_observation": {
    "screenshot_thumbnail": "data:image/webp;base64,...",
    "active_window_title": "腾讯会议"
  },
  "total_steps": 7,
  "total_duration_ms": 8200
}
```

### 12.8 task_failed

Agent → 云端：

```json
{
  "type": "task_failed",
  "task_id": "task-001",
  "skill_name": "Meeting_Join_Skill",
  "status": "failed",
  "message": "未能加入腾讯会议：会议码无效或会议不存在",
  "error": {
    "code": "INVALID_MEETING_CODE",
    "detail": "腾讯会议客户端提示会议不存在",
    "suggestion": "请让用户重新输入会议码"
  },
  "final_observation": {
    "level": "full",
    "screenshot_full": "data:image/webp;base64,...",
    "active_window_title": "腾讯会议"
  }
}
```

### 12.9 human_confirmation_required

Agent → 云端：

```json
{
  "type": "human_confirmation_required",
  "task_id": "task-001",
  "reason": "检测到腾讯会议登录窗口，需要用户扫码或手动登录",
  "severity": "blocking",
  "message": "请在电脑端完成登录，完成后点击手机端的继续按钮",
  "observation": {
    "level": "full",
    "screenshot_full": "data:image/webp;base64,...",
    "active_window_title": "腾讯会议登录"
  },
  "options": [
    {
      "id": "continue",
      "label": "我已处理，继续执行"
    },
    {
      "id": "cancel",
      "label": "取消任务"
    }
  ],
  "timeout_ms": 300000
}
```

### 12.10 human_response

云端 → Agent：

```json
{
  "type": "human_response",
  "task_id": "task-001",
  "selected_option": "continue",
  "user_note": "已完成登录"
}
```

### 12.11 cancel_task

云端 → Agent：

```json
{
  "type": "cancel_task",
  "task_id": "task-001",
  "reason": "用户在手机端点击停止"
}
```

---

## 13. 异常处理

### 13.1 异常分层

| 等级 | 类型 | 示例 | 处理 |
|---|---|---|---|
| L1 | 瞬时错误 | 页面加载慢、控件暂不可见 | 等待后重新 snapshot |
| L2 | 环境干扰 | 弹窗、更新提示、窗口遮挡 | close_popup 一次，失败则上报 |
| L3 | 业务阻断 | 会议码无效、无搜索结果 | 返回结构化失败 |
| L4 | 需要人工 | 登录、扫码、权限授权 | human_confirmation_required |
| L5 | 系统错误 | Agent 断线、应用崩溃 | task_failed 或 connection_lost |

### 13.2 标准错误结构

```json
{
  "code": "ELEMENT_NOT_FOUND",
  "detail": "未找到名为'加入会议'的按钮",
  "suggestion": "请调用 desktop_print_control_identifiers 获取当前窗口控件树，或确认腾讯会议是否处于主界面"
}
```

### 13.3 错误码

| 错误码 | 含义 |
|---|---|
| `ELEMENT_NOT_FOUND` | 未找到元素 |
| `ELEMENT_NOT_INTERACTABLE` | 元素不可交互 |
| `TIMEOUT` | 操作超时 |
| `POPUP_DETECTED` | 检测到弹窗 |
| `LOGIN_REQUIRED` | 需要登录 |
| `APP_NOT_FOUND` | 应用未找到 |
| `APP_NOT_ALLOWED` | 应用不在白名单 |
| `DOMAIN_NOT_ALLOWED` | 域名不在白名单 |
| `INVALID_MEETING_CODE` | 会议码无效 |
| `NO_SEARCH_RESULT` | 搜索无结果 |
| `PERMISSION_DENIED` | 权限不足 |
| `CONNECTION_LOST` | 连接断开 |
| `MAX_STEPS_EXCEEDED` | 超过最大步骤数 |
| `CIRCUIT_BREAKER` | 连续失败触发熔断 |

### 13.4 重试策略

```text
1. Tool 层默认不自动重试
2. Skill 层允许确定性重试 1 次
3. 重试前必须重新 snapshot
4. 同一工具连续失败 3 次，触发熔断
5. 单任务最多 20 步，超过后强制暂停
6. 熔断后发送 circuit_breaker 事件
```

### 13.5 熔断事件

```json
{
  "type": "circuit_breaker",
  "task_id": "task-001",
  "reason": "同一任务连续 3 次工具失败",
  "last_error": {
    "code": "ELEMENT_NOT_FOUND",
    "detail": "未找到加入会议按钮"
  },
  "observation": {
    "level": "full",
    "screenshot_full": "data:image/webp;base64,..."
  }
}
```

---

## 14. 人机协同机制

### 14.1 触发条件

以下情况必须进入 human_confirmation_required：

```text
1. 登录 / 扫码
2. UAC / 系统权限确认
3. 应用更新弹窗无法自动关闭
4. 自动化无法确认下一步是否安全
5. 会议创建前出现麦克风 / 摄像头权限弹窗
6. 需要用户确认是否继续
```

### 14.2 手机端展示

手机端收到后展示：

```text
- 当前电脑截图
- 原因说明
- 建议操作
- 按钮：我已处理，继续执行
- 按钮：取消任务
```

### 14.3 Agent 等待逻辑

```text
1. Agent 暂停当前 Skill
2. 等待 human_response
3. 用户选择 continue 后，重新 observation
4. 从暂停步骤继续执行
5. 用户选择 cancel 后，任务结束
```

### 14.4 Skill 暂停与恢复机制（V1.2.1 补充）

当 Skill 触发 `human_confirmation_required` 时，不能简单失败，也不能从头重跑。Agent 必须保存可恢复上下文。

#### A. pause_context

```json
{
  "task_id": "task-001",
  "skill_name": "Meeting_Join_Skill",
  "pause_reason": "LOGIN_REQUIRED",
  "resume_point": "AFTER_LOGIN_CHECK",
  "previous_safe_checkpoint": "SNAPSHOT_MAIN_WINDOW",
  "current_step_index": 4,
  "params": {
    "meeting_code": "1234"
  },
  "snapshot_id": "snap-004",
  "created_at": 1717891234567
}
```

#### B. resume_point 设计原则

```text
1. 每个 Skill 必须定义可恢复步骤。
2. resume_point 必须落在安全检查点之后，而不是任意代码行。
3. 用户点击继续后，Agent 必须先重新 observation。
4. 如果当前界面符合 resume_point 前置条件，则从 resume_point 继续。
5. 如果不符合，则回退到 previous_safe_checkpoint。
6. 如果回退仍失败，则返回 task_failed，并附 full observation。
```

#### C. Meeting_Join_Skill 推荐恢复点

| resume_point | 触发场景 | 恢复动作 |
|---|---|---|
| `AFTER_LOGIN_CHECK` | 用户完成登录 / 扫码 | 重新 snapshot 主界面，查找“加入会议” |
| `AFTER_CLICK_JOIN_MEETING` | 弹窗关闭后继续 | 等待会议号输入框 |
| `AFTER_TYPE_MEETING_CODE` | 输入会议号后按钮未响应 | 重新查找“加入”按钮并点击 |
| `AFTER_PERMISSION_CONFIRM` | 用户处理麦克风/摄像头权限 | 重新 verify_meeting_entered |

#### D. 恢复失败处理

```text
1. resume_point 恢复失败 1 次后，回退到 previous_safe_checkpoint。
2. previous_safe_checkpoint 仍失败，返回 ELEMENT_NOT_FOUND / TIMEOUT / LOGIN_REQUIRED。
3. 禁止在恢复失败后无限循环。
4. 恢复过程必须继续上报 step_update，手机端文案应体现“正在继续执行”。
```

---

## 15. 安全策略

### 15.1 域名白名单

```yaml
allowed_domains:
  - bilibili.com
  - www.bilibili.com
  - search.bilibili.com
  - meeting.tencent.com
  - voovmeeting.com
```

### 15.2 应用白名单

```yaml
allowed_apps:
  - 腾讯会议
  - WeMeet
  - Chrome
```

### 15.3 禁止操作

```text
1. 删除文件
2. 修改系统设置
3. 修改注册表
4. 执行任意 shell 命令
5. 自动输入密码
6. 自动支付
7. 自动发送邮件或消息
8. 访问银行、支付、隐私类页面
9. 绕过登录或权限
```

### 15.4 截图隐私

```text
1. 默认只上传缩略图
2. full screenshot 只在 full observation 或异常时上传
3. 全量截图最多保留 24 小时
4. Agent 本地不保存用户账号密码
5. 剪贴板读取必须由白名单 Skill 显式调用
```

---

## 16. 运营埋点

### 16.1 Agent 必须上报的事件

| 事件 | 说明 |
|---|---|
| `agent_registered` | Agent 注册 |
| `agent_heartbeat` | 心跳 |
| `skill_started` | Skill 开始 |
| `skill_step_started` | Skill 步骤开始 |
| `tool_executed` | 工具执行 |
| `step_update` | 步骤更新 |
| `human_confirmation_required` | 请求人工确认 |
| `human_responded` | 用户响应 |
| `task_completed` | 任务完成 |
| `task_failed` | 任务失败 |
| `task_cancelled` | 用户取消 |
| `security_blocked` | 安全拦截 |
| `circuit_breaker` | 熔断 |

### 16.2 tool_executed 事件

```json
{
  "event": "tool_executed",
  "task_id": "task-001",
  "agent_id": "win-agent-001",
  "skill_name": "Meeting_Join_Skill",
  "step_index": 4,
  "tool_name": "desktop_type_ref",
  "status": "success",
  "duration_ms": 280,
  "retry_count": 0,
  "error_code": null,
  "timestamp": 1717891234567
}
```

### 16.3 MVP 看板指标

```text
1. 总任务数
2. 任务成功率
3. 分场景成功率
4. 平均任务耗时
5. 平均执行步数
6. 人工介入率
7. 失败原因 TOP5
8. Agent 在线率
9. 单工具成功率
10. 用户取消率
```

---

## 17. 手机端反馈规范

### 17.1 手机端必须支持

```text
1. 主输入框
2. 语音输入
3. 输入法文本输入
4. 多轮对话
5. Windows 截图查看
6. 步骤时间线
7. 异常卡片
8. 人工确认按钮
9. 停止任务按钮
```

### 17.2 状态映射

| Agent 状态 | 手机端文案 |
|---|---|
| `running` | 正在执行：{message} |
| `done` | 已完成：{message} |
| `warning` | 需要注意：{message} |
| `failed` | 遇到问题：{message} |
| `need_human` | 需要你处理：{message} |
| `cancelled` | 任务已停止 |
| `success` | 任务完成 |

---

## 18. 推荐目录结构

```text
lebo-claw/
├── AGENTS.md
├── README.md
├── backend/
│   ├── app.py
│   ├── gateway.py
│   ├── session_manager.py
│   ├── planner.py
│   ├── react_orchestrator.py
│   ├── task_store.py
│   ├── event_store.py
│   └── dashboard.py
├── agent/
│   ├── agent.py
│   ├── config.py
│   ├── core.py
│   ├── websocket_client.py
│   ├── command_router.py
│   ├── observation.py
│   ├── skill_executor.py
│   ├── tool_router.py
│   ├── event_reporter.py
│   ├── circuit_breaker.py
│   ├── tools/
│   │   ├── browser_tools.py
│   │   ├── desktop_tools.py
│   │   └── system_tools.py
│   └── skills/
│       ├── movie_play.py
│       ├── movie_play.md
│       ├── meeting_join.py
│       ├── meeting_join.md
│       ├── meeting_create_quick.py
│       ├── meeting_create_quick.md
│       ├── meeting_schedule.py
│       └── meeting_schedule.md
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── style.css
├── test_scripts/
│   ├── movie_play.json
│   ├── meeting_join.json
│   └── meeting_create_quick.json
└── logs/
```

---

## 19. 开发与调试

### 19.1 环境依赖

```bash
pip install fastapi uvicorn websockets playwright uiautomation pywinauto pillow
playwright install chromium
```

### 19.2 启动后端

```bash
cd backend
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

### 19.3 启动 Windows Agent

```bash
cd agent
python agent.py --gateway ws://127.0.0.1:8000/ws/agent --headed --log-level DEBUG
```

### 19.4 本地脚本调试

```bash
cd agent
python agent.py --local --script ../test_scripts/meeting_join.json --headed --log-level DEBUG
```

### 19.5 Agent 本地调试接口

```text
http://localhost:18790/debug/snapshot
http://localhost:18790/debug/ui_tree
http://localhost:18790/debug/windows
http://localhost:18790/debug/screenshot
```

---

## 20. Codex 实现顺序

### Phase 1：通信闭环

```text
1. FastAPI 后端
2. 手机网页端基础输入框
3. Agent WebSocket 连接
4. 注册、心跳、重连
5. task_created / step_update 推送
```

### Phase 2：观察与截图

```text
1. system_screenshot
2. screenshot_thumbnail
3. observation minimal / light / full
4. 手机端展示 Windows 截图
```

### Phase 3：Browser Tools

```text
1. browser_open
2. browser_snapshot
3. browser_click_ref
4. browser_type_ref
5. browser_press_key
6. verify_video_playing
```

### Phase 4：Movie_Play_Skill

```text
1. 打开 B 站
2. 搜索关键词
3. 点击第一个视频
4. 验证播放
5. 手机端显示完成
```

### Phase 5：Desktop Tools

```text
1. desktop_launch_app
2. desktop_wait_for_window
3. desktop_snapshot
4. desktop_print_control_identifiers
5. desktop_click_ref
6. desktop_type_ref
7. verify_meeting_entered
```

### Phase 6：Meeting Skills

```text
1. Meeting_Join_Skill
2. Meeting_Create_Quick_Skill
3. meeting_code 真实参数校验与日志脱敏
4. URL Scheme fail-fast
5. 登录 / 弹窗 / CEF-like surface 人工确认
6. human_confirmation continue/cancel 闭环
7. 失败原因、resume_point、截图回传
```

### Phase 7：半自主 Planner

```text
1. 云端 Planner 层
2. 多轮上下文理解
3. 基于 Observation 选择下一步
4. 失败策略选择
5. 用户修正指令处理
6. 任务状态解释
7. 运营看板：任务列表、Agent 在线状态、成功率、失败原因 TOP5、平均耗时
```

### Phase 8 / V3：多模态自主 Computer Agent

```text
1. 截图理解
2. 控件树与视觉信息融合
3. 候选动作生成
4. 动作后验证
5. 高风险动作人工确认
6. 跨应用任务编排
```

---

## 21. MVP 验收标准

### 21.1 电影播放

输入：

```text
搜索一部热门电影并播放相关视频
```

必须做到：

```text
1. Windows 打开浏览器
2. 进入 B 站
3. 搜索电影相关视频
4. 点击第一个视频
5. 视频开始播放
6. 手机端展示步骤和截图
7. 手机端提示播放成功
```

### 21.2 加入腾讯会议

输入：

```text
加入腾讯会议，会议码1234
```

必须做到：

```text
1. Windows 打开腾讯会议
2. 点击加入会议
3. 输入会议码
4. 点击加入
5. 成功进入会议或给出明确失败原因
6. 手机端实时展示每一步
```

### 21.3 创建腾讯会议

输入：

```text
创建一个腾讯会议
```

必须做到：

```text
1. Windows 打开腾讯会议
2. 点击快速会议
3. 成功进入会议
4. 手机端显示创建成功
5. 返回会议窗口截图
```

### 21.4 异常验收

必须支持：

```text
1. 腾讯会议未登录 → 手机端请求用户处理
2. 腾讯会议未安装 → 明确提示
3. 会议码无效 → 明确提示
4. 页面加载失败 → 重试一次
5. 用户点击停止 → Agent 停止执行
6. 连续失败 3 次 → 熔断暂停，并进入 WAITING_HUMAN_CONFIRMATION
```

---

## 22. 后续演进

### V1.3

```text
1. Phase 6 Meeting Skill 稳定性增强
2. human_confirmation resume_point 细化
3. 腾讯会议控件适配增强
4. 自动复制会议信息
5. 运营看板基础指标
```

### V2.0

```text
1. Agent 标准化为 MCP Server
2. 云端支持多 Agent 管理
3. Skill 插件化
4. 云端半自主 Planner
5. 多轮上下文与失败策略编排
6. 企业级审计
```

### V3.0

```text
1. 多模态自主 Computer Agent
2. 通用电脑自动化
3. 多模态实时观察
4. 云端复杂任务规划
5. 动作验证与高风险人工确认
6. 多应用协同执行
```

---

## 23. 最终判断

当前版本必须坚持：

```text
大脑在云端
Agent 在本地
Skill 是确定性状态机
Tool 是原子能力
观察必须结构化
反馈必须实时
异常必须可恢复
安全必须有边界
```

这才是 LEBO CLAW / 龙虾脑 MVP 真正可落地的技术路线。


---

## 24. V1.2.2 Codex 歧义消除补丁

本补丁只解决两个工程实现歧义，不改变 LEBO CLAW / 龙虾脑的总体技术路线。

### 24.1 desktop_find_control 边界

```text
结论：保留 desktop_find_control，但只作为云端 ReAct 单步探测工具。

Skill 内部禁止使用 desktop_find_control。
Skill 内部只能使用 desktop_snapshot 返回的 controls/ref_map，并通过 desktop_click_ref、desktop_type_ref、desktop_get_text_ref 执行。
```

### 24.2 circuit_breaker 状态映射

```text
结论：circuit_breaker 是硬熔断事件，不进入普通 RECOVERY_PLANNING。

云端收到 circuit_breaker 后，状态必须流转为：
WAITING_AGENT_RESULT → CIRCUIT_BREAK_DETECTED → WAITING_HUMAN_CONFIRMATION

用户继续后：RESUMING。
用户取消后：CANCELLED。
用户超时后：FAILED。
```

### 24.3 给 Codex 的最终约束

```text
1. 生成 Skill 代码时，不得调用 desktop_find_control。
2. 生成云端状态机代码时，必须显式实现 CIRCUIT_BREAK_DETECTED。
3. 生成异常恢复代码时，circuit_breaker 不得进入 LLM ReAct 重试。
4. 生成测试用例时，必须覆盖：
   - Skill 内部没有 desktop_find_control
   - circuit_breaker 直接进入 WAITING_HUMAN_CONFIRMATION
   - 用户 continue 后走 human_response + resume_point
   - 用户 cancel 后进入 CANCELLED
   - 用户 timeout 后进入 FAILED
```
