# PHASE6_TASK.md — LEBO CLAW / 龙虾脑 Windows Agent MVP

## Phase 6：Meeting Skills / 腾讯会议加入与创建

版本：V1.1  
最后更新：2026-06-09  
适用项目：LEBO CLAW / 龙虾脑跨屏助手  
适用阶段：Phase 6  
前置阶段：Phase 1、Phase 2、Phase 3、Phase 4、Phase 5 已完成  
上游规范：AGENTS.md、PHASE5_TASK.md、PHASE5_FIX_TASK.md、PHASE5_FIX_TASK_V1.md  

---

# 0. V1.1 更新说明

V1.1 是基于 Phase 6 V1.0 评审后的工程补强版。

V1.0 已经正确完成：

```text
1. 承接 AGENTS.md 三大 MVP 目标场景；
2. 将 Phase 5 中被硬拦截的“加入会议 / 创建会议”转为 Phase 6 真实 Skill；
3. 保留“预约会议”为 UnsupportedTargetSkill；
4. 明确 Meeting_Join_Skill / Meeting_Create_Quick_Skill 状态机；
5. 保留 desktop_snapshot → dref → desktop_click_ref / desktop_type_ref 主链路；
6. 保留 human_confirmation_required / resume_point / circuit_breaker；
7. 保留安全红线：禁止 LLM、禁止 desktop_find_control、禁止 OCR、禁止坐标主流程、禁止自动输入密码/验证码。
```

V1.1 在 V1.0 基础上补强 5 个工程细节：

```text
1. 增加 URL Scheme 作为 P1 实验降级层；
2. 抽出 verify_meeting_entered 为独立 Desktop Verify Tool；
3. 增加入会名称 / 显示名称输入场景处理；
4. 增加会前音视频设置页状态处理；
5. 会议码校验改为 Demo 兼容的 4-15 位，并对过短/过长会议码输出 warning。
```

同时 V1.1 明确收敛以下边界：

```text
1. Phase 6 不实现 Meeting_Schedule_Skill；
2. 预约会议 / 预定会议 / 设置会议主题继续路由到 UnsupportedTargetSkill；
3. URL Scheme 只是 P1 实验降级层，不是 P0 必过链路；
4. 不把未经验证的 URL Scheme 写死为唯一协议；
5. 创建会议后的会议号 / 邀请信息获取为 P1 增强项，不作为 P0 验收。
```

---

# 1. 阶段定位

Phase 6 是 LEBO CLAW / 龙虾脑 MVP 从“桌面可观察工具链”进入“真实会议任务执行”的阶段。

前置能力状态：

```text
Phase 1：通信闭环 ✅
Phase 2：基础执行框架 + 系统状态观察 ✅
Phase 3：Browser Tools / Playwright / browser_snapshot / bref ✅
Phase 4：Movie_Play_Skill / 搜索热门电影并播放相关视频 ✅
Phase 5：Desktop Tools / UIAutomation / desktop_snapshot / dref ✅
```

Phase 6 新增的是腾讯会议业务 Skill：

```text
1. Meeting_Join_Skill：加入腾讯会议；
2. Meeting_Create_Quick_Skill：创建 / 快速发起腾讯会议。
```

Phase 6 不新增：

```text
1. Meeting_Schedule_Skill；
2. 预约会议；
3. 会议主题填写；
4. 会议日程管理；
5. 自动邀请联系人；
6. 自动复制会议链接；
7. 自动开启摄像头 / 麦克风。
```

---

# 2. Phase 6 核心目标

用户在手机网页端输入：

```text
加入腾讯会议，会议码1234
```

系统应驱动 Windows 电脑：

```text
1. 打开或激活腾讯会议；
2. 获取 desktop_snapshot；
3. 检测登录、扫码、权限、CEF-like surface；
4. 优先通过 dref 找到“加入会议”入口；
5. 点击“加入会议”；
6. 找到会议码输入框；
7. 输入会议码；
8. 处理入会名称输入场景；
9. 处理会前音视频设置页；
10. 点击最终加入；
11. 验证是否进入会议 / 等候室 / 会前设置页 / 会议码无效 / 需要人工处理；
12. 手机端展示步骤、截图、结果和必要的人工确认卡片。
```

用户在手机网页端输入：

```text
创建一个腾讯会议
```

系统应驱动 Windows 电脑：

```text
1. 打开或激活腾讯会议；
2. 获取 desktop_snapshot；
3. 检测登录、扫码、权限、CEF-like surface；
4. 优先通过 dref 找到“快速会议 / 创建会议 / 发起会议”入口；
5. 点击入口；
6. 处理会前音视频设置页；
7. 验证是否进入会议；
8. 手机端展示步骤、截图和结果。
```

---

# 3. 优先级范围

## 3.1 P0：必须完成

```text
1. Meeting_Join_Skill；
2. Meeting_Create_Quick_Skill；
3. 后端意图分发；
4. 会议码提取与缺失提示；
5. desktop_snapshot → dref → click/type 主链路；
6. 登录 / 扫码 / 权限 human_confirmation_required；
7. CEF-like surface 不假成功，必须进入 need_user_action / human_confirmation；
8. verify_meeting_entered 独立工具；
9. 入会名称输入场景识别；
10. 会前音视频设置页识别；
11. Phase 4 / Phase 5 回归；
12. 日志脱敏和会议码脱敏。
```

## 3.2 P1：建议完成

```text
1. URL Scheme 实验降级层；
2. URL Scheme 本机能力探测；
3. 会议信息只读提取；
4. task_events.jsonl；
5. 前端展示更完整的会议状态；
6. human_response resume_point 更细粒度恢复。
```

## 3.3 P2：后续阶段

```text
1. Meeting_Schedule_Skill；
2. 预约会议；
3. 设置会议主题；
4. 自动复制会议邀请信息；
5. 自动邀请联系人；
6. OCR / 视觉模型兜底；
7. 受控坐标兜底；
8. 通用会议软件支持。
```

---

# 4. 绝对红线

## 4.1 架构红线

```text
1. Agent 端禁止内置 LLM；
2. Agent 端禁止开放式 ReAct；
3. Agent 端禁止维护长期记忆；
4. Agent 端禁止自行扩展任务目标；
5. Skill 内部禁止调用 LLM；
6. Skill 内部禁止调用 desktop_find_control；
7. Skill 必须是确定性状态机；
8. Tool 必须保持原子化；
9. Browser bref / bsnap 与 Desktop dref / dsnap 不得混用。
```

## 4.2 安全红线

```text
1. 禁止自动输入密码；
2. 禁止自动输入验证码；
3. 禁止自动输入手机号；
4. 禁止自动扫码；
5. 禁止自动登录；
6. 禁止自动支付；
7. 禁止删除文件；
8. 禁止修改系统设置；
9. 禁止执行任意 shell 命令；
10. 禁止 shell=True；
11. 禁止 PowerShell；
12. 禁止 CMD；
13. 禁止执行 UninstallString；
14. 禁止访问非白名单应用或网站；
15. 禁止自动开启摄像头；
16. 禁止自动开启麦克风；
17. 禁止发送消息或邮件。
```

## 4.3 自动化红线

```text
1. 主流程禁止固定坐标点击；
2. 主流程禁止截图识别定位；
3. 主流程禁止 OCR；
4. 主流程禁止图像模板匹配；
5. CEF-like surface 无法识别内部按钮时，不得假装成功；
6. desktop_click_ref 失败后不得直接降级为坐标点击；
7. URL Scheme 失败后不得反复重试，必须进入 human_confirmation_required。
```

