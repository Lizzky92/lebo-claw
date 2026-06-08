# PHASE4_TASK.md — LEBO CLAW / 龙虾脑 Windows Agent MVP

## Phase 4：Movie_Play_Skill / 搜索热门电影并播放相关视频

版本：V1.4 交付验收与文档一致性终版
最后更新：2026-06-09
适用项目：LEBO CLAW / 龙虾脑跨屏助手
适用阶段：Phase 4
前置阶段：Phase 1、Phase 2、Phase 3 已完成
上游规范：AGENTS.md、PHASE1_TASK.md、PHASE2_TASK.md、PHASE3_TASK.md

---

## 0. V1.4 更新说明

V1.4 是在 `PHASE4_TASK_V1.3.md` 基础上的交付验收与文档一致性终版。

本次补丁不改变 Phase 4 的阶段边界，不提前实现 Phase 5 / Phase 6。
V1.4 只修正 V1.3 评审后剩余的 4 类问题：

1. 在 §23 新增播放验证专项验收（12 条），补全 iframe、autoplay、
   muted fallback、ToolResult status、timeout_ms 验收覆盖。
2. 同步 §23.4 异常闭环验收，覆盖 VIDEO_PLAY_FAILED 的 5 个子码
   及各自重试策略。
3. 清理 §10 重试策略表最后一行，统一使用内部错误码，
   现象描述移入 detail。
4. 修正 §5 目录结构文件名引用，删除补丁中的元指令，
   新增补丁 #35 防止错误场景字段混用。