---

# 5. 后端意图分发

修改：

```text
backend/skill_dispatcher.py
```

建议新增：

```text
backend/intent_parser.py
```

## 5.1 Phase 6 分发规则

| 用户输入 | Phase 6 分发 |
|---|---|
| 加入腾讯会议，会议码1234 | Meeting_Join_Skill |
| 加入会议 1234 | Meeting_Join_Skill |
| 会议码1234 | Meeting_Join_Skill |
| 输入会议码1234 | Meeting_Join_Skill |
| 参加腾讯会议 1234 | Meeting_Join_Skill |
| 进入腾讯会议 1234 | Meeting_Join_Skill |
| 创建腾讯会议 | Meeting_Create_Quick_Skill |
| 创建一个腾讯会议 | Meeting_Create_Quick_Skill |
| 开一个腾讯会议 | Meeting_Create_Quick_Skill |
| 快速会议 | Meeting_Create_Quick_Skill |
| 发起腾讯会议 | Meeting_Create_Quick_Skill |
| 马上开会 | Meeting_Create_Quick_Skill |
| 预约腾讯会议 | UnsupportedTargetSkill |
| 预定腾讯会议 | UnsupportedTargetSkill |
| 预约一个主题为项目评审的腾讯会议 | UnsupportedTargetSkill |
| 设置会议主题 | UnsupportedTargetSkill |
| 查找腾讯会议 | TencentMeetingProbeSkill |
| 探测腾讯会议 | TencentMeetingProbeSkill |
| 识别腾讯会议控件 | TencentMeetingProbeSkill |
| 搜索一部热门电影并播放相关视频 | Movie_Play_Skill |

## 5.2 分发优先级

```text
1. 会议业务动作优先：
   - 加入 / 会议码 / 输入会议码 → Meeting_Join_Skill；
   - 创建 / 快速会议 / 发起 / 开会 → Meeting_Create_Quick_Skill；
   - 预约 / 预定 / 会议主题 → UnsupportedTargetSkill。

2. 探测类动作：
   - 查找 / 探测 / 识别 / 查看控件 / 检查控件 → TencentMeetingProbeSkill。

3. 电影播放：
   - 搜索热门电影 / 播放相关视频 → Movie_Play_Skill。

4. 其他：
   - UnsupportedTargetSkill。
```

注意：

```text
如果一句话同时包含“查找”和“加入 / 创建”等业务动词，业务动词优先。
例如：
“查找腾讯会议并加入会议码1234” → Meeting_Join_Skill
“探测腾讯会议后创建会议” → Meeting_Create_Quick_Skill
“查找腾讯会议控件” → TencentMeetingProbeSkill
```

---

# 6. 会议码提取与校验

## 6.1 支持格式

必须支持：

```text
加入腾讯会议，会议码1234
加入会议 1234
会议码 1234
会议号：123-456-789
腾讯会议号是 123 456 789
进入腾讯会议 123456789
meeting id 123456789
meeting code 123456789
```

## 6.2 清洗规则

```text
1. 支持中文冒号、英文冒号、空格、短横线；
2. 提取数字；
3. 清洗为纯数字字符串；
4. 会议码不是 password；
5. 不得触发 is_password；
6. 不允许自动猜测会议码。
```

## 6.3 校验规则

Phase 6 为了兼容测试题中的 `1234`，采用宽松规则：

```text
1. 允许 4-15 位纯数字；
2. 少于 4 位：INVALID_MEETING_CODE；
3. 超过 15 位：INVALID_MEETING_CODE；
4. 4-5 位：允许执行，但输出 warning=MEETING_CODE_TOO_SHORT；
5. 13-15 位：允许执行，但输出 warning=MEETING_CODE_TOO_LONG；
6. 6-12 位：正常执行；
7. 如果腾讯会议返回会议不存在，再映射为 INVALID_MEETING_CODE。
```

示例函数：

```python
def extract_meeting_code(text: str) -> str | None:
    """
    Extract Tencent Meeting code from user input.
    Return pure numeric string or None.
    """

def validate_meeting_code(code: str) -> tuple[bool, str | None]:
    """
    Return (is_valid, warning_code).
    warning_code may be:
    - MEETING_CODE_TOO_SHORT
    - MEETING_CODE_TOO_LONG
    """
```

## 6.4 缺失会议码

输入：

```text
加入腾讯会议
```

不得启动腾讯会议，不得点击任何按钮。

返回：

```json
{
  "type": "task_complete",
  "status": "failed",
  "skill_name": "Meeting_Join_Skill",
  "message": "你想加入腾讯会议，但还没有提供会议码。请补充会议码，例如：加入腾讯会议，会议码123456。",
  "error": {
    "code": "MISSING_MEETING_CODE",
    "detail": "No meeting code found in user input",
    "suggestion": "请用户补充会议码"
  }
}
```

---

# 7. 新增 / 修改文件

## 7.1 后端

```text
backend/skill_dispatcher.py
backend/session_manager.py
backend/gateway.py
backend/logger_utils.py
backend/intent_parser.py              # 建议新增
backend/task_metrics.py               # P1 可选
backend/data/task_events.jsonl        # P1 可选
```

## 7.2 Agent

```text
agent/skill_registry.py
agent/skills/meeting_common.py
agent/skills/meeting_join_skill.py
agent/skills/meeting_create_quick_skill.py
agent/skills/tencent_meeting_probe_skill.py
agent/tools/desktop/desktop_verify.py
agent/tools/desktop/desktop_url_scheme.py     # P1 可选
agent/tools/desktop/desktop_tools.py
agent/tools/desktop/desktop_snapshot.py
agent/tools/desktop/desktop_security.py
```

## 7.3 前端

```text
frontend/app.js
frontend/style.css
```

---

# 8. meeting_common.py

新增：

```text
agent/skills/meeting_common.py
```

职责：

```text
1. ensure_tencent_meeting_ready
2. snapshot_tencent_meeting
3. detect_login_required
4. detect_permission_required
5. detect_cef_like_surface
6. select_interactable_ref_by_keywords
7. select_edit_ref_by_keywords
8. select_display_name_input_ref
9. detect_pre_meeting_settings
10. mask_meeting_code
11. build_human_confirmation_required
12. build_summary
13. build_warning
```

## 8.1 腾讯会议窗口关键词

```python
TENCENT_MEETING_WINDOW_TITLE_KEYWORDS = [
    "腾讯会议",
    "Tencent Meeting",
    "WeMeet",
    "VooV Meeting",
]
```

## 8.2 登录关键词

```python
LOGIN_KEYWORDS = [
    "登录",
    "请登录",
    "扫码登录",
    "微信登录",
    "账号登录",
    "手机号登录",
    "验证码登录",
    "Login",
    "Sign in",
    "QR Code",
    "Scan",
]
```

## 8.3 权限关键词

```python
PERMISSION_KEYWORDS = [
    "麦克风权限",
    "摄像头权限",
    "屏幕录制权限",
    "权限",
    "Permission",
    "Microphone",
    "Camera",
]
```

## 8.4 入会名称关键词

```python
DISPLAY_NAME_INPUT_KEYWORDS = [
    "您的名称",
    "显示名称",
    "入会名称",
    "会议昵称",
    "Name",
    "Display Name",
    "Your Name",
]
```

## 8.5 会前设置页关键词

```python
PRE_MEETING_SETTING_KEYWORDS = [
    "入会开启麦克风",
    "入会开启摄像头",
    "音频",
    "视频",
    "麦克风",
    "摄像头",
    "Join Audio",
    "Microphone",
    "Camera",
]
```

---

# 9. verify_meeting_entered 独立工具

修改：

```text
agent/tools/desktop/desktop_verify.py
```

新增：

```python
async def verify_meeting_entered(
    window_title: str | None = None,
    window_handle: int | None = None,
    timeout_ms: int = 10000,
) -> ToolResult:
    """
    验证是否已进入腾讯会议会议中状态。
    基于 desktop_snapshot 的控件文本判断，不依赖 OCR、截图识别或坐标。
    支持轮询等待，因为可能存在等候室、会前设置页、权限弹窗等中间状态。
    """
```

## 9.1 入会成功关键词

```python
MEETING_ENTERED_KEYWORDS = [
    "成员",
    "参会者",
    "共享屏幕",
    "解除静音",
    "开启视频",
    "邀请",
    "离开会议",
    "Participants",
    "Share Screen",
    "Unmute",
    "Start Video",
    "Invite",
    "Leave Meeting",
]
```

## 9.2 等候室关键词

```python
WAITING_ROOM_KEYWORDS = [
    "等待主持人",
    "等待会议开始",
    "请稍候",
    "Waiting",
]
```

## 9.3 会议码无效关键词

```python
INVALID_CODE_KEYWORDS = [
    "会议号不存在",
    "会议码错误",
    "会议不存在",
    "无效会议",
    "Invalid meeting",
    "Meeting does not exist",
]
```

## 9.4 会议密码关键词

```python
PASSWORD_REQUIRED_KEYWORDS = [
    "会议密码",
    "请输入密码",
    "Password",
]
```

## 9.5 返回状态

```text
JOINED
WAITING_ROOM
PRE_MEETING_SETTING
INVALID_MEETING_CODE
MEETING_PASSWORD_REQUIRED
LOGIN_REQUIRED
PERMISSION_REQUIRED
UNKNOWN
TIMEOUT
```

## 9.6 处理原则

| 状态 | ToolResult.status | 处理 |
|---|---|---|
| JOINED | success | 已进入会议 |
| WAITING_ROOM | success | 已进入等候室，视为加入流程成功 |
| PRE_MEETING_SETTING | success | 已进入会前设置页，交给 Skill 继续处理 |
| INVALID_MEETING_CODE | failed | error.code=INVALID_MEETING_CODE |
| MEETING_PASSWORD_REQUIRED | failed 或 need_human | 触发 human_confirmation_required |
| LOGIN_REQUIRED | failed 或 need_human | 触发 human_confirmation_required |
| PERMISSION_REQUIRED | failed 或 need_human | 触发 human_confirmation_required |
| UNKNOWN | failed | 返回 UNKNOWN_MEETING_STATE |
| TIMEOUT | timeout | 返回 TIMEOUT |

---

# 10. URL Scheme 实验降级层（P1）

## 10.1 定位

URL Scheme 是 Phase 6 V1.1 新增的 P1 实验降级层。

它用于解决：

```text
腾讯会议窗口存在，但 UIA/win32 只能看到 Qt/CEF/Chromium 外壳，看不到内部“加入会议 / 快速会议”按钮。
```

三级策略：

```text
第一级：UIA / Win32 ref 主链路
第二级：URL Scheme 实验降级
第三级：human_confirmation_required
```

注意：

```text
1. URL Scheme 不是 P0 必过项；
2. 不能阻塞 Phase 6 主验收；
3. 必须先在当前 Windows 环境验证；
4. 验证失败不得反复重试；
5. 验证失败直接进入 human_confirmation_required；
6. 不得把未经验证的 scheme 写死为唯一协议。
```

## 10.2 候选协议

候选协议包括但不限于：

```text
wemeet://page/inmeeting?meeting_code=XXXX
wemeetapp://page/meeting/join?meeting_code=XXXX
wemeetapp://page/meeting/quick
```

要求：

```text
1. Codex 不能假设所有候选协议都可用；
2. 必须在本机验证哪个 scheme 可唤起腾讯会议；
3. 可通过 Windows 注册表或系统协议注册信息探测；
4. 不允许执行任意 shell 命令；
5. 不允许 PowerShell；
6. 不允许 CMD；
7. 优先使用 os.startfile(url)。
```

## 10.3 安全要求

```text
1. 只允许 wemeet:// 或 wemeetapp:// 前缀；
2. 参数白名单仅允许 meeting_code、name；
3. meeting_code 必须使用 Phase 6 校验规则；
4. name 必须使用 sanitize_display_name；
5. 禁止在 URL 中传递 password、token、session、cookie；
6. 禁止拼接未经清洗的用户自由输入；
7. 禁止 shell=True；
8. URL Scheme 启动后必须重新 desktop_snapshot 验证结果。
```

## 10.4 建议文件

新增：

```text
agent/tools/desktop/desktop_url_scheme.py
```

建议函数：

```python
ALLOWED_MEETING_SCHEMES = ["wemeet://", "wemeetapp://"]

def sanitize_display_name(name: str | None) -> str | None:
    """
    只允许中文、英文、数字、空格、点、短横线、括号。
    最长 50 字符。
    """

def build_safe_meeting_url(
    action: str,
    meeting_code: str | None = None,
    display_name: str | None = None,
) -> str:
    """
    构建安全 URL。
    action 可选：join / quick。
    不得接受任意 action。
    """

async def launch_meeting_url_scheme(url: str) -> ToolResult:
    """
    使用 os.startfile(url) 唤起。
    禁止 shell=True / cmd / powershell。
    执行后返回 ToolResult，不直接判定成功。
    """
```

## 10.5 URL Scheme 决策流程

```text
desktop_snapshot
  ↓
meeting_candidates 是否包含目标 ref？
  ├─ 是：走 UIA / Win32 ref 主链路
  └─ 否：
      ↓
      cef_like_surface_detected 是否为 true？
      ├─ 否：重新 snapshot 一次，仍失败则 human_confirmation
      └─ 是：
          ↓
          URL Scheme 是否已在本机验证可用？
          ├─ 是：尝试 URL Scheme
          │      ↓
          │      desktop_snapshot 验证
          │      ↓
          │      成功 → 继续 verify_meeting_entered
          │      失败 → human_confirmation
          └─ 否：human_confirmation
```

---

# 11. Meeting_Join_Skill

新增：

```text
agent/skills/meeting_join_skill.py
```

注册：

```text
Meeting_Join_Skill
```

## 11.1 输入

```json
{
  "meeting_code": "1234",
  "display_name": null
}
```

## 11.2 输出

```json
{
  "status": "success",
  "message": "已输入会议码并尝试加入腾讯会议",
  "data": {
    "meeting_code_masked": "<meeting_code:4 digits>",
    "current_state": "JOIN_SUBMITTED",
    "entered_meeting": false,
    "need_user_action": false,
    "warning": "MEETING_CODE_TOO_SHORT"
  },
  "error": null
}
```

## 11.3 状态机