```

V1.4 仍然坚持：

```text
Phase 4 只做 Movie_Play_Skill。
Phase 4 继续使用 Phase 3 Browser Tools / ref_map 主链路。
Phase 4 不做 Desktop Tools。
Phase 4 不做 UIAutomation。
Phase 4 不做腾讯会议加入或创建。
Phase 4 不引入 LLM。
Phase 4 不引入开放式 ReAct。
```

---

## 1. 阶段定位

Phase 4 是 LEBO CLAW / 龙虾脑 MVP 的第一个真实业务 Skill 阶段。

前置 Phase 3 已完成 Browser Tools 基建：

```text
1. BrowserSession 管理
2. browser_open
3. browser_snapshot
4. browser_click_ref
5. browser_type_ref
6. browser_press_key
7. browser_verify 基础验证
8. ref_map 生成、缓存、过期校验
9. URL 白名单校验
10. BrowserOpenSkill
11. BrowserSmokeTestSkill
```

Phase 4 在此基础上只实现：

```text
Movie_Play_Skill
```

用户在手机网页端输入：

```text
搜索一部热门电影并播放相关视频
```

系统应驱动 Windows Agent 打开 B 站，搜索热门电影相关视频，点击第一个相关视频，并尝试完成播放验证，最终把执行状态、关键步骤、播放结果、异常提示和必要的人工确认请求实时展示到手机端。

---

## 2. Phase 4 核心目标

Phase 4 的目标是：

```text
基于 Phase 3 已完成的 Browser Tools，完成“搜索热门电影并播放相关视频”的端到端业务闭环。
```

必须实现：

```text
1. 后端规则分发识别电影播放类指令
2. 新增 MoviePlaySkill / Movie_Play_Skill
3. 打开 B 站首页
4. 获取 browser_snapshot
5. 识别搜索框 ref
6. 输入搜索关键词
7. 触发搜索
8. 等待搜索结果页
9. 获取搜索结果页 snapshot
10. 选择第一个可点击的视频结果 ref
11. 点击视频结果
12. 等待视频详情页加载
13. 尝试触发播放
14. 验证视频播放状态
15. 必要时进入 human_confirmation_required
16. 必要时触发 circuit_breaker
17. 将 final_observation 回传手机端
```

Phase 4 完成后，MVP 的第一个真实场景应可演示。

---

## 3. 绝对红线

违反以下规则将导致后续重构。

### 3.1 不破坏 Phase 1 / Phase 2 / Phase 3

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
11. Agent 心跳
12. Agent 断线重连
13. Mobile 实时展示
14. final_observation 标准外壳
15. EventReporter 负责 total_duration_ms 计算
16. Phase 3 已验证通过的 browser_snapshot / ref_map 主链路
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

Phase 4 的 Movie_Play_Skill 是确定性状态机，不是开放式 Agent。

### 3.3 禁止越界到 Phase 5 / Phase 6

Phase 4 只做浏览器内电影视频播放场景。

严禁提前实现：

```text
1. Desktop Tools
2. UIAutomation
3. pywinauto
4. desktop_snapshot
5. desktop_click_ref
6. desktop_type_ref
7. 腾讯会议加入
8. 腾讯会议创建
9. 会议码输入
10. 真实桌面应用控件控制
```

腾讯会议能力属于 Phase 5 / Phase 6。

### 3.4 禁止坐标主流程

```text
1. 主流程必须使用 browser_snapshot → ref_map → browser_click_ref / browser_type_ref。
2. 禁止固定坐标点击作为主流程。
3. 禁止截图识别作为主流程。
4. 禁止绝对 XPath 作为首选定位方式。
5. 禁止直接绕过 ref_map 操作页面。
```

### 3.5 文本降级工具边界

AGENTS.md 中提到的 `browser_click_text / browser_type_text` 属于 ref 失败后的受控文本兜底能力。

Phase 4 如需实现文本降级，统一命名为：

```text
browser_click_text_fallback
browser_type_text_fallback
```

代码注释中必须说明：

```text
这两个 fallback 工具对应 AGENTS.md 中 browser_click_text / browser_type_text 的受控实现，
仅用于 ref 主链路失败后的白名单域名内兜底，不是默认主流程。
```

必须满足：

```text
1. 只能在 ref 定位失败后使用。
2. 必须记录 fallback_reason。
3. 必须受 URL 白名单限制。
4. 不得作为默认主流程。
5. 不得跳过 browser_snapshot。
6. 不得用于密码、登录、支付、评论、弹幕、私信等敏感输入。
7. 不得为了绕过 ref 不可交互而使用固定坐标点击。
```

### 3.6 禁止账号登录与敏感操作

Phase 4 不处理账号登录。

```text
1. 不自动登录 B 站。
2. 不输入账号、手机号、邮箱、密码、验证码。
3. 不点赞。
4. 不投币。
5. 不收藏。
6. 不关注。
7. 不发评论。
8. 不发弹幕。
9. 不打开支付页面。
10. 不下载视频。
```

如页面出现登录弹窗：

```text
1. 可尝试关闭一次。
2. 关闭失败必须进入 human_confirmation_required 或失败。
3. 禁止自动填写任何登录信息。
```

---

## 4. Phase 4 与目标场景的关系

LEBO CLAW / 龙虾脑最终 MVP 要覆盖：

```text
1. 搜索一部热门电影并播放相关视频
2. 加入腾讯会议，会议码 1234
3. 创建一个腾讯会议
```

Phase 4 只实现第 1 个场景。

| 用户输入 | Phase 4 行为 |
|---|---|
| 搜索一部热门电影并播放相关视频 | 执行 Movie_Play_Skill |
| 帮我播放热门电影预告片 | 执行 Movie_Play_Skill |
| 打开 B 站搜索热门电影 | 可执行 Movie_Play_Skill 或 BrowserSmokeTestSkill，优先 Movie_Play_Skill |
| 加入腾讯会议，会议码1234 | 仍返回 UnsupportedTargetSkill，提示 Phase 5/6 实现 |
| 创建一个腾讯会议 | 仍返回 UnsupportedTargetSkill，提示 Phase 5/6 实现 |

---

## 5. 推荐目录结构

请在 Phase 3 工程基础上增量调整为：

```text
lebo-claw/
├── AGENTS.md
├── PHASE1_TASK.md
├── PHASE2_TASK.md
├── PHASE3_TASK.md
├── PHASE4_TASK_V1.4.md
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
│   │       ├── browser_verify.py
│   │       └── browser_fallback.py          # 可选：如实现文本降级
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
│   │   └── movie_play_skill.py              # Phase 4 新增
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── style.css
├── requirements.txt
└── README.md
```

说明：

| 文件 | 职责 |
|---|---|
| `agent/skills/movie_play_skill.py` | Movie_Play_Skill 确定性状态机 |
| `agent/tools/browser/browser_verify.py` | 增加视频播放验证和 `browser_try_play_video` |
| `agent/tools/browser/browser_fallback.py` | 可选，放受控文本降级工具 |
| `agent/tools/browser/browser_security.py` | 更新 B 站域名白名单和播放校验安全限制 |
| `backend/skill_dispatcher.py` | 增加电影播放类指令路由 |
| `frontend/app.js` | 展示 Movie_Play_Skill 步骤、错误、人工确认、播放结果 |

---

## 6. 通信协议保持不变

Phase 4 必须继续沿用 Phase 1 / Phase 2 / Phase 3 的通信协议。

### 6.1 Cloud → Agent：skill_call

Phase 4 新增允许的 skill_name：

```text
Movie_Play_Skill
```

示例：

```json
{
  "type": "skill_call",
  "task_id": "task-4f9a2c1b",
  "skill_name": "Movie_Play_Skill",
  "params": {
    "keyword": "热门电影预告片",
    "site": "bilibili",
    "max_result_index": 1
  },
  "observation_level": "light",
  "timeout_ms": 90000
}
```

### 6.2 Agent → Cloud：step_update

字段名必须保持 Phase 1 / Phase 2 / Phase 3 格式，不得改为驼峰：

```json
{
  "type": "step_update",
  "task_id": "task-4f9a2c1b",
  "skill_name": "Movie_Play_Skill",
  "step_index": 1,
  "step_name": "打开 B 站",
  "status": "done",
  "message": "已打开 B 站首页",
  "screenshot_thumbnail": null,
  "progress": {
    "current_step": 1,
    "estimated_total_steps": 8,
    "percentage": 12
  },
  "timestamp": 1717891234567
}
```

### 6.3 Agent → Cloud：task_complete

`final_observation` 必须继续使用 Phase 2 标准外壳：

```json
{
  "type": "task_complete",
  "task_id": "task-4f9a2c1b",
  "skill_name": "Movie_Play_Skill",
  "status": "success",
  "message": "已搜索并播放相关视频",
  "final_observation": {
    "level": "full",
    "screenshot_thumbnail": null,
    "active_window_title": null,
    "data": {
      "site": "bilibili",
      "keyword": "热门电影预告片",
      "search_url": "https://search.bilibili.com/...",
      "video_url": "https://www.bilibili.com/video/...",
      "video_title": "...",
      "playback": {
        "has_video": true,
        "is_playing": true,
        "current_time_before": 0.2,
        "current_time_after": 2.4,
        "ready_state": 4,
        "verification_method": "currentTime_growth"
      },
      "fallbacks": []
    },
    "error": null,
    "timestamp": 1717891234567
  },
  "total_steps": 8,
  "total_duration_ms": 12000
}
```

### 6.4 total_steps 语义

```text
task_complete.total_steps = 实际发送的 step_update 数量。
```

不是逻辑阶段数，也不是工具调用次数。

---

## 7. 错误码规范：必须映射回 AGENTS.md 标准码

### 7.1 设计原则

Movie_Play_Skill 内部可以使用业务诊断码，但回传给云端的 `error.code` 必须是 AGENTS.md 异常分支决策表可以识别的标准码。

原因：

```text
云端 Exception Planner 依赖标准 error.code 做确定性恢复。
如果 Phase 4 自创 error.code，云端可能无法匹配标准恢复策略，导致无限重试或直接失败。
```

### 7.2 双层错误码方案

Skill 内部可以定义：

```python
internal_code = "SEARCH_BOX_NOT_FOUND"
```

回传云端时必须映射为：

```json
{
  "code": "ELEMENT_NOT_FOUND",
  "detail": "搜索框未找到 (internal: SEARCH_BOX_NOT_FOUND)",
  "suggestion": "重新 browser_snapshot 后重试一次；如仍失败则提示页面结构变化"
}
```

### 7.3 Phase 4 内部码 → 云端标准码映射表

| Phase 4 内部诊断码 | 回传云端标准 `error.code` | 云端预期处理 |
|---|---|---|
| `SEARCH_BOX_NOT_FOUND` | `ELEMENT_NOT_FOUND` | 重新识别页面 |
| `SEARCH_BOX_NOT_EDITABLE` | `ELEMENT_NOT_INTERACTABLE` | 等待后重新 snapshot 再重试 |
| `SEARCH_TRIGGER_FAILED` | `ELEMENT_NOT_INTERACTABLE` | 等待后重新 snapshot 再重试 |
| `VIDEO_RESULT_NOT_FOUND` | `NO_SEARCH_RESULT` | 允许云端改写搜索词一次 |
| `VIDEO_RESULT_NOT_INTERACTABLE` | `ELEMENT_NOT_INTERACTABLE` | 等待后重新 snapshot 再重试 |
| `VIDEO_PAGE_LOAD_TIMEOUT` | `TIMEOUT` | 重新 snapshot，判断是否失败 |
| `VIDEO_PLAY_BUTTON_NOT_FOUND` | `ELEMENT_NOT_FOUND` | 重新识别页面 |
| `VIDEO_PLAY_FAILED_NOT_INTERACTABLE` | `ELEMENT_NOT_INTERACTABLE` | 等待后重新 snapshot 再重试 |
| `VIDEO_PLAY_FAILED_VIDEO_NOT_FOUND` | `ELEMENT_NOT_FOUND` | 重新识别页面 |
| `VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED` | `PERMISSION_DENIED` | 进入人工确认，等待用户手动点击播放 |
| `VIDEO_PLAY_FAILED_LOGIN_REQUIRED` | `LOGIN_REQUIRED` | 进入人工确认 |
| `VIDEO_PLAY_FAILED_TIMEOUT` | `TIMEOUT` | 标准超时恢复 |
| `LOGIN_POPUP_BLOCKING` | `LOGIN_REQUIRED` | 进入人工确认 |
| `LOGIN_REQUIRED_FOR_VIDEO` | `LOGIN_REQUIRED` | 进入人工确认 |
| `PERMISSION_POPUP_BLOCKING` | `PERMISSION_DENIED` | 进入人工确认 |
| `AD_OR_POPUP_BLOCKING` | `POPUP_DETECTED` | 尝试关闭弹窗 |
| `MOVIE_SKILL_TIMEOUT` | `TIMEOUT` | 标准超时恢复 |
| `DOMAIN_REDIRECT_BLOCKED` | `DOMAIN_NOT_ALLOWED` | 安全拦截，直接失败 |
| `MAX_MOVIE_STEPS_EXCEEDED` | `MAX_STEPS_EXCEEDED` | 触发熔断并暂停 |
| `MOVIE_CIRCUIT_BREAKER` | `CIRCUIT_BREAKER` | 直接进入人工确认 |

### 7.4 错误返回结构

失败时 `final_observation.error` 必须包含标准码和内部码：

```json
{
  "code": "ELEMENT_NOT_FOUND",
  "detail": "搜索框未找到 (internal: SEARCH_BOX_NOT_FOUND)",
  "internal_code": "SEARCH_BOX_NOT_FOUND",
  "suggestion": "请检查 B 站页面是否改版，或稍后重试"
}
```

若现有 `ToolResult.error` 不支持 `internal_code` 字段，可先放入 `detail`，但推荐扩展兼容字段，不破坏旧结构。

---

## 8. 人机协同与暂停恢复

### 8.1 触发 human_confirmation_required 的场景

Movie_Play_Skill 遇到以下情况时，不得继续自动尝试输入或绕过：

```text
1. 页面出现登录弹窗，关闭失败。
2. 视频本身要求登录后播放。
3. 页面出现权限弹窗，需要用户处理。
4. 页面出现无法自动关闭的遮挡弹窗。
5. 触发 circuit_breaker 后需要用户决定是否继续。
```

### 8.2 human_confirmation_required 消息结构

Agent 应向云端上报：

```json
{
  "type": "human_confirmation_required",
  "task_id": "task-4f9a2c1b",
  "skill_name": "Movie_Play_Skill",
  "reason": "LOGIN_REQUIRED",
  "message": "页面需要登录或手动关闭登录弹窗，请在电脑端处理后点击继续",
  "pause_context": {
    "resume_point": "AFTER_LOGIN_POPUP",
    "previous_safe_checkpoint": "SEARCH_RESULT_PAGE_LOADED",
    "current_url": "https://www.bilibili.com/video/...",
    "snapshot_id": "bsnap-0004",
    "last_error": {
      "code": "LOGIN_REQUIRED",
      "detail": "视频播放被登录弹窗阻挡 (internal: LOGIN_REQUIRED_FOR_VIDEO)",
      "internal_code": "LOGIN_REQUIRED_FOR_VIDEO",
      "suggestion": "请用户手动处理登录弹窗后继续"
    }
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
  "timeout_ms": 300000,
  "timestamp": 1717891234567
}
```

### 8.2.1 human_confirmation_required 默认超时（V1.2 补充）

Movie_Play_Skill 触发 `human_confirmation_required` 时，必须显式携带：

```json
{
  "timeout_ms": 300000
}
```

说明：

```text
1. 300000ms = 5 分钟。
2. 超时由云端状态机统一处理为 HUMAN_TIMEOUT。
3. Agent 端进入 WAITING_HUMAN_CONFIRMATION 后不得自行继续执行。
4. 超时后云端应进入 FAILED，并向手机端展示 last_error、resume_point、previous_safe_checkpoint。
```

### 8.3 resume_point 定义

| resume_point | 触发场景 | 恢复动作 |
|---|---|---|
| `AFTER_LOGIN_POPUP` | 用户手动处理登录弹窗 | 重新 `browser_snapshot`，检查当前页面，继续搜索或播放验证 |
| `AFTER_PERMISSION_POPUP` | 用户手动处理权限弹窗 | 重新 `browser_snapshot`，继续 `browser_try_play_video` 和 `verify_video_playing` |
| `AFTER_BLOCKING_POPUP` | 用户手动关闭遮挡弹窗 | 重新 `browser_snapshot`，回到 `previous_safe_checkpoint` 后继续 |
| `AFTER_CIRCUIT_BREAKER` | 用户确认熔断后继续 | 只能从 `previous_safe_checkpoint` 恢复，不得原地无限重试 |

### 8.4 previous_safe_checkpoint 定义

| checkpoint | 含义 |
|---|---|
| `BILIBILI_HOME_OPENED` | B 站首页已打开 |
| `HOME_SNAPSHOT_READY` | 首页 snapshot 已获取，搜索框 ref 已识别 |
| `SEARCH_SUBMITTED` | 已输入关键词并触发搜索 |
| `SEARCH_RESULT_PAGE_LOADED` | 搜索结果页已加载 |
| `VIDEO_RESULT_CLICKED` | 已点击视频结果 |
| `VIDEO_PAGE_LOADED` | 视频详情页已加载 |
| `PLAYBACK_ATTEMPTED` | 已尝试触发播放 |

### 8.5 human_response 后恢复规则

云端收到用户点击“继续执行”后，应下发：

```json
{
  "type": "human_response",
  "task_id": "task-4f9a2c1b",
  "selected_option": "continue",
  "user_note": "已处理登录弹窗",
  "resume_policy": "from_resume_point"
}
```

Agent 收到后：

```text
1. 若 selected_option=cancel，立即进入 CANCELLED。
2. 若 resume_policy=from_resume_point，按 pause_context.resume_point 恢复。
3. 恢复前必须重新 browser_snapshot。
4. 恢复后旧 ref 全部作废。
5. 不得跳过 URL 白名单校验。
6. 不得自动填写登录信息。
```

---

## 9. 熔断与步数保护

### 9.1 熔断原则

Movie_Play_Skill 必须支持 `circuit_breaker`，防止连续失败和无限重试。

```text
circuit_breaker 是硬熔断事件。
Agent 不得在触发熔断后自行继续重试。
必须上报云端，由云端进入 WAITING_HUMAN_CONFIRMATION。
```

### 9.2 触发条件

满足以下任一条件，必须触发熔断：

```text
1. Movie_Play_Skill 工具调用总步数超过 15 次。
2. 同一 browser 工具连续失败 3 次。
3. 同一 resume_point 恢复后再次遇到相同错误 2 次。
4. 当前 URL 连续 2 次跳转到非白名单域名。
5. 连续 3 次 browser_snapshot 失败。
```

### 9.3 步数上限

| 层级 | 上限 |
|---|---:|
| Agent 全局 max_steps_per_task | 20 |
| Movie_Play_Skill 工具调用上限 | 15 |
| Movie_Play_Skill step_update 建议数量 | 8-10 |
| 同一工具连续失败上限 | 3 |
| Skill 层确定性重试 | 每类错误最多 1 次 |

### 9.4 circuit_breaker 上报结构

```json
{
  "type": "circuit_breaker",
  "task_id": "task-4f9a2c1b",
  "skill_name": "Movie_Play_Skill",
  "reason": "MAX_MOVIE_STEPS_EXCEEDED",
  "message": "执行步骤过多，已暂停并等待用户确认",
  "last_error": {
    "code": "CIRCUIT_BREAKER",
    "detail": "Movie_Play_Skill 工具调用超过 15 次 (internal: MAX_MOVIE_STEPS_EXCEEDED)",
    "internal_code": "MAX_MOVIE_STEPS_EXCEEDED",
    "suggestion": "请用户确认是否继续，或取消任务"
  },
  "pause_context": {
    "resume_point": "AFTER_CIRCUIT_BREAKER",
    "previous_safe_checkpoint": "SEARCH_RESULT_PAGE_LOADED",
    "current_url": "https://search.bilibili.com/...",
    "snapshot_id": "bsnap-0005"
  },
  "timestamp": 1717891234567
}
```

### 9.5 熔断后禁止行为

```text
1. 禁止 Agent 自动继续执行。
2. 禁止 Skill 自行重启。
3. 禁止 LLM 重新规划。
4. 禁止继续点击、输入、播放。
5. 禁止绕过白名单。
```

---

## 10. 每步重试策略表

AGENTS.md 的重试原则必须落地到 Movie_Play_Skill：

```text
1. Tool 层默认不自动重试。
2. Skill 层允许确定性重试 1 次。
3. 重试前必须重新 browser_snapshot。
4. 重试后旧 ref 必须作废。
5. 超过重试次数后，必须失败、人机确认或熔断。
```

| 步骤 | 错误场景 | 重试次数 | 重试前动作 | 失败后标准 error.code |
|---|---|---:|---|---|
| 打开 B 站 | `BROWSER_GOTO_FAILED` | 1 | 重新 `browser_open` | `TIMEOUT` 或 `DOMAIN_NOT_ALLOWED` |
| 首页 snapshot | `BROWSER_SNAPSHOT_FAILED` | 1 | 等待 1 秒后重新 snapshot | `ELEMENT_NOT_FOUND` |
| 找搜索框 | `SEARCH_BOX_NOT_FOUND` | 1 | 重新 `browser_snapshot` | `ELEMENT_NOT_FOUND` |
| 输入搜索词 | `REF_EXPIRED` / `REF_NOT_EDITABLE` | 1 | 重新 snapshot 并重找搜索框 ref | `ELEMENT_NOT_INTERACTABLE` |
| 触发搜索 | Enter 无效 | 1 | 重新 snapshot，查找搜索按钮 ref 并点击 | `ELEMENT_NOT_INTERACTABLE` |
| 等待搜索结果 | URL/标题未变化 | 1 | 等待 2 秒后重新 verify | `TIMEOUT` |
| 找视频结果 | `VIDEO_RESULT_NOT_FOUND` | 0 | 不重试 | `NO_SEARCH_RESULT` |
| 点击视频结果 | `VIDEO_RESULT_NOT_INTERACTABLE` | 1 | 重新结果页 snapshot，重找视频 ref | `ELEMENT_NOT_INTERACTABLE` |
| 视频页加载 | 页面未进入 `/video/` | 1 | 等待 2 秒并重新 verify | `TIMEOUT` |
| 登录弹窗 | 关闭失败 | 0 | 不自动重试 | `LOGIN_REQUIRED` + human_confirmation_required |
| 权限弹窗 | 需要用户授权 | 0 | 不自动重试 | `PERMISSION_DENIED` + human_confirmation_required |
| 尝试播放 | `VIDEO_PLAY_FAILED_NOT_INTERACTABLE` | 1 | 重新 snapshot，重找播放按钮 ref | `ELEMENT_NOT_INTERACTABLE` |
| 尝试播放 | `VIDEO_PLAY_FAILED_VIDEO_NOT_FOUND` | 1 | 重新 snapshot，并遍历 main frame + page.frames() | `ELEMENT_NOT_FOUND` |
| 尝试播放 | `VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED` | 0 | 不自动重试，发送 human_confirmation_required | `PERMISSION_DENIED` + human_confirmation_required |
| 尝试播放 | `VIDEO_PLAY_FAILED_LOGIN_REQUIRED` | 0 | 不自动重试，发送 human_confirmation_required | `LOGIN_REQUIRED` + human_confirmation_required |
| 验证播放 | `VIDEO_PLAY_FAILED_TIMEOUT` | 1 | 再次 `browser_try_play_video`；若仍失败按 TIMEOUT 结束；`detail` 可记录 currentTime 未增长 | `TIMEOUT` |

---

## 11. snapshot_id 与 ref 生命周期管理

### 11.1 基本规则

Phase 4 必须严格继承 Phase 3 的 ref 机制：

```text
1. 每次 browser_snapshot 都生成新的 snapshot_id。
2. 每次 browser_snapshot 后，旧 ref 全部作废。
3. browser_click_ref 必须传入 ref 和对应 snapshot_id。
4. browser_type_ref 必须传入 ref、对应 snapshot_id 和 text。
5. 禁止跨页面复用 ref。
6. 禁止用首页 snapshot_id 点击搜索结果页 ref。
7. 禁止用搜索结果页 snapshot_id 点击视频页 ref。
```

### 11.2 Skill 内部必须维护 current_snapshot_id

伪代码：

```python
snap_home = await browser_snapshot()       # snapshot_id = bsnap-0001
current_snapshot_id = snap_home.snapshot_id
search_ref = select_search_box_ref(snap_home)
await browser_type_ref(search_ref, current_snapshot_id, keyword)
await browser_press_key("Enter")

await wait_for_search_result()
snap_result = await browser_snapshot()     # snapshot_id = bsnap-0002，旧 ref 作废
current_snapshot_id = snap_result.snapshot_id
video_ref = select_first_video_ref(snap_result)
await browser_click_ref(video_ref, current_snapshot_id)

await wait_for_video_page()
snap_video = await browser_snapshot()      # snapshot_id = bsnap-0003，旧 ref 作废
current_snapshot_id = snap_video.snapshot_id
await browser_try_play_video(current_snapshot_id)
```

### 11.3 REF_EXPIRED 处理

如果出现 `REF_EXPIRED`：

```text
1. 不得直接重用旧 ref。
2. 必须重新 browser_snapshot。
3. 必须重新选择 ref。
4. 同一步最多重试 1 次。
5. 再次失败后映射为 ELEMENT_NOT_INTERACTABLE。
```

---

## 12. Browser Security：白名单更新

Phase 4 必须更新 `agent/tools/browser/browser_security.py` 的域名白名单。

### 12.1 允许域名

```python
ALLOWED_DOMAINS = {
    "www.bilibili.com",
    "search.bilibili.com",
    "m.bilibili.com",
}
```

### 12.2 URL 协议限制

仅允许：

```text
http://
https://
```

推荐强制最终 URL 为 https。

### 12.3 跳转校验

每次以下操作后必须校验当前 URL 仍在白名单内：

```text
1. browser_open 后
2. browser_press_key 触发搜索后
3. browser_click_ref 点击视频结果后
4. browser_try_play_video 前
5. human_response 恢复前
```

如果跳转到非白名单域名：

```text
1. 立即停止当前 Skill。
2. 回传 DOMAIN_NOT_ALLOWED。
3. 不得继续点击、输入、播放。
```

---

## 13. Movie_Play_Skill 状态机

### 13.1 状态机定义

```text
INIT
  ↓
OPEN_BILIBILI
  ↓
HOME_SNAPSHOT
  ↓
FIND_SEARCH_BOX
  ↓
INPUT_KEYWORD
  ↓
TRIGGER_SEARCH
  ↓
WAIT_SEARCH_RESULT
  ↓
RESULT_SNAPSHOT
  ↓
SELECT_VIDEO_RESULT
  ↓
CLICK_VIDEO_RESULT
  ↓
WAIT_VIDEO_PAGE
  ↓
VIDEO_SNAPSHOT
  ↓
HANDLE_POPUP_IF_ANY
  ↓
TRY_PLAY_VIDEO
  ↓
VERIFY_VIDEO_PLAYING
  ↓
COMPLETED / FAILED / WAITING_HUMAN_CONFIRMATION / CIRCUIT_BREAKER
```

### 13.2 标准流程表

| step_index | step_name | 动作 | observation_level | checkpoint |
|---:|---|---|---|---|
| 1 | 打开 B 站 | `browser_open("https://www.bilibili.com")` | light | `BILIBILI_HOME_OPENED` |
| 2 | 识别首页 | `browser_snapshot()` | light | `HOME_SNAPSHOT_READY` |
| 3 | 输入搜索词 | `browser_type_ref(search_ref, snapshot_id, keyword)` | light | `HOME_SNAPSHOT_READY` |
| 4 | 触发搜索 | `browser_press_key("Enter")` 或点击搜索按钮 ref | light | `SEARCH_SUBMITTED` |
| 5 | 识别搜索结果 | 等待结果页后 `browser_snapshot()` | light | `SEARCH_RESULT_PAGE_LOADED` |
| 6 | 点击视频结果 | `browser_click_ref(video_ref, result_snapshot_id)` | light | `VIDEO_RESULT_CLICKED` |
| 7 | 识别视频页 | 等待视频页后 `browser_snapshot()` | full | `VIDEO_PAGE_LOADED` |
| 8 | 尝试播放并验证 | `browser_try_play_video(video_snapshot_id)` + `verify_video_playing` | full | `PLAYBACK_ATTEMPTED` |

### 13.3 搜索关键词

默认关键词：

```text
热门电影预告片
```

如果用户输入中包含明确电影名：

```text
帮我播放《流浪地球2》预告片
```

可以提取为：

```text
流浪地球2 预告片
```

但 Phase 4 不做复杂 NLP，不接入 LLM。

---

## 14. 搜索框与视频结果选择规则

### 14.1 搜索框 ref 选择优先级

从 `browser_snapshot.refs_preview` 或完整 ref_map 中选择搜索框时，按以下优先级：

```text
1. role / control_type 表示 textbox / input / searchbox。
2. name / placeholder / aria-label 包含：搜索、Search、搜、bilibili。
3. 元素 editable=true。
4. 元素 visible=true。
5. 元素 disabled=false。
6. 排除 password 字段。
```

禁止：

```text
1. 用固定 XPath 定位搜索框作为首选。
2. 用坐标点击搜索框。
3. 向 password 字段输入。
```

### 14.2 视频结果 ref 选择优先级

搜索结果页选择第一个相关视频时，按以下优先级：

```text
1. href 或 url 包含 /video/ 或 /BV。
2. role 为 link / button / clickable。
3. name / text 不为空。
4. visible=true。
5. disabled=false。
6. 排除广告、直播、番剧会员购买、登录、下载、APP 打开等入口。
```

如果存在多个候选，选择第一个安全候选。

### 14.3 禁止开放决策

Phase 4 不允许 Agent 自行判断“哪个电影更热门”。

```text
1. 默认搜索“热门电影预告片”。
2. 默认点击第一个安全视频结果。
3. 若没有结果，回传 NO_SEARCH_RESULT。
4. 是否改写搜索词由云端决定，Skill 不自行扩展任务目标。
```

---

## 15. browser_try_play_video 工具规范

### 15.1 工具归属

新增工具应放在：

```text
agent/tools/browser/browser_verify.py
```

不要放到 Skill 内部实现页面 JS 细节。

### 15.2 函数签名

```python
async def browser_try_play_video(snapshot_id: str, allow_muted_fallback: bool = False) -> ToolResult:
    """
    1. 校验当前 page.url 在 B 站白名单域名下。
    2. 校验 snapshot_id 是当前 snapshot_id。
    3. 优先通过 ref_map 查找播放按钮并点击，保证具备用户手势语义。
    4. 在 main frame 查找 video 元素。
    5. main frame 找不到时，遍历 page.frames() 查找 video 元素。
    6. 对跨域 frame / 不可访问 frame 的异常必须捕获并跳过。
    7. 如 video.paused=True，可在白名单域名内对 video 元素执行受控 play()。
    8. play() 必须 await Promise；如出现 NotAllowedError，映射为 autoplay_blocked。
    9. 仅当 Movie_Play_Skill 显式传入 allow_muted_fallback=True 且记录 allow_muted_fallback_reason 时，才可尝试 muted + playsInline + play()，并必须记录 muted_fallback_used=true。
    10. 等待 2 秒后验证 currentTime 是否增长。
    11. 返回 video 状态、frame 来源、失败原因和 muted fallback 使用情况。
    """
```

### 15.3 ToolResult 成功结构

```json
{
  "status": "success",
  "message": "视频已开始播放",
  "data": {
    "has_video": true,
    "is_playing": true,
    "current_time_before": 0.1,
    "current_time_after": 2.3,
    "ready_state": 4,
    "verification_method": "currentTime_growth",
    "frame_source": "main_frame",
    "muted_fallback_used": false,
    "url": "https://www.bilibili.com/video/..."
  },
  "error": null
}
```

### 15.4 ToolResult 失败结构

```json
{
  "status": "failed",
  "message": "视频未能开始播放",
  "data": {
    "has_video": true,
    "is_playing": false,
    "current_time_before": 0.1,
    "current_time_after": 0.1,
    "ready_state": 2,
    "frame_source": "main_frame",
    "muted_fallback_used": false,
    "play_rejection_name": "NotAllowedError",
    "failure_reason": "autoplay_blocked",
    "url": "https://www.bilibili.com/video/..."
  },
  "error": {
    "code": "PERMISSION_DENIED",
    "detail": "浏览器自动播放策略阻止 video.play() (internal: VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED)",
    "internal_code": "VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED",
    "suggestion": "请用户在电脑端手动点击播放按钮后继续"
  }
}
```

### 15.4.1 ToolResult 字段统一要求（V1.2 补充）

`browser_try_play_video` 必须沿用 Phase 2 `ToolResult` 结构：

```text
成功：status = "success"
失败：status = "failed"
禁止：ok = true / false
```

原因：

```text
1. Agent Tool 层、Skill 层、EventReporter 已围绕 status 字段形成统一协议。
2. 如果局部工具使用 ok 字段，Codex 容易在 Skill 判断中写出 if result.ok，破坏既有 ToolResult 规范。
3. `ok` 只能作为内部临时变量名，不允许进入 ToolResult 返回结构。
```

### 15.4.2 iframe / frame 查找规则（V1.2 补充）

B 站视频播放器可能位于 iframe 或内部 frame 中，因此 `browser_try_play_video` 不得只在主文档中执行：

```javascript
document.querySelector('video')
```

必须按以下顺序查找：

```text
1. main frame：优先在 page.main_frame / page.evaluate 中查找 video。
2. child frames：main frame 未找到时，遍历 page.frames()。
3. 对每个 frame 执行 frame.evaluate 查找 video。
4. 如果 frame 跨域、不可访问或 evaluate 抛异常，捕获异常并跳过。
5. 任意 frame 找到 video 后，返回 frame_source。
6. 所有 frame 均未找到时，internal_code=VIDEO_PLAY_FAILED_VIDEO_NOT_FOUND，标准 code=ELEMENT_NOT_FOUND。
```

推荐伪代码：

```python
video_probe_results = []

# 1. main frame first
main_result = await probe_video_in_frame(page.main_frame, frame_source="main_frame")
video_probe_results.append(main_result)

# 2. child frames
if not main_result.has_video:
    for index, frame in enumerate(page.frames):
        if frame == page.main_frame:
            continue
        try:
            result = await probe_video_in_frame(frame, frame_source=f"child_frame_{index}")
            video_probe_results.append(result)
            if result.has_video:
                break
        except Exception as exc:
            video_probe_results.append({
                "frame_source": f"child_frame_{index}",
                "has_video": False,
                "skipped": True,
                "skip_reason": str(exc)[:200],
            })
```

### 15.4.3 autoplay / play() Promise 处理规则（V1.2 补充）

现代 Chromium 可能阻止未经过用户手势的有声自动播放。`browser_try_play_video` 必须遵守以下策略：

```text
1. 优先点击页面上的播放按钮 ref，不要一上来直接 video.play()。
2. 如果找不到播放按钮 ref，再执行受控 video.play()。
3. video.play() 必须 await Promise。
4. 如果 Promise reject 且 name=NotAllowedError，判断为 autoplay_blocked。
5. autoplay_blocked 不允许无限重试，应进入 human_confirmation_required。
6. muted fallback 只能作为受控兜底，不得伪装为正常有声播放成功。
```

推荐 JS 结构：

```javascript
const video = document.querySelector('video');
try {
  await video.play();
  return { ok: true, play_rejection_name: null };
} catch (error) {
  return {
    ok: false,
    play_rejection_name: error && error.name ? error.name : 'UnknownError',
    play_rejection_message: error && error.message ? error.message : String(error),
  };
}
```

注意：上述 JS 内部返回的 `ok` 只是 page.evaluate 内部探测字段，不是 Python ToolResult 字段。Python ToolResult 仍必须使用 `status`。

### 15.4.4 muted fallback 规则（V1.2 补充）

允许在以下条件全部满足时使用 muted fallback：

```text
1. 当前 URL 仍在 B 站白名单域名内。
2. 已尝试点击播放按钮 ref 或已确认播放按钮不可用。
3. video.play() 因 NotAllowedError 被阻止。
4. Movie_Play_Skill 显式传入 allow_muted_fallback=True，并在 step_update 或 final_observation.data 中记录 allow_muted_fallback_reason。
5. final_observation.data 必须记录 muted_fallback_used=true。
6. message 必须提示“已以静音方式尝试播放，可能需要用户手动取消静音”。
```

禁止行为：

```text
1. 不得把 muted fallback 当成完全等价的正常播放。
2. 不得自动点击登录、支付、关注、投币、发送弹幕等控件。
3. muted fallback 失败后不得继续无限尝试其他视频。
```

### 15.5 安全限制

`browser_try_play_video` 只允许在以下域名执行：

```text
www.bilibili.com
m.bilibili.com
```

不允许在：

```text
1. 非白名单域名
2. 登录页
3. 支付页
4. 评论输入区域
5. 弹幕输入区域
6. 私信页面
```

---

## 16. 播放成功判定

### 16.1 增强版判定说明

AGENTS.md 的基础判定是：

```text
currentTime > 0 或页面明确处于视频播放页
```

Phase 4 使用增强版判定，目的是更稳健地排除初始加载态和误判：

```text
播放成功 = currentTime 在 2 秒观察窗口内增长
```

这不是与 AGENTS.md 冲突，而是对 AGENTS.md 播放判定的增强实现。

### 16.2 成功条件

满足以下任一条件可认为播放成功：

```text
1. 页面存在 video 元素，且 currentTime_after > currentTime_before + 0.5。
2. video.paused == false，且 readyState >= 2，且 currentTime_after > 0。
3. 当前 URL 是 B 站 /video/ 页面，且页面标题存在明确视频标题，同时 video readyState >= 2。
```

优先使用第 1 条。

### 16.3 失败条件

以下情况应认为播放未成功：

```text
1. 找不到 video 元素。
2. currentTime 2 秒内没有增长。
3. video.paused 一直为 true。
4. 页面出现登录要求。
5. 页面出现权限要求。
6. 当前 URL 不在白名单内。
```

---

## 17. 登录、弹窗与广告处理

### 17.1 登录弹窗

如果页面出现登录弹窗：

```text
1. 尝试查找关闭按钮 ref。
2. 如找到，使用 browser_click_ref 关闭一次。
3. 关闭后重新 browser_snapshot。
4. 继续 verify_video_playing。
5. 如关闭失败或视频仍要求登录，回传 LOGIN_REQUIRED 并进入 human_confirmation_required。
```

禁止：

```text
1. 自动填写账号密码。
2. 自动扫码。
3. 自动点击第三方登录。
4. 自动注册。
```

### 17.2 视频需要登录才能播放

处理路径：

```text
1. 尝试关闭登录弹窗。
2. 关闭后重新 verify_video_playing。
3. 如果视频仍 paused，且页面出现登录相关控件或提示，则回传 LOGIN_REQUIRED。
4. 发送 human_confirmation_required。
5. 不要自动换另一个视频替代。
```

原因：自动换视频属于开放式决策，会扩大任务目标。

### 17.3 广告或遮挡弹窗

如果出现广告或遮挡弹窗：

```text
1. 尝试查找关闭按钮 ref。
2. 仅允许关闭一次。
3. 关闭成功后重新 snapshot。
4. 关闭失败则回传 POPUP_DETECTED 或进入 human_confirmation_required。
```

不要通过坐标点击关闭弹窗。

---

## 18. 后端规则分发

### 18.1 skill_dispatcher.py 增强

后端规则分发新增 `Movie_Play_Skill`。

允许触发词：

```text
电影
热门电影
预告片
播放视频
相关视频
B站视频
哔哩哔哩视频
```

### 18.2 推荐规则

伪代码：

```python
def dispatch_skill(user_input: str):
    text = user_input.strip().lower()

    if contains_meeting_join_intent(text):
        return UnsupportedTargetSkill(reason="腾讯会议加入将在 Phase 5/6 实现")

    if contains_meeting_create_intent(text):
        return UnsupportedTargetSkill(reason="腾讯会议创建将在 Phase 5/6 实现")

    if contains_movie_play_intent(text):
        keyword = extract_movie_keyword(text) or "热门电影预告片"
        return Movie_Play_Skill(params={"keyword": keyword, "site": "bilibili", "max_result_index": 1})

    if contains_browser_smoke_test_intent(text):
        return BrowserSmokeTestSkill(...)

    return existing_phase2_phase3_dispatch(text)
```

### 18.3 避免误触发

以下输入不应直接进入 Movie_Play_Skill：

| 用户输入 | 推荐处理 |
|---|---|
| 帮我看看 B 站有什么 | BrowserOpenSkill 或 BrowserSmokeTestSkill |
| 打开 B 站 | BrowserOpenSkill |
| 搜索一下新闻 | UnsupportedTargetSkill 或 BrowserSmokeTestSkill，不进入电影播放 |
| 看一下这个网页 | 不进入 Movie_Play_Skill |
| 播放音乐 | UnsupportedTargetSkill |

推荐判定：

```text
必须同时满足：
1. 包含“电影 / 预告片 / 视频 / B站视频 / 相关视频”之一；
2. 包含“搜索 / 播放 / 找 / 打开 / 看”之一；
3. 不包含“会议 / 腾讯会议 / 会议码 / 创建会议”等 Phase 6 意图。
```

---

## 19. observation_level 策略

### 19.1 分级原则

```text
1. 普通步骤使用 light。
2. 验证步骤使用 full。
3. 失败步骤使用 full。
4. human_confirmation_required 使用 full observation。
5. circuit_breaker 使用 full observation。
```

### 19.2 步骤建议

| 步骤 | observation_level |
|---|---|
| 打开 B 站 | light |
| 首页 snapshot | light |
| 输入搜索词 | light |
| 触发搜索 | light |
| 搜索结果页 snapshot | light |
| 点击视频结果 | light |
| 视频页 snapshot | full |
| 尝试播放 | full |
| 验证播放 | full |
| 失败 / 人工确认 / 熔断 | full |

---

## 20. 步骤级超时

Phase 4 全局 timeout_ms：

```text
90000ms
```

步骤级建议：

| 步骤 | 建议超时 |
|---|---:|
| browser_open | 15000ms |
| browser_snapshot | 10000ms |
| browser_type_ref | 5000ms |
| browser_press_key | 5000ms |
| 等待搜索结果 | 5000ms |
| 搜索结果页 snapshot | 10000ms |
| browser_click_ref 视频结果 | 5000ms |
| 等待视频页加载 | 10000ms |
| 视频页 snapshot | 10000ms |
| browser_try_play_video | 8000ms |
| verify_video_playing | 5000ms |
| human_confirmation 等待 | 由云端统一管理 |

超时后按第 10 节重试策略处理。

---

## 21. 前端展示要求

手机网页端需要展示：

```text
1. Movie_Play_Skill 当前步骤。
2. 当前搜索关键词。
3. 当前站点：B 站。
4. 搜索结果页 URL。
5. 视频标题。
6. 视频 URL。
7. 播放验证结果。
8. fallback_reason，如发生文本降级。
9. error.code 标准错误码。
10. error.internal_code 内部诊断码。
11. human_confirmation_required 卡片。
12. circuit_breaker 熔断说明。
```

人工确认卡片至少包含：

```text
1. 问题原因。
2. 用户要做什么。
3. “我已处理，继续执行”按钮。
4. “取消任务”按钮。
5. 最后一次 full observation 摘要。
```

---

## 22. README 更新

README 中需要补充 Phase 4 验证方式。

### 22.1 启动命令

沿用 Phase 3：

```bash
pip install -r requirements.txt
python -m playwright install chromium
uvicorn backend.app:app --host 0.0.0.0 --port 8000
python agent/agent.py
```

### 22.2 手机端验证输入

在手机网页端输入：

```text
搜索一部热门电影并播放相关视频
```

或：

```text
帮我播放热门电影预告片
```

### 22.3 预期结果

页面应展示：

```text
1. 已创建任务。
2. Agent 已收到 Movie_Play_Skill。
3. 已打开 B 站。
4. 已识别搜索框。
5. 已输入“热门电影预告片”。
6. 已进入搜索结果页。
7. 已点击第一个相关视频。
8. 已进入视频页。
9. 已尝试播放。
10. 返回播放成功或失败原因。
```

### 22.4 验收失败但可接受的情况

以下情况不代表工程失败，但必须有清晰错误闭环：

```text
1. B 站页面结构变化导致找不到搜索框。
2. B 站要求登录。
3. 视频播放被登录弹窗阻挡。
4. 当前网络无法访问 B 站。
5. Playwright Chromium 启动失败。
6. 搜索结果为空。
7. 页面加载超时。
```

必须通过 `task_complete.status=failed`、`human_confirmation_required` 或 `circuit_breaker` 明确反馈，禁止静默卡死。

---

## 23. Phase 4 验收清单

### 23.1 基础回归

```text
[ ] POST /api/task 可用
[ ] /ws/agent 可用
[ ] /ws/mobile 可用
[ ] Dummy_Skill 可用
[ ] OpenUrlSkill 可用
[ ] OpenAppSkill 可用
[ ] SystemStatusSkill 可用
[ ] BrowserOpenSkill 可用
[ ] BrowserSmokeTestSkill 可用
[ ] 没有 Agent 在线时前端仍提示“Windows Agent 未连接”
```

### 23.2 Movie_Play_Skill 主流程验收

```text
[ ] 手机端输入“搜索一部热门电影并播放相关视频”可触发 Movie_Play_Skill
[ ] Agent 打开 B 站首页
[ ] browser_snapshot 返回 snapshot_id 和 ref_map
[ ] Skill 正确选择搜索框 ref
[ ] browser_type_ref 使用正确 snapshot_id 输入关键词
[ ] browser_press_key 或搜索按钮 ref 触发搜索
[ ] 搜索结果页重新 browser_snapshot，旧 ref 作废
[ ] Skill 正确选择第一个视频结果 ref
[ ] browser_click_ref 使用结果页 snapshot_id 点击视频
[ ] 视频页重新 browser_snapshot
[ ] browser_try_play_video 只在白名单域名执行
[ ] verify_video_playing 使用 currentTime 增长判定
[ ] final_observation 使用标准外壳
[ ] total_steps 等于实际 step_update 数量
```

### 23.3 V1.4 播放验证专项验收

```text
[ ] browser_try_play_video 返回 Python ToolResult.status，值只能是 success 或 failed，不允许 Python ToolResult 返回 ok 字段
[ ] page.evaluate 内部探测结果可以使用 ok 字段，但必须在 browser_verify.py 内转换为 ToolResult.status
[ ] iframe 场景：video 在 child_frame 中仍可检测，final_observation.data.frame_source 非空
[ ] page.frames() 遍历时，单个 frame.evaluate 异常会被捕获并跳过，不导致整个 Skill 崩溃
[ ] autoplay_blocked 场景：内部码 VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED 映射为 PERMISSION_DENIED
[ ] autoplay_blocked 场景：系统进入 human_confirmation_required，不做无限重试
[ ] muted fallback 默认关闭，allow_muted_fallback 默认值为 False
[ ] muted fallback 只有在 Movie_Play_Skill 显式传入 allow_muted_fallback=True 后才允许触发
[ ] muted fallback 触发时，final_observation.data.muted_fallback_used=true
[ ] muted fallback 触发时，final_observation.data.allow_muted_fallback_reason 非空
[ ] muted fallback 触发时，手机端 message 必须提示“已以静音方式尝试播放，可能需要用户手动取消静音”
[ ] human_confirmation_required 消息必须包含 timeout_ms=300000
```

### 23.4 异常闭环验收

```text
[ ] 搜索框找不到时，内部码 SEARCH_BOX_NOT_FOUND 映射为 ELEMENT_NOT_FOUND
[ ] 视频结果找不到时，内部码 VIDEO_RESULT_NOT_FOUND 映射为 NO_SEARCH_RESULT
[ ] 登录弹窗阻挡时，内部码 LOGIN_POPUP_BLOCKING 映射为 LOGIN_REQUIRED
[ ] 广告弹窗阻挡时，内部码 AD_OR_POPUP_BLOCKING 映射为 POPUP_DETECTED
[ ] 视频页超时时，内部码 VIDEO_PAGE_LOAD_TIMEOUT 映射为 TIMEOUT
[ ] VIDEO_PLAY_FAILED_NOT_INTERACTABLE 映射为 ELEMENT_NOT_INTERACTABLE，最多重试 1 次
[ ] VIDEO_PLAY_FAILED_VIDEO_NOT_FOUND 映射为 ELEMENT_NOT_FOUND，最多重试 1 次
[ ] VIDEO_PLAY_FAILED_AUTOPLAY_BLOCKED 映射为 PERMISSION_DENIED，不自动重试，进入 human_confirmation_required
[ ] VIDEO_PLAY_FAILED_LOGIN_REQUIRED 映射为 LOGIN_REQUIRED，不自动重试，进入 human_confirmation_required
[ ] VIDEO_PLAY_FAILED_TIMEOUT 映射为 TIMEOUT，最多重试 1 次
[ ] ref 过期时，重新 snapshot 后只重试 1 次
[ ] 同一工具连续失败 3 次触发 circuit_breaker
[ ] 工具调用超过 15 步触发 circuit_breaker
[ ] human_confirmation_required 能在手机端展示
[ ] human_response continue 后能按 resume_point 恢复
[ ] human_response cancel 后能取消任务
```

### 23.5 安全验收

```text
[ ] 不实现 Desktop Tools
[ ] 不实现 UIAutomation
[ ] 不实现 pywinauto
[ ] 不实现腾讯会议加入
[ ] 不实现腾讯会议创建
[ ] 不自动输入账号密码
[ ] 不自动扫码登录
[ ] 不点赞、不投币、不收藏、不关注
[ ] 不发评论、不发弹幕
[ ] 不打开支付页面
[ ] 不下载视频
[ ] 不使用坐标点击作为主流程
[ ] 不访问非白名单域名
```

---

## 24. Codex 防踩坑补丁汇总

请 Codex 严格遵守以下约束：

```text
1. Movie_Play_Skill 内部禁止调用 desktop_find_control。
2. Movie_Play_Skill 内部禁止调用 Desktop Tools、UIAutomation、pywinauto。
3. error.code 回传云端前必须映射为 AGENTS.md 标准码。
4. Skill 内部业务诊断码只能放在 internal_code 或 detail 中。
5. 每次 browser_snapshot 后必须更新 current_snapshot_id。
6. 每次 browser_snapshot 后旧 ref 必须作废。
7. browser_click_ref / browser_type_ref 必须传入 ref 对应的 snapshot_id。
8. circuit_breaker 是硬熔断，不允许 Skill 自行继续重试。
9. Movie_Play_Skill 工具调用最多 15 步。
10. 同一 browser 工具连续失败 3 次必须触发 circuit_breaker。
11. Skill 层确定性重试最多 1 次，重试前必须重新 browser_snapshot。
12. browser_try_play_video 只允许在 bilibili 白名单域名下执行。
13. m.bilibili.com 必须加入 ALLOWED_DOMAINS。
14. 密码字段判定沿用 Phase 3 的 detect_is_password，不在 Skill 层重复发明。
15. 受控文本降级必须记录 fallback_reason。
16. 文本降级工具命名为 browser_click_text_fallback / browser_type_text_fallback。
17. 禁止为了绕过不可交互 ref 而使用坐标点击。
18. 登录弹窗关闭失败必须 human_confirmation_required，不得自动登录。
19. 视频需要登录才能播放时，不得自动换视频替代。
20. 腾讯会议能力继续返回 UnsupportedTargetSkill，留到 Phase 5 / Phase 6。
```

---

## 24.1 V1.2 / V1.3 / V1.4 Codex 防踩坑补丁追加

在基础 20 条上，V1.2、V1.3 与 V1.4 追加以下硬约束：

```text
21. ToolResult 禁止使用 ok:true/false，必须统一 status:"success" / "failed"。
22. human_confirmation_required 必须携带 timeout_ms=300000。
23. VIDEO_PLAY_FAILED 必须先归因，不得无脑映射为 ELEMENT_NOT_INTERACTABLE。
24. browser_try_play_video 必须支持 main frame + page.frames() 遍历。
25. frame.evaluate 异常必须捕获并跳过，不能让单个跨域 frame 导致整个 Skill 崩溃。
26. video.play() 必须 await Promise，并处理 NotAllowedError。
27. autoplay_blocked 必须进入 human_confirmation_required，不得无限重试。
28. muted fallback 必须记录 muted_fallback_used=true，且不得伪装为正常有声播放。
29. page.evaluate 内部探测可以返回 ok 字段，但 Python ToolResult 返回结构不能有 ok 字段。
30. browser_try_play_video 失败时必须返回 failure_reason，便于 Skill 映射标准 error.code。
31. allow_muted_fallback 默认值必须为 False；如需启用，Movie_Play_Skill 必须显式传入 True。
32. 启用 muted fallback 时必须记录 allow_muted_fallback_reason 和 muted_fallback_used=true。
33. VIDEO_PLAY_FAILED 的 5 个子码必须在重试策略表和错误映射表中保持一致。
34. 验收清单必须覆盖 iframe、autoplay_blocked、muted fallback、ToolResult status、timeout_ms，并落实到 §23 正文。
35. 重试策略表中的错误场景字段只能写内部错误码，现象描述必须放入 detail 或说明中。
36. 每次版本升级时，必须重写 §0 更新说明，禁止直接复制上一版本 §0 内容。
```

## 25. 给 Codex 的执行提示词

可以直接把以下内容发给 Codex：

```text
Phase 3 已经验证通过，现在进入 Phase 4。

请严格按照 PHASE4_TASK_V1.4.md 实现 Movie_Play_Skill。

重点注意：
1. 不要破坏 Phase 1 / Phase 2 / Phase 3 已验证通过的通信链路和 Browser Tools。
2. 只实现“搜索热门电影并播放相关视频”这个浏览器业务 Skill。
3. 不要实现 Desktop Tools、UIAutomation、pywinauto、腾讯会议加入、腾讯会议创建。
4. Movie_Play_Skill 必须使用 browser_snapshot → ref_map → browser_click_ref / browser_type_ref 主链路。
5. 每次 browser_snapshot 后必须更新 current_snapshot_id，旧 ref 作废。
6. browser_click_ref / browser_type_ref 必须传入对应 snapshot_id。
7. 内部错误码必须映射回 AGENTS.md 标准 error.code。
8. 登录、权限、无法关闭弹窗时必须进入 human_confirmation_required。
9. 同一工具连续失败 3 次或工具调用超过 15 步时必须触发 circuit_breaker。
10. Skill 层每类确定性重试最多 1 次，重试前必须重新 browser_snapshot。
11. browser_try_play_video 放在 agent/tools/browser/browser_verify.py，只允许在 B 站白名单域名执行，并支持 main frame + iframe/frame 遍历。
12. 更新 browser_security.py，把 m.bilibili.com 加入 ALLOWED_DOMAINS。
13. 保持 final_observation 标准外壳，total_steps 等于实际 step_update 数量。
14. README 中补充 Phase 4 启动和验证说明。
15. ToolResult 统一使用 status:"success" / "failed"，禁止 Python ToolResult 返回 ok 字段。
16. allow_muted_fallback 默认 False；如启用 muted fallback，必须记录 allow_muted_fallback_reason 和 muted_fallback_used=true。
17. VIDEO_PLAY_FAILED 的 5 个子码必须分别映射，不允许统一映射为 ELEMENT_NOT_INTERACTABLE。

完成后请给出：
1. 修改文件清单。
2. 启动命令。
3. 手机端验证输入。
4. 预期成功链路。
5. 异常场景验证方式。
```

---

## 26. 阶段边界声明

Phase 4 完成后，项目进度应为：

```text
Phase 1：通信闭环 ✅
Phase 2：基础执行框架 + 系统状态观察 ✅
Phase 3：Browser Tools / Playwright / browser_snapshot / ref ✅
Phase 4：Movie_Play_Skill / 搜索热门电影并播放相关视频 ✅
Phase 5：Desktop Tools / UIAutomation / desktop_snapshot / ref_map ← 下一阶段
Phase 6：Meeting Skills / 腾讯会议加入与创建
```

Phase 4 不承担腾讯会议能力。