```text
START
  ↓
VALIDATE_PARAMS
  ↓
ENSURE_TENCENT_MEETING_READY
  ↓
SNAPSHOT_MAIN_WINDOW
  ↓
CHECK_LOGIN_OR_PERMISSION
  ↓
SELECT_STRATEGY
  ↓
┌─────────────────────────────────────────────┐
│ Strategy A：UIA / Win32 ref 主链路           │
│   SELECT_JOIN_ENTRY_REF                      │
│     ↓                                       │
│   CLICK_JOIN_ENTRY                           │
│     ↓                                       │
│   SNAPSHOT_JOIN_DIALOG                       │
│     ↓                                       │
│   SELECT_MEETING_CODE_INPUT_REF              │
│     ↓                                       │
│   TYPE_MEETING_CODE                          │
│     ↓                                       │
│   SELECT_CONFIRM_JOIN_REF                    │
│     ↓                                       │
│   CLICK_CONFIRM_JOIN                         │
└─────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────┐
│ Strategy B：URL Scheme 实验降级（P1）        │
│   BUILD_SAFE_JOIN_URL                        │
│     ↓                                       │
│   LAUNCH_URL_SCHEME                          │
│     ↓                                       │
│   SNAPSHOT_AFTER_URL_SCHEME                  │
└─────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────┐
│ Strategy C：human_confirmation_required      │
│   REQUEST_HUMAN_JOIN                         │
│     ↓                                       │
│   WAIT_HUMAN_RESPONSE                        │
└─────────────────────────────────────────────┘
  ↓
SNAPSHOT_AFTER_JOIN
  ↓
CHECK_DISPLAY_NAME_INPUT
  ↓
HANDLE_DISPLAY_NAME_IF_NEEDED
  ↓
CHECK_PRE_MEETING_SETTING
  ↓
HANDLE_PRE_MEETING_SETTING_IF_NEEDED
  ↓
VERIFY_JOIN_RESULT
  ↓
SUCCESS / NEED_HUMAN / FAILED
```

---

## 11.4 VALIDATE_PARAMS

```text
1. meeting_code 必填；
2. meeting_code 清洗为纯数字；
3. 允许 4-15 位；
4. 少于 4 或超过 15 返回 INVALID_MEETING_CODE；
5. 4-5 位输出 warning=MEETING_CODE_TOO_SHORT；
6. 13-15 位输出 warning=MEETING_CODE_TOO_LONG；
7. display_name 可选，最长 50 字符；
8. display_name 不合规则忽略，不报错。
```

---

## 11.5 ENSURE_TENCENT_MEETING_READY

复用 Phase 5 能力：

```text
1. 优先 desktop_list_windows；
2. 如果已有腾讯会议窗口，desktop_activate_window；
3. 如果没有窗口，desktop_launch_app("tencent_meeting")；
4. 使用统一轮询等待所有标题关键词；
5. 拿到窗口后执行 desktop_snapshot。
```

---

## 11.6 CHECK_LOGIN_OR_PERMISSION

如果 snapshot 命中登录 / 扫码：

```text
1. 触发 human_confirmation_required；
2. reason=LOGIN_REQUIRED；
3. resume_point=AFTER_LOGIN_CHECK；
4. previous_safe_checkpoint=SNAPSHOT_MAIN_WINDOW；
5. Agent 暂停；
6. 手机端展示截图和继续/取消按钮。
```

如果命中权限：

```text
1. 触发 human_confirmation_required；
2. reason=PERMISSION_REQUIRED；
3. resume_point=AFTER_PERMISSION_CONFIRM；
4. Agent 暂停。
```

---

## 11.7 SELECT_JOIN_ENTRY_REF

关键词：

```python
JOIN_ENTRY_KEYWORDS = [
    "加入会议",
    "加入",
    "Join",
    "Join Meeting",
]
```

选择优先级：

```text
1. Button 且 name 完整匹配“加入会议”；
2. Button 且 name 包含“加入”；
3. ListItem / Pane 且具备 invoke pattern 且 name 包含 Join；
4. interactable=true；
5. visible=true；
6. enabled=true；
7. 排除“取消 / 关闭 / Cancel / Close”。
```

找不到时：

```text
1. 如果 UIA snapshot 无候选，尝试 win32 fallback 一次；
2. 如果仍找不到且 cef_like_surface_detected=true，尝试 P1 URL Scheme；
3. 如果 URL Scheme 未启用或失败，触发 human_confirmation_required；
4. 不得使用坐标 / OCR / 图像识别。
```

---

## 11.8 SELECT_MEETING_CODE_INPUT_REF

关键词：

```python
MEETING_CODE_INPUT_KEYWORDS = [
    "会议号",
    "会议码",
    "会议 ID",
    "会议ID",
    "Meeting ID",
    "Meeting Code",
]
```

选择优先级：

```text
1. control_type=Edit 且 name / placeholder 包含会议号、会议码、Meeting ID；
2. editable=true 且 is_password=false；
3. 当前加入会议弹窗中的第一个可编辑控件；
4. 排除 password / 验证码 / OTP / 手机号输入框。
```

---

## 11.9 TYPE_MEETING_CODE

执行：

```text
desktop_type_ref(ref=input_ref, snapshot_id=snapshot_id, text=meeting_code, clear=True)
```

要求：

```text
1. 只允许输入会议码；
2. 输入前检查 is_password=false；
3. 输入后可用 desktop_get_text_ref 验证；
4. step_update 不得打印完整会议码；
5. 日志显示 <meeting_code:4 digits> 或 ****。
```

---

## 11.10 CHECK_DISPLAY_NAME_INPUT

点击加入后，可能出现入会名称输入页。

检测关键词：

```python
DISPLAY_NAME_INPUT_KEYWORDS = [
    "您的名称",
    "显示名称",
    "入会名称",
    "会议昵称",
    "Name",
    "Display Name",
    "Your Name",
]
```

处理规则：

```text
1. 如果 display_name 参数存在且合法，输入 display_name；
2. 如果 display_name 不存在，但输入框已有默认名称，则不修改；
3. 如果 display_name 不存在且输入框为空，触发 human_confirmation_required；
4. 禁止自动输入手机号、账号、密码；
5. 输入 display_name 后，重新查找最终“加入会议 / 加入 / Join”按钮。
```

resume_point：

```text
AFTER_DISPLAY_NAME_INPUT
```

---

## 11.11 CHECK_PRE_MEETING_SETTING

点击加入后，可能进入会前音视频设置页。

检测关键词：

```python
PRE_MEETING_SETTING_KEYWORDS = [
    "入会开启麦克风",
    "入会开启摄像头",
    "音频",
    "视频",
    "麦克风",
    "摄像头",
    "Join Audio",
    "Microphone",
    "Camera",
]
```

处理规则：

```text
1. 不自动开启麦克风；
2. 不自动开启摄像头；
3. 查找“加入会议 / 进入会议 / Join”最终按钮；
4. 如果找到最终按钮，可点击进入；
5. 如果需要权限，触发 human_confirmation_required；
6. 如果无法判断，返回 PRE_MEETING_SETTING 并提示用户接管。
```

最终按钮关键词：

```python
FINAL_JOIN_KEYWORDS = [
    "加入会议",
    "进入会议",
    "加入",
    "Join",
    "Join Meeting",
    "Enter Meeting",
]
```

---

## 11.12 VERIFY_JOIN_RESULT

调用独立工具：

```text
verify_meeting_entered(timeout_ms=10000)
```

处理规则：

| 检测结果 | 结果 |
|---|---|
| JOINED | success，current_state=JOINED |
| WAITING_ROOM | success，current_state=WAITING_ROOM |
| PRE_MEETING_SETTING | 尝试 HANDLE_PRE_MEETING_SETTING；失败则 need_human |
| INVALID_MEETING_CODE | failed，error.code=INVALID_MEETING_CODE |
| MEETING_PASSWORD_REQUIRED | human_confirmation_required |
| LOGIN_REQUIRED | human_confirmation_required |
| PERMISSION_REQUIRED | human_confirmation_required |
| UNKNOWN | partial_success，current_state=JOIN_SUBMITTED |
| TIMEOUT | failed 或 need_human，error.code=TIMEOUT |

注意：

```text
Phase 6 验收不要求一定进入真实会议。
测试会议码 1234 很可能无效。
只要系统完成“找到加入入口 → 输入会议码 → 点击加入 → 返回明确状态”，即可视为核心链路通过。
```

---

## 11.13 Meeting_Join_Skill resume_point

| resume_point | 触发场景 | 恢复动作 |
|---|---|---|
| AFTER_LOGIN_CHECK | 用户完成登录 / 扫码 | 重新 snapshot 主界面，查找“加入会议” |
| AFTER_CLICK_JOIN_MEETING | 用户手动点击加入会议后继续 | 等待会议号输入框 |
| AFTER_TYPE_MEETING_CODE | 输入会议号后按钮未响应 | 重新查找“加入”按钮并点击 |
| AFTER_DISPLAY_NAME_INPUT | 用户处理入会名称 | 重新查找最终加入按钮 |
| AFTER_PRE_MEETING_SETTING | 用户处理会前设置页 | 重新 verify_meeting_entered |
| AFTER_PERMISSION_CONFIRM | 用户处理麦克风 / 摄像头权限 | 重新 verify_meeting_entered |
| SNAPSHOT_MAIN_WINDOW | 界面不确定 | 重新 snapshot 主窗口 |

---

# 12. Meeting_Create_Quick_Skill

新增：

```text
agent/skills/meeting_create_quick_skill.py
```

注册：

```text
Meeting_Create_Quick_Skill
```

## 12.1 输入

```json
{}
```

可选：

```json
{
  "display_name": null
}
```

## 12.2 状态机

```text
START
  ↓
ENSURE_TENCENT_MEETING_READY
  ↓
SNAPSHOT_MAIN_WINDOW
  ↓
CHECK_LOGIN_OR_PERMISSION
  ↓
SELECT_STRATEGY
  ↓
┌─────────────────────────────────────────────┐
│ Strategy A：UIA / Win32 ref 主链路           │
│   SELECT_CREATE_ENTRY_REF                    │
│     ↓                                       │
│   CLICK_CREATE_ENTRY                         │
└─────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────┐
│ Strategy B：URL Scheme 实验降级（P1）        │
│   BUILD_SAFE_QUICK_URL                       │
│     ↓                                       │
│   LAUNCH_URL_SCHEME                          │
│     ↓                                       │
│   SNAPSHOT_AFTER_URL_SCHEME                  │
└─────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────┐
│ Strategy C：human_confirmation_required      │
│   REQUEST_HUMAN_CREATE                       │
│     ↓                                       │
│   WAIT_HUMAN_RESPONSE                        │
└─────────────────────────────────────────────┘
  ↓
SNAPSHOT_AFTER_CREATE
  ↓
CHECK_PRE_MEETING_SETTING
  ↓
HANDLE_PRE_MEETING_SETTING_IF_NEEDED
  ↓
VERIFY_CREATE_RESULT
  ↓
TRY_GET_MEETING_INFO（P1，可选）
  ↓
SUCCESS / NEED_HUMAN / FAILED
```

---

## 12.3 SELECT_CREATE_ENTRY_REF

关键词：

```python
CREATE_ENTRY_KEYWORDS = [
    "快速会议",
    "创建会议",
    "发起会议",
    "立即会议",
    "New Meeting",
    "Start Meeting",
]
```

排除关键词：

```python
EXCLUDE_CREATE_ENTRY_KEYWORDS = [
    "预约",
    "预定",
    "Schedule",
    "取消",
    "关闭",
]
```

选择优先级：

```text
1. Button 且 name 完整匹配“快速会议”；
2. Button 且 name 包含“创建会议 / 发起会议”；
3. Button / ListItem / Pane 且具备 invoke pattern；
4. interactable=true；
5. visible=true；
6. enabled=true；
7. 排除“预约 / 预定 / Schedule”。
```

---

## 12.4 CHECK_PRE_MEETING_SETTING

创建会议后可能进入会前音视频设置页。

处理要求：

```text
1. 不自动开启麦克风；
2. 不自动开启摄像头；
3. 查找“进入会议 / 加入会议 / Join / Start”最终按钮；
4. 如果可以安全点击最终按钮，则点击；
5. 如果需要权限或无法判断，则 human_confirmation_required；
6. 不得把会前设置页误判为已进入会议。
```

---

## 12.5 VERIFY_CREATE_RESULT

调用：

```text
verify_meeting_entered(timeout_ms=15000)
```

处理规则：

| 检测结果 | 结果 |
|---|---|
| JOINED | success，current_state=MEETING_CREATED |
| PRE_MEETING_SETTING | 尝试 HANDLE_PRE_MEETING_SETTING；失败则 need_human |
| LOGIN_REQUIRED | human_confirmation_required |
| PERMISSION_REQUIRED | human_confirmation_required |
| UNKNOWN | partial_success，current_state=CREATE_SUBMITTED |
| TIMEOUT | failed 或 need_human |

---

## 12.6 会议信息获取（P1）

成功进入会议后，可以尝试只读获取会议信息。

注意：

```text
1. 只读取可见文本；
2. 不点击“复制邀请信息”；
3. 不读取剪贴板；
4. 获取不到不影响成功；
5. 不作为 P0 验收。
```

关键词：

```python
MEETING_INFO_KEYWORDS = [
    "会议号",
    "会议码",
    "Meeting ID",
    "Meeting Code",
    "邀请",
    "Invite",
]
```

---

## 12.7 Meeting_Create_Quick_Skill resume_point

| resume_point | 触发场景 | 恢复动作 |
|---|---|---|
| AFTER_LOGIN_CHECK | 用户完成登录 / 扫码 | 重新 snapshot 主界面，查找快速会议 |
| AFTER_CLICK_CREATE_MEETING | 点击创建后出现弹窗 | 重新 verify_create_result |
| AFTER_PRE_MEETING_SETTING | 用户处理会前设置页 | 重新 verify_create_result |
| AFTER_PERMISSION_CONFIRM | 用户处理权限 | 重新 verify_create_result |
| SNAPSHOT_MAIN_WINDOW | 界面不确定 | 重新 snapshot 主窗口 |

---

# 13. human_confirmation_required

## 13.1 触发场景

```text
1. 腾讯会议需要登录；
2. 腾讯会议需要扫码；
3. 需要麦克风 / 摄像头 / 屏幕录制权限；
4. 应用更新弹窗无法安全关闭；
5. 会议需要密码；
6. 入会名称为空且无法自动填充；
7. UIA/win32 无法识别关键按钮；
8. CEF-like surface 且 URL Scheme 未启用或失败；
9. 会前设置页无法安全继续；
10. 自动化无法确认下一步是否安全；
11. circuit_breaker 触发；
12. 用户点击停止。
```

## 13.2 事件格式

```json
{
  "type": "human_confirmation_required",
  "task_id": "task-xxxx",
  "skill_name": "Meeting_Join_Skill",
  "reason": "LOGIN_REQUIRED",
  "message": "检测到腾讯会议需要登录或扫码，请在电脑端完成后点击继续。",
  "options": ["continue", "cancel"],
  "resume_point": "AFTER_LOGIN_CHECK",
  "previous_safe_checkpoint": "SNAPSHOT_MAIN_WINDOW",
  "timeout_ms": 300000,
  "observation": {
    "level": "full",
    "screenshot_thumbnail": "data:image/webp;base64,...",
    "active_window_title": "腾讯会议",
    "data": {
      "current_state": "LOGIN_REQUIRED"
    },
    "error": {
      "code": "LOGIN_REQUIRED",
      "detail": "检测到登录/扫码控件",
      "suggestion": "请用户完成登录后点击继续"
    },
    "timestamp": 1717891234567
  }
}
```

## 13.3 human_response

继续：

```json
{
  "type": "human_response",
  "task_id": "task-xxxx",
  "selected_option": "continue",
  "user_note": "已处理登录/权限",
  "resume_policy": "from_resume_point"
}
```

取消：

```json
{
  "type": "human_response",
  "task_id": "task-xxxx",
  "selected_option": "cancel",
  "resume_policy": "cancel"
}
```

---

# 14. Circuit Breaker

触发条件：

```text
1. 同一 task 内工具调用总数超过 15 次；
2. 同一工具连续失败 3 次；
3. 单个 Skill 超过 timeout_ms；
4. resume 失败超过 1 次；
5. ref 过期后重复恢复仍失败；
6. CEF-like surface 反复无法识别；
7. URL Scheme 连续失败。
```

处理要求：

```text
1. Agent 上报 circuit_breaker；
2. 云端不得继续自动重试；
3. 云端必须进入 WAITING_HUMAN_CONFIRMATION；
4. 手机端展示 last_error、最后截图和建议；
5. 用户继续后只能从 resume_point 或 previous_safe_checkpoint 恢复；
6. 用户取消则结束任务。
```

---

# 15. 日志与隐私

## 15.1 必须脱敏

```text
1. screenshot_thumbnail；
2. screenshot_full；
3. data:image/webp;base64；
4. meeting_code；
5. password；
6. verification code；
7. otp；
8. token；
9. cookie；
10. display_name 可选脱敏。
```

## 15.2 meeting_code 脱敏函数

```python
def mask_meeting_code(code: str | None) -> str:
    if not code:
        return ""
    return f"<meeting_code:{len(code)} digits>"
```

## 15.3 禁止示例

禁止输出：

```json
{
  "message": "已输入会议码 123456789"
}
```

必须改为：

```json
{
  "message": "已输入会议码 <meeting_code:9 digits>"
}
```

或：

```json
{
  "message": "已输入会议码"
}
```

---

# 16. 输出结构规范

## 16.1 step_update 示例

```json
{
  "type": "step_update",
  "task_id": "task-xxxx",
  "skill_name": "Meeting_Join_Skill",
  "step_index": 7,
  "step_name": "输入会议码",
  "status": "done",
  "message": "已输入会议码 <meeting_code:4 digits>",
  "screenshot_thumbnail": null,
  "progress": {
    "current_step": 7,
    "estimated_total_steps": 13,
    "percentage": 54
  },
  "timestamp": 1717891234567
}
```

## 16.2 task_complete success 示例

```json
{
  "type": "task_complete",
  "task_id": "task-xxxx",
  "skill_name": "Meeting_Join_Skill",
  "status": "success",
  "message": "已输入会议码并尝试加入腾讯会议",
  "final_observation": {
    "level": "full",
    "screenshot_thumbnail": "data:image/webp;base64,...",
    "active_window_title": "腾讯会议",
    "data": {
      "desktop": {
        "snapshot_id": "dsnap-xxxx",
        "ref_count": 32,
        "summary": {
          "backend": "uia",
          "candidate_count": 3,
          "cef_like_surface_detected": false
        }
      },
      "meeting": {
        "task_type": "join",
        "meeting_code_masked": "<meeting_code:4 digits>",
        "current_state": "JOIN_SUBMITTED",
        "entered_meeting": false,
        "need_user_action": false,
        "warning": "MEETING_CODE_TOO_SHORT"
      }
    },
    "error": null,
    "timestamp": 1717891234567
  },
  "total_steps": 13,
  "step_events_count": 26,
  "total_duration_ms": 9500
}
```

---

# 17. 错误码规范

```python
MEETING_ERROR_CODES = [
    "MISSING_MEETING_CODE",
    "INVALID_MEETING_CODE",
    "MEETING_CODE_TOO_SHORT",
    "MEETING_CODE_TOO_LONG",
    "APP_NOT_FOUND",
    "WINDOW_NOT_FOUND",
    "LOGIN_REQUIRED",
    "PERMISSION_DENIED",
    "PERMISSION_REQUIRED",
    "JOIN_ENTRY_NOT_FOUND",
    "CREATE_ENTRY_NOT_FOUND",
    "MEETING_CODE_INPUT_NOT_FOUND",
    "DISPLAY_NAME_INPUT_REQUIRED",
    "CONFIRM_JOIN_NOT_FOUND",
    "PRE_MEETING_SETTING_DETECTED",
    "PRE_MEETING_SETTING_UNRESOLVED",
    "REF_EXPIRED",
    "ELEMENT_NOT_FOUND",
    "ELEMENT_NOT_INTERACTABLE",
    "CLICK_FAILED",
    "INPUT_FAILED",
    "SENSITIVE_INPUT_BLOCKED",
    "INVALID_MEETING_CODE",
    "MEETING_PASSWORD_REQUIRED",
    "CEF_LIKE_SURFACE_DETECTED",
    "URL_SCHEME_NOT_VERIFIED",
    "URL_SCHEME_FAILED",
    "UNKNOWN_MEETING_STATE",
    "TIMEOUT",
    "CIRCUIT_BREAKER",
    "USER_CANCELLED",
    "UNKNOWN_ERROR",
]
```

处理原则：

| error.code | 处理 |
|---|---|
| MISSING_MEETING_CODE | 直接提示用户补充会议码 |
| INVALID_MEETING_CODE | 提示用户重新输入会议码，不自动猜测 |
| MEETING_CODE_TOO_SHORT | warning，不阻断 |
| MEETING_CODE_TOO_LONG | warning，不阻断 |
| APP_NOT_FOUND | 直接失败，提示安装腾讯会议 |
| LOGIN_REQUIRED | human_confirmation_required |
| PERMISSION_REQUIRED | human_confirmation_required |
| MEETING_PASSWORD_REQUIRED | human_confirmation_required |
| DISPLAY_NAME_INPUT_REQUIRED | human_confirmation_required |
| PRE_MEETING_SETTING_UNRESOLVED | human_confirmation_required |
| CEF_LIKE_SURFACE_DETECTED | URL Scheme P1 或 human_confirmation_required |
| URL_SCHEME_NOT_VERIFIED | human_confirmation_required |
| URL_SCHEME_FAILED | human_confirmation_required |
| REF_EXPIRED | 重新 snapshot 一次后重试 |
| ELEMENT_NOT_FOUND | 重新 snapshot 一次，仍失败则 human_confirmation_required |
| CLICK_FAILED | 重新 snapshot 一次，仍失败则 failed |
| INPUT_FAILED | failed |
| CIRCUIT_BREAKER | WAITING_HUMAN_CONFIRMATION |
| USER_CANCELLED | CANCELLED |

---

# 18. 前端增强

修改：

```text
frontend/app.js
frontend/style.css
```

## 18.1 手机端必须展示

```text
1. 用户输入；
2. 当前 skill_name；
3. 当前 task_state；
4. 当前 step_update；
5. total_steps；
6. step_events_count；
7. 当前 Windows 截图；
8. final_observation.summary；
9. meeting.current_state；
10. warning；
11. error.code；
12. human_confirmation_required 卡片；
13. “继续执行”按钮；
14. “取消任务”按钮。
```

## 18.2 加入会议时间线

```text
1. 正在解析会议码
2. 正在查找腾讯会议
3. 已激活腾讯会议窗口
4. 正在识别加入会议入口
5. 正在点击加入会议
6. 正在识别会议码输入框
7. 正在输入会议码
8. 正在检查入会名称
9. 正在检查会前设置页
10. 正在点击最终加入
11. 正在确认入会结果
12. 执行完成 / 需要人工处理 / 执行失败
```

## 18.3 创建会议时间线

```text
1. 正在查找腾讯会议
2. 已激活腾讯会议窗口
3. 正在识别快速会议入口
4. 正在点击快速会议
5. 正在检查会前设置页
6. 正在确认会议创建结果
7. 执行完成 / 需要人工处理 / 执行失败
```

---

# 19. 测试要求

## 19.1 必须新增或更新

```text
1. test_extract_meeting_code.py
2. test_validate_meeting_code.py
3. test_skill_dispatcher_phase6.py
4. test_meeting_ref_selector.py
5. test_meeting_code_masking.py
6. test_verify_meeting_entered.py
7. test_display_name_input_detection.py
8. test_pre_meeting_setting_detection.py
9. test_url_scheme_safety.py
10. test_no_desktop_find_control_in_skills.py
11. test_no_shell_true.py
12. test_no_ocr_or_image_recognition_in_phase6.py
13. test_human_confirmation_resume_points.py
```

## 19.2 分发测试

必须覆盖：

```text
加入腾讯会议，会议码1234 → Meeting_Join_Skill
加入会议 1234 → Meeting_Join_Skill
会议码1234 → Meeting_Join_Skill
创建一个腾讯会议 → Meeting_Create_Quick_Skill
快速会议 → Meeting_Create_Quick_Skill
查找腾讯会议 → TencentMeetingProbeSkill
预约一个主题为项目评审的腾讯会议 → UnsupportedTargetSkill
搜索一部热门电影并播放相关视频 → Movie_Play_Skill
```

## 19.3 静态扫描

扫描：

```text
agent/skills/
```

禁止真实代码调用：

```text
desktop_find_control(
shell=True
pytesseract
easyocr
cv2.matchTemplate
pyautogui.click
```

注意：

```text
如果这些词出现在文档、注释或测试中的禁止项说明，不能误判为真实实现。
```

---

# 20. 验收标准

## 20.1 加入会议

输入：

```text
加入腾讯会议，会议码1234
```

期望：

```text
1. skill_name=Meeting_Join_Skill；
2. meeting_code 成功提取为 1234；
3. warning=MEETING_CODE_TOO_SHORT；
4. 腾讯会议被打开或激活；
5. 执行 desktop_snapshot；
6. 优先基于 dref 点击“加入会议”；
7. 优先基于 dref 输入会议码；
8. 如出现入会名称页，正确处理；
9. 如出现会前音视频设置页，正确处理；
10. 调用 verify_meeting_entered；
11. 返回 JOINED / WAITING_ROOM / PRE_MEETING_SETTING / JOIN_SUBMITTED / INVALID_MEETING_CODE 等明确状态；
12. 手机端展示每一步；
13. 日志不泄露完整会议码；
14. 不调用 desktop_find_control；
15. 不使用 OCR / 图像识别 / 固定坐标主流程。
```

## 20.2 缺少会议码

输入：

```text
加入腾讯会议
```

期望：

```text
1. 不启动腾讯会议；
2. 不点击任何按钮；
3. 返回 MISSING_MEETING_CODE；
4. 手机端提示用户补充会议码。
```

## 20.3 创建会议

输入：

```text
创建一个腾讯会议
```

期望：

```text
1. skill_name=Meeting_Create_Quick_Skill；
2. 腾讯会议被打开或激活；
3. 执行 desktop_snapshot；
4. 优先基于 dref 点击“快速会议 / 创建会议 / 发起会议”；
5. 如出现会前音视频设置页，正确处理；
6. 调用 verify_meeting_entered；
7. 返回 MEETING_CREATED / PRE_MEETING_SETTING / CREATE_SUBMITTED；
8. 手机端展示每一步；
9. 不点击预约会议；
10. 不设置会议主题；
11. 不自动打开麦克风；
12. 不自动打开摄像头。
```

## 20.4 CEF-like surface

如果腾讯会议窗口存在，但 UIA/win32 无法暴露内部按钮：

```text
1. 不得盲点；
2. 不得 OCR；
3. 不得图像识别；
4. 不得返回假成功；
5. 如 P1 URL Scheme 已验证可用，可尝试一次；
6. URL Scheme 未验证或失败，返回 CEF_LIKE_SURFACE_DETECTED；
7. 触发 human_confirmation_required；
8. 手机端提示用户手动点击到下一步后继续。
```

## 20.5 预约会议仍不支持

输入：

```text
预约一个主题为项目评审的腾讯会议
```

期望：

```text
1. skill_name=UnsupportedTargetSkill；
2. 不出现 Meeting_Schedule_Skill；
3. 不点击预定会议；
4. 不填写会议主题；
5. message 说明预约会议将在 Phase 7 实现。
```

## 20.6 Phase 4 回归

输入：

```text
搜索一部热门电影并播放相关视频
```

期望：

```text
1. skill_name=Movie_Play_Skill；
2. browser_snapshot 正常；
3. bsnap / bref 正常；
4. 不混用 dsnap / dref。
```

## 20.7 Phase 5 回归

输入：

```text
测试桌面控件
```

期望：

```text
1. skill_name=DesktopSmokeTestSkill；
2. snapshot_id=dsnap-xxxx；
3. dref_xxx 正常；
4. desktop_type_ref 成功；
5. desktop_get_text_ref 成功。
```

输入：

```text
查找腾讯会议
```

期望：

```text
1. skill_name=TencentMeetingProbeSkill；
2. 只观察；
3. 不点击加入；
4. 不点击快速会议；
5. 不输入会议码；
6. CEF-like surface 时返回结构化 warning。
```

---

# 21. 推荐开发顺序

## Step 1：回归确认

```text
1. 测试系统状态；
2. 打开记事本；
3. 测试桌面控件；
4. 查找腾讯会议；
5. 搜索一部热门电影并播放相关视频。
```

## Step 2：后端意图分发

```text
1. 加入会议类输入 → Meeting_Join_Skill；
2. 创建会议类输入 → Meeting_Create_Quick_Skill；
3. 预约会议类输入 → UnsupportedTargetSkill；
4. 探测类输入 → TencentMeetingProbeSkill；
5. 电影播放输入 → Movie_Play_Skill。
```

## Step 3：会议码解析与脱敏

```text
1. extract_meeting_code；
2. validate_meeting_code；
3. mask_meeting_code；
4. warning 输出。
```

## Step 4：meeting_common.py

```text
1. ensure_tencent_meeting_ready；
2. detect_login_required；
3. detect_permission_required；
4. detect_cef_like_surface；
5. select_interactable_ref_by_keywords；
6. select_edit_ref_by_keywords；
7. detect_display_name_input；
8. detect_pre_meeting_settings。
```

## Step 5：verify_meeting_entered

```text
1. desktop_snapshot 轮询；
2. JOINED / WAITING_ROOM / PRE_MEETING_SETTING / INVALID_CODE / PASSWORD_REQUIRED；
3. ToolResult 标准结构。
```

## Step 6：Meeting_Join_Skill

```text
1. 实现 P0 UIA / Win32 ref 主链路；
2. 实现入会名称处理；
3. 实现会前设置页处理；
4. 实现 human_confirmation；
5. 实现 resume_point。
```

## Step 7：Meeting_Create_Quick_Skill

```text
1. 实现 P0 UIA / Win32 ref 主链路；
2. 实现会前设置页处理；
3. 实现 human_confirmation；
4. 实现 resume_point。
```

## Step 8：URL Scheme P1

```text
1. 实现 desktop_url_scheme.py；
2. 只允许 wemeet:// 和 wemeetapp://；
3. 使用 os.startfile；
4. 启动后 snapshot 验证；
5. 失败进入 human_confirmation。
```

## Step 9：前端展示

```text
1. Meeting Skill 时间线；
2. warning 展示；
3. final_observation 展示；
4. human_confirmation_required 卡片；
5. 继续 / 取消按钮。
```

## Step 10：测试与验收

```text
1. 单元测试；
2. 静态扫描；
3. Phase 4 回归；
4. Phase 5 回归；
5. Phase 6 手工验收。
```

---

# 22. Codex 执行提示词

可以直接把下面这段发给 Codex：

```text
请基于当前 LEBO CLAW 项目继续开发 Phase 6 V1.1。

你必须先阅读并遵守：
1. AGENTS.md
2. PHASE5_TASK.md
3. PHASE5_FIX_TASK.md
4. PHASE5_FIX_TASK_V1.md
5. PHASE6_TASK_V1.1.md

当前 Phase 5 已基本完成：Desktop Tools、desktop_snapshot、dref、DesktopSmokeTestSkill、TencentMeetingProbeSkill、日志脱敏、summary、total_steps / step_events_count、腾讯会议 attach / UIA→win32 fallback / CEF-like surface 报告等能力已经可用。

Phase 6 V1.1 的目标是实现腾讯会议加入与创建两个 Skill：

1. Meeting_Join_Skill；
2. Meeting_Create_Quick_Skill。

请注意 Phase 6 V1.1 的边界：

1. 不实现 Meeting_Schedule_Skill；
2. 预约会议、预定会议、设置会议主题继续路由到 UnsupportedTargetSkill；
3. URL Scheme 是 P1 实验降级层，不是 P0 必过项；
4. URL Scheme 不能写死未经验证的协议；
5. URL Scheme 只允许 wemeet:// 或 wemeetapp://，参数白名单为 meeting_code 和 name；
6. URL Scheme 必须使用 os.startfile，禁止 cmd / powershell / shell=True；
7. 创建会议后的会议号 / 邀请信息获取是 P1，不作为 P0 验收；
8. 会议码允许 4-15 位纯数字，但 4-5 位输出 MEETING_CODE_TOO_SHORT warning，13-15 位输出 MEETING_CODE_TOO_LONG warning；
9. 会议码必须脱敏，不得在日志、step_update、task_complete 中完整打印。

请优先实现 P0：

1. 后端意图分发；
2. 会议码提取、校验、脱敏；
3. meeting_common.py；
4. verify_meeting_entered 独立工具；
5. Meeting_Join_Skill 的 UIA / Win32 ref 主链路；
6. 入会名称输入场景；
7. 会前音视频设置页处理；
8. Meeting_Create_Quick_Skill 的 UIA / Win32 ref 主链路；
9. human_confirmation_required / resume_point；
10. Phase 4 / Phase 5 回归。

安全红线：

1. Agent 端禁止 LLM；
2. Skill 内部禁止 LLM；
3. Skill 内部禁止 desktop_find_control；
4. 主流程必须使用 desktop_snapshot → dref → desktop_click_ref / desktop_type_ref；
5. 禁止 OCR、图像识别、固定坐标主流程；
6. 禁止自动登录、自动扫码；
7. 禁止自动输入密码、验证码、手机号；
8. 禁止自动开启摄像头或麦克风；
9. 禁止 shell=True；
10. 禁止 PowerShell；
11. 禁止 CMD；
12. CEF-like surface 无法识别时，不要假成功，进入 URL Scheme P1 或 human_confirmation_required；
13. circuit_breaker 是硬熔断，云端必须进入 WAITING_HUMAN_CONFIRMATION。

开发完成后，请输出：

1. 修改文件清单；
2. 新增 Skill 清单；
3. 新增 / 修改 Tool 清单；
4. 后端意图分发规则；
5. 会议码提取与脱敏说明；
6. Meeting_Join_Skill 状态机说明；
7. Meeting_Create_Quick_Skill 状态机说明；
8. verify_meeting_entered 实现说明；
9. 入会名称处理说明；
10. 会前设置页处理说明；
11. human_confirmation_required / resume_point 实现说明；
12. URL Scheme 是否实现及本机验证结果；
13. 本地启动命令；
14. Windows + 手机网页联合测试步骤；
15. Phase 4 回归结果；
16. Phase 5 回归结果；
17. Phase 6 验收结果；
18. 当前未实现边界。
```

---

# 23. Phase 6 完成定义

Phase 6 完成后，项目应达到：

```text
1. “加入腾讯会议，会议码1234”进入 Meeting_Join_Skill；
2. “创建一个腾讯会议”进入 Meeting_Create_Quick_Skill；
3. “预约一个主题为项目评审的腾讯会议”仍进入 UnsupportedTargetSkill；
4. 腾讯会议能被打开或激活；
5. 主流程基于 desktop_snapshot / dref 自动点击和输入；
6. 会议码 1234 不被拦截，但输出 MEETING_CODE_TOO_SHORT warning；
7. 会议码不被误判为 password；
8. 会议码在日志中脱敏；
9. 入会名称页能识别并处理；
10. 会前音视频设置页能识别并处理；
11. verify_meeting_entered 作为独立工具可被 Join/Create 复用；
12. 登录、扫码、权限、会议密码、不确定界面进入 human_confirmation_required；
13. CEF-like surface 不假成功，可尝试 P1 URL Scheme，失败后进入 human_confirmation_required；
14. circuit_breaker 能正确暂停并等待人工确认；
15. Phase 4 Movie_Play_Skill 不受影响；
16. Phase 5 DesktopSmokeTestSkill 和 TencentMeetingProbeSkill 不受影响。
```

一句话总结：

```text
Phase 6 要在不扩大到预约会议、不破坏 Phase 1-5 的前提下，把 LEBO CLAW 从“能观察腾讯会议窗口”推进到“能安全、可恢复地执行加入/创建腾讯会议任务”，并补齐真实环境中最容易卡住的入会名称、会前设置页、CEF-like 降级和会议状态验证问题。
```
