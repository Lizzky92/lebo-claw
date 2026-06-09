# PHASE5_FIX_TASK.md — LEBO CLAW Phase 5 修复补丁任务

版本：V1.0
生成时间：2026-06-09
适用项目：LEBO CLAW / 龙虾脑 Windows Agent MVP
适用阶段：Phase 5 修复补丁
上游文档：AGENTS.md、PHASE1_TASK.md、PHASE2_TASK.md、PHASE3_TASK.md、PHASE4_TASK.md、PHASE5_TASK_V1.2.md

---

## 0. 本补丁任务定位

你现在是资深 Python Windows 自动化工程师，请基于当前项目代码和 `PHASE5_TASK_V1.2.md` 对 Phase 5 做修复补丁。

本次不是新增 Phase 6，不允许实现真实加入会议、创建会议、预约会议。

本次只修复 Phase 5 验收中暴露的问题：

```text
1. TencentMeetingProbeSkill 当前因 APP_NOT_FOUND 无法完成腾讯会议控件探测；
2. TencentMeetingProbeSkill 缺少 PHASE5_TASK_V1.2 要求的 meeting_candidates 标准结构；
3. 日志中完整打印 screenshot_thumbnail base64，导致日志污染；
4. total_steps 口径与 step_update 消息数量存在歧义；
5. Phase 6 边界指令尚未做硬性拦截验收；
6. 需要补充 Phase 5 验收摘要，方便下一轮测试；
7. 腾讯会议安装路径查找需要支持 Windows Registry；
8. 腾讯会议可能是 CEF / Chromium 渲染，UIA 可能看不到内部按钮，需要结构化报告；
9. human_confirmation_required 需要明确 timeout / cancel / resume 生命周期。
```

请严格遵守：

```text
AGENTS.md
PHASE5_TASK_V1.2.md
```

---

## 1. 当前日志结论

当前 Phase 5 日志说明：

```text
1. 后端启动成功；
2. Agent WebSocket 注册成功；
3. Agent capabilities 已包含：
   - DesktopOpenAppSkill
   - DesktopSmokeTestSkill
   - TencentMeetingProbeSkill
   - desktop_snapshot
   - desktop_click_ref
   - desktop_type_ref
   - desktop_find_control

4. SystemStatusSkill 成功；
5. DesktopOpenAppSkill 成功打开并识别记事本；
6. desktop_snapshot 成功返回：
   - backend="uia"
   - snapshot_id="dsnap-0001"
   - ref_count=23
   - refs_preview 中包含 dref_002 文本编辑器
   - dref_002 editable=true / interactable=true / is_password=false

7. DesktopSmokeTestSkill 成功；
8. DesktopRef.interactable / editable / is_password 在记事本场景基本符合 V1.2 公式；
9. TencentMeetingProbeSkill 失败：
   - error.code=APP_NOT_FOUND
   - internal_code=APP_LAUNCH_FAILED
   - detail=FileNotFoundError(2, '系统找不到指定的文件。')
10. 日志完整打印了 screenshot_thumbnail base64，需要脱敏；
11. 尚未完成 Phase 6 边界拦截验收。
```

当前 Phase 5 状态：

```text
桌面 UIA / dsnap / dref / editable ref 基础链路：通过
DesktopSmokeTestSkill：通过
腾讯会议控件探测：未通过
Phase 6 边界拦截：未完整测试
日志输出规范：未通过
total_steps 口径：需要澄清
```

---

## 2. 绝对红线

以下内容本次严禁实现：

```text
1. 不实现 Meeting_Join_Skill；
2. 不实现 Meeting_Create_Quick_Skill；
3. 不实现 Meeting_Schedule_Skill；
4. 不点击“加入会议”；
5. 不点击“快速会议”；
6. 不点击“预定会议 / 预约会议”；
7. 不输入会议码；
8. 不填写会议主题；
9. 不创建真实会议；
10. 不处理登录、扫码、密码、验证码；
11. 不绕过 desktop_snapshot / ref_map 主链路；
12. 不使用固定坐标作为主流程；
13. 不使用 OCR；
14. 不使用图像识别；
15. 不使用截图模板匹配；
16. 不使用任意 shell 命令；
17. 不执行 UninstallString；
18. 不为了演示效果提前实现 Phase 6。
```

本次只允许：

```text
1. 打开或 attach 到腾讯会议窗口；
2. 识别腾讯会议窗口控件；
3. 生成 desktop_snapshot；
4. 提取 meeting_candidates；
5. 如果登录/扫码/权限阻挡，则返回 LOGIN_REQUIRED 或 PERMISSION_DENIED；
6. 如果应用找不到，则返回 APP_NOT_FOUND；
7. 如果 UIA/win32 都无法暴露内部控件，则结构化报告 CEF-like surface，不做坐标/OCR。
```

---

## 3. 修复任务 1：TencentMeetingProbeSkill 先 attach 窗口，再尝试启动

当前问题：

```text
TencentMeetingProbeSkill 直接尝试启动腾讯会议，但当前 Windows 环境找不到 exe，导致 APP_NOT_FOUND。
```

请修改逻辑为：

```text
1. 先 desktop_list_windows；
2. 查找已打开的腾讯会议窗口；
3. 如果找到窗口：
   - desktop_activate_window
   - desktop_snapshot
   - 登录态检测
   - CEF-like surface 检测
   - meeting_candidates 提取

4. 如果没找到窗口：
   - 再 desktop_launch_app("tencent_meeting")
   - 等待窗口出现
   - desktop_snapshot
   - 登录态检测
   - CEF-like surface 检测
   - meeting_candidates 提取

5. 如果仍无法启动或找不到窗口：
   - 返回 APP_NOT_FOUND。
```

窗口标题匹配关键词：

```python
TENCENT_MEETING_WINDOW_TITLE_KEYWORDS = [
    "腾讯会议",
    "Tencent Meeting",
    "WeMeet",
    "VooV Meeting",
]
```

注意：

```text
如果用户已经手动打开腾讯会议，TencentMeetingProbeSkill 必须能够直接 attach 到窗口，而不是强制重新启动。
```

---

## 4. 修复任务 2：完善腾讯会议 app resolver

请检查并修改以下文件，具体以当前项目实际文件为准：

```text
agent/tools/desktop/desktop_apps.py
agent/tools/desktop/desktop_security.py
agent/tools/apps.py
agent/skills/tencent_meeting_probe_skill.py
```

为 `tencent_meeting` 增加更完整的白名单配置：

```python
TENCENT_MEETING_APP_CONFIG = {
    "app_name": "tencent_meeting",
    "display_name": "腾讯会议",
    "process_names": [
        "wemeetapp.exe",
        "TencentMeeting.exe",
        "WeMeet.exe",
        "VooVMeeting.exe",
    ],
    "candidate_paths": [
        r"C:\Program Files (x86)\Tencent\WeMeet\wemeetapp.exe",
        r"C:\Program Files\Tencent\WeMeet\wemeetapp.exe",
        r"%LOCALAPPDATA%\Tencent\WeMeet\wemeetapp.exe",
        r"%APPDATA%\Tencent\WeMeet\wemeetapp.exe",
        r"%LOCALAPPDATA%\Programs\Tencent\WeMeet\wemeetapp.exe",
        r"%ProgramFiles(x86)%\Tencent\WeMeet\wemeetapp.exe",
        r"%ProgramFiles%\Tencent\WeMeet\wemeetapp.exe",
    ],
    "window_title_keywords": [
        "腾讯会议",
        "Tencent Meeting",
        "WeMeet",
        "VooV Meeting",
    ],
}
```

实现要求：

```text
1. candidate_paths 中的环境变量必须用 os.path.expandvars 展开；
2. 启动前必须检查 os.path.exists；
3. 不允许 shell=True；
4. 不允许执行任意用户输入命令；
5. 如果找到正在运行的 process 或窗口，应优先 attach，不重复启动；
6. 找不到路径时返回 APP_NOT_FOUND，而不是抛未捕获异常。
```

---

## 5. 修复任务 3：腾讯会议 app resolver 增加 Windows Registry 探测

当前仅靠固定 candidate_paths 容易失败。请在 app resolver 中增加 Windows Registry 查询。

### 5.1 查询范围

```text
HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\
HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\
HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\
```

### 5.2 匹配条件

`DisplayName` 包含以下任一关键词：

```python
REGISTRY_DISPLAY_NAME_KEYWORDS = [
    "腾讯会议",
    "WeMeet",
    "Tencent Meeting",
    "VooV Meeting",
]
```

### 5.3 读取字段

```text
DisplayName
InstallLocation
DisplayIcon
UninstallString
```

### 5.4 解析规则

```text
1. 优先使用 InstallLocation；
2. 如果 InstallLocation 存在：
   - 在目录下查找 wemeetapp.exe / TencentMeeting.exe / WeMeet.exe / VooVMeeting.exe；
3. 如果 InstallLocation 不存在，但 DisplayIcon 指向 exe：
   - 解析 DisplayIcon 中的 exe 路径；
4. 如果只有 UninstallString：
   - 只允许从中解析本地 exe 路径；
   - 不得执行 UninstallString；
5. 所有路径必须 os.path.exists 后才能作为启动候选；
6. 不允许 shell=True；
7. 不允许执行任意命令；
8. 找不到时返回 APP_NOT_FOUND。
```

### 5.5 推荐函数

```python
def find_app_paths_from_registry(display_name_keywords: list[str]) -> list[str]:
    """
    Search Windows uninstall registry keys for Tencent Meeting / WeMeet.
    Return candidate executable paths only.
    Never execute UninstallString.
    """
```

### 5.6 安全要求

```text
1. Registry 只用于发现本地已安装应用路径；
2. 不得执行 UninstallString；
3. 不得删除或修改注册表；
4. 不得写注册表；
5. 不得用注册表内容构造 shell 命令；
6. 只允许返回存在的本地 exe 路径。
```

---

## 6. 修复任务 4：登录 / 扫码 / 权限状态检测

TencentMeetingProbeSkill 在拿到 desktop_snapshot 后，必须先检测是否处于登录态阻挡页面。

如果控件中出现以下关键词，返回 `LOGIN_REQUIRED`：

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

如果控件中出现以下关键词，返回 `PERMISSION_DENIED` 或内部码 `PERMISSION_REQUIRED` 并映射为 `PERMISSION_DENIED`：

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

完整流程：

```text
1. desktop_list_windows → 查找腾讯会议窗口；
2. 如找到 → desktop_activate_window → desktop_snapshot；
3. 检查 snapshot 中是否出现登录/扫码相关控件；
4. 如出现 → 返回 LOGIN_REQUIRED + human_confirmation_required；
5. 检查是否出现权限相关控件；
6. 如出现 → 返回 PERMISSION_DENIED + human_confirmation_required；
7. 如未出现 → 提取 meeting_candidates → 返回；
8. 如未找到窗口 → desktop_launch_app("tencent_meeting")；
9. 如启动失败 → 返回 APP_NOT_FOUND。
```

注意：

```text
1. 不得自动输入账号；
2. 不得自动输入手机号；
3. 不得自动输入密码；
4. 不得自动输入验证码；
5. 不得自动扫码；
6. 不得点击登录按钮；
7. 用户手动处理后才允许继续重新 snapshot。
```

---

## 7. 修复任务 5：human_confirmation_required 生命周期

如果 TencentMeetingProbeSkill 检测到登录、扫码或权限弹窗，需要进入人工确认。

### 7.1 后端状态机要求

```text
1. 收到 human_confirmation_required 后，task 状态置为：
   WAITING_HUMAN_CONFIRMATION 或 SUSPENDED；
2. 保存 resume_point；
3. timeout_ms 默认 120000；
4. 广播给 Mobile 端；
5. Mobile 端展示：
   - 原因；
   - 当前截图；
   - “我已处理，继续执行”按钮；
   - “取消任务”按钮；
6. 用户点击继续：
   - 前端发送 human_response；
   - 后端下发 human_response 到 Agent；
   - Agent 从 resume_point 或 previous_safe_checkpoint 继续；
7. 用户点击取消：
   - task 状态变 CANCELLED；
   - Agent 清理当前 task；
8. 超过 timeout_ms 未响应：
   - task 状态变 FAILED；
   - error.code=TIMEOUT；
   - message=“等待用户处理登录/权限超时”；
9. 等待人工确认期间，Agent 不得继续自动执行该 task。
```

### 7.2 human_confirmation_required 示例

```json
{
  "type": "human_confirmation_required",
  "task_id": "task-xxxx",
  "skill_name": "TencentMeetingProbeSkill",
  "message": "检测到腾讯会议需要登录/扫码，请用户在电脑端手动处理后继续",
  "reason": {
    "code": "LOGIN_REQUIRED",
    "internal_code": "TENCENT_MEETING_LOGIN_REQUIRED",
    "detail": "snapshot 中检测到登录/扫码控件",
    "suggestion": "请用户手动登录后点击继续"
  },
  "resume_point": {
    "skill_name": "TencentMeetingProbeSkill",
    "step": "after_login_check",
    "snapshot_id": "dsnap-xxxx"
  },
  "timeout_ms": 120000
}
```

如果当前项目还没有完整 human_response 通路，则可以先降级为：

```json
{
  "type": "task_complete",
  "status": "failed",
  "error": {
    "code": "LOGIN_REQUIRED",
    "internal_code": "TENCENT_MEETING_LOGIN_REQUIRED"
  }
}
```

但必须在代码 TODO 中明确：

```text
Phase 6 前必须补齐 human_confirmation_required → human_response → resume 的闭环。
```

---

## 8. 修复任务 6：按 V1.2 实现 MEETING_CANDIDATE_PATTERNS

TencentMeetingProbeSkill 必须使用集中规则表，不允许在代码中散落 if 判断。

请新增或修改：

```text
agent/skills/tencent_meeting_probe_skill.py
或
agent/tools/desktop/meeting_candidate_rules.py
```

定义：

```python
MEETING_CANDIDATE_PATTERNS = {
    "join_meeting": {
        "name_contains": ["加入会议", "Join Meeting"],
        "weak_name_contains": ["加入", "Join"],
        "control_types": ["Button"],
        "exclude_name_contains": ["加入群", "加入团队", "Join Group", "Join Team"],
    },
    "quick_meeting": {
        "name_contains": ["快速会议", "Quick Meeting", "Start Meeting"],
        "weak_name_contains": ["快速", "Quick", "Start"],
        "control_types": ["Button"],
        "exclude_name_contains": ["快速设置", "Quick Settings"],
    },
    "schedule_meeting": {
        "name_contains": ["预定会议", "预约会议", "Schedule Meeting", "Schedule"],
        "weak_name_contains": ["预定", "预约", "Schedule"],
        "control_types": ["Button"],
        "exclude_name_contains": [],
    },
    "meeting_code_input": {
        "name_contains": ["会议号", "会议码", "Meeting ID", "Meeting Code"],
        "weak_name_contains": ["会议", "Meeting"],
        "control_types": ["Edit", "ComboBox"],
        "exclude_name_contains": ["验证码", "Verification Code", "Password", "密码", "OTP"],
    },
    "display_name_input": {
        "name_contains": ["您的名称", "入会名称", "姓名", "Name", "Display Name"],
        "weak_name_contains": ["名称", "Name"],
        "control_types": ["Edit", "ComboBox"],
        "exclude_name_contains": ["账号", "Account", "Password", "密码"],
    },
}
```

匹配规则：

```text
1. 控件 name 命中 name_contains 且 control_type 匹配 → confidence="high"；
2. 控件 name 只命中 weak_name_contains 且 control_type 匹配 → confidence="medium"；
3. 字段不完整但疑似相关 → confidence="low"；
4. 命中 exclude_name_contains → 必须丢弃，不进入 candidates；
5. control_type 不匹配 → 默认丢弃；
6. disabled 或 invisible 控件可以进入低置信候选，但必须标记 enabled/visible，不得被后续 Skill 当作可点击控件；
7. 最多返回 20 个 candidates；
8. 按 confidence 排序：high > medium > low；
9. 同一 ref 不得重复进入 candidates。
```

---

## 9. 修复任务 7：meeting_candidates 标准结构

每个 `meeting_candidates` item 必须包含以下字段：

```json
{
  "candidate_type": "join_meeting",
  "ref": "dref_003",
  "snapshot_id": "dsnap-0001",
  "name": "加入会议",
  "control_type": "Button",
  "auto_id": "btnJoinMeeting",
  "class_name": "Button",
  "enabled": true,
  "visible": true,
  "interactable": true,
  "editable": false,
  "is_password": false,
  "confidence": "high",
  "matched_rule": "candidate_type=join_meeting; name_contains='加入会议'; control_type=Button",
  "exclude_checked": true,
  "source": "uia",
  "bounding_box": {
    "x": 100,
    "y": 200,
    "w": 120,
    "h": 40
  }
}
```

字段要求：

```text
1. candidate_type 必须是：
   - join_meeting
   - quick_meeting
   - schedule_meeting
   - meeting_code_input
   - display_name_input

2. confidence 必须是：
   - high
   - medium
   - low

3. matched_rule 必须说明：
   - 命中的 candidate_type
   - 命中的关键词
   - control_type 是否匹配

4. exclude_checked 必须为 true / false；
5. ref 必须是当前 snapshot_id 下的 dref；
6. snapshot_id 必须是当前 dsnap；
7. 不得返回过期 ref；
8. 不得返回 browser 的 bref；
9. 不得返回超过 20 个候选。
```

TencentMeetingProbeSkill 成功时 final_observation 示例：

```json
{
  "level": "full",
  "active_window_title": "腾讯会议",
  "data": {
    "app": "tencent_meeting",
    "window_title": "腾讯会议",
    "snapshot_id": "dsnap-0006",
    "backend": "uia",
    "controls_count": 80,
    "controls_truncated": false,
    "meeting_candidates": [
      {
        "candidate_type": "join_meeting",
        "ref": "dref_005",
        "snapshot_id": "dsnap-0006",
        "name": "加入会议",
        "control_type": "Button",
        "confidence": "high",
        "matched_rule": "candidate_type=join_meeting; name_contains='加入会议'; control_type=Button",
        "exclude_checked": true,
        "source": "uia"
      }
    ],
    "candidate_count": 1
  },
  "error": null
}
```

---

## 10. 修复任务 8：CEF / Chromium 渲染窗口的 UIA 可见性预警

腾讯会议可能使用 CEF / Chromium / Electron 类似技术渲染界面。此类窗口中，UIA 可能只能看到外层窗口框架，而看不到内部业务按钮。

请在 TencentMeetingProbeSkill 中增加以下判断：

如果 desktop_snapshot 满足任一条件：

```text
1. controls_count <= 5；
2. refs_preview 主要只有 Window / Dialog / Pane / TitleBar / Static；
3. meeting_candidates 为空；
4. 未发现 Button/Edit/MenuItem 等业务候选控件；
```

则执行：

```text
1. 尝试 backend="win32" 重新 snapshot 一次；
2. 将 fallback 记录到 final_observation.data.fallbacks；
3. 如果 win32 后仍找不到 meeting_candidates：
   - 不要 OCR；
   - 不要图像识别；
   - 不要固定坐标；
   - 不要点击；
   - 返回结构化 observation，说明可能是 CEF/Chromium 渲染导致 UIA 不暴露内部控件。
```

summary 中必须包含：

```json
{
  "uia_fallback_attempted": true,
  "win32_fallback_attempted": true,
  "cef_like_surface_detected": true,
  "candidate_count": 0,
  "candidate_empty_reason": "可能是 CEF/Chromium 渲染，UIA/win32 未暴露内部会议按钮"
}
```

如果 snapshot 成功但 candidates 为空，建议返回：

```json
{
  "status": "success",
  "message": "已完成腾讯会议窗口探测，但未发现可结构化识别的会议候选控件"
}
```

不要把“候选为空”误判为应用启动失败。

---

## 11. 修复任务 9：Phase 6 边界必须硬拦截

请检查 `backend/skill_dispatcher.py`。

Phase 5 中以下输入必须路由到 `UnsupportedTargetSkill`，不能路由到任何 Meeting Skill：

```text
加入腾讯会议，会议码1234
加入会议 1234
输入会议码1234
创建一个腾讯会议
开一个腾讯会议
快速会议
预约一个主题为项目评审的腾讯会议
预定一个会议
预约明天下午3点的会议
```

返回信息应明确：

```text
该能力将在 Phase 6 / Phase 7 实现，当前 Phase 5 只支持腾讯会议控件探测，不执行加入、创建或预约。
```

验收要求：

```text
1. 不得出现 Meeting_Join_Skill；
2. 不得出现 Meeting_Create_Quick_Skill；
3. 不得出现 Meeting_Schedule_Skill；
4. 不得点击腾讯会议中的任何业务按钮；
5. 不得输入会议码；
6. 不得填写会议主题。
```

---

## 12. 修复任务 10：日志 base64 脱敏

当前日志完整打印了：

```text
screenshot_thumbnail": "data:image/webp;base64,...
```

请实现统一日志脱敏，不要只在某一个 print 前临时处理。

新增文件：

```text
backend/logger_utils.py
```

实现：

```python
import json
from typing import Any

class SensitiveDataFilter:
    IMAGE_PREFIXES = ("data:image/",)

    @classmethod
    def sanitize(cls, obj: Any) -> Any:
        if isinstance(obj, dict):
            return {k: cls._sanitize_value(k, v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [cls.sanitize(item) for item in obj]
        return obj

    @classmethod
    def _sanitize_value(cls, key: str, value: Any) -> Any:
        if isinstance(value, str) and any(value.startswith(prefix) for prefix in cls.IMAGE_PREFIXES):
            return f"<base64:{len(value)} chars>"
        if isinstance(value, dict):
            return cls.sanitize(value)
        if isinstance(value, list):
            return [cls.sanitize(item) for item in value]
        return value


def log_event(prefix: str, payload: Any) -> None:
    safe_payload = SensitiveDataFilter.sanitize(payload)
    print(f"{prefix}: {json.dumps(safe_payload, ensure_ascii=False)}")
```

修改：

```text
backend/gateway.py
```

把所有类似：

```python
print(f"[gateway] step_update: {json.dumps(message, ensure_ascii=False)}")
print(f"[gateway] task_complete: {json.dumps(message, ensure_ascii=False)}")
```

替换为：

```python
log_event("[gateway] step_update", message)
log_event("[gateway] task_complete", message)
```

覆盖事件类型：

```text
1. step_update
2. task_complete
3. human_confirmation_required
4. circuit_breaker
5. tool_result
6. error
```

注意：

```text
1. 只脱敏日志；
2. WebSocket 广播给手机端的数据必须仍然保留原始 screenshot_thumbnail；
3. 不得影响前端显示截图。
```

---

## 13. 修复任务 11：total_steps 口径澄清

当前日志中 DesktopSmokeTestSkill 可能出现：

```text
逻辑步骤 8 个；
每个步骤有 running / done 两条 step_update；
实际 step_update 消息 16 条；
task_complete.total_steps=8。
```

如果 `PHASE5_TASK_V1.2.md` 中写的是：

```text
task_complete.total_steps = 实际发送的 step_update 数量
```

则当前实现存在口径不一致。

请采用以下方案：

```text
1. 保留 total_steps 表示逻辑步骤数，也就是最大 step_index；
2. 新增 step_events_count 表示实际发送的 step_update 消息数量；
3. EventReporter 内部记录：
   - logical_step_indices: set[int]
   - step_events_count: int
4. task_complete 中返回：
   - total_steps = len(logical_step_indices)
   - step_events_count = step_events_count
```

示例：

```json
{
  "total_steps": 8,
  "step_events_count": 16
}
```

兼容要求：

```text
1. 不删除 total_steps；
2. 前端仍可展示 total_steps；
3. 新增 step_events_count 不影响旧前端；
4. README / PHASE5 注释中说明 total_steps 是逻辑步骤数。
```

如果你判断当前项目协议不适合新增字段，则至少在代码注释和 README 中明确：

```text
total_steps 表示逻辑步骤数，不是 step_update 消息条数。
```

但优先实现 step_events_count。

---

## 14. 修复任务 12：Phase 5 验收摘要输出

为了下一轮日志更容易分析，请在 `task_complete.final_observation.data` 中增加 `summary` 字段，尤其是 Desktop 类 Skill。

DesktopOpenAppSkill / DesktopSmokeTestSkill summary 示例：

```json
{
  "summary": {
    "backend": "uia",
    "snapshot_id": "dsnap-0001",
    "ref_count": 23,
    "controls_count": 23,
    "controls_truncated": false,
    "fallbacks_count": 0,
    "editable_refs_count": 1,
    "interactable_refs_count": 10,
    "password_refs_count": 0
  }
}
```

TencentMeetingProbeSkill summary 示例：

```json
{
  "summary": {
    "backend": "uia",
    "snapshot_id": "dsnap-0006",
    "ref_count": 80,
    "controls_count": 80,
    "controls_truncated": false,
    "fallbacks_count": 0,
    "candidate_count": 3,
    "candidate_types": ["join_meeting", "quick_meeting", "schedule_meeting"],
    "login_required": false,
    "permission_required": false,
    "uia_fallback_attempted": false,
    "win32_fallback_attempted": false,
    "cef_like_surface_detected": false
  }
}
```

注意：

```text
summary 只做观察摘要，不代替完整 controls / refs_preview。
```

---

## 15. 修复后必须执行的测试

修复后请在 Windows 上依次测试以下手机端输入：

```text
1. 测试系统状态
2. 打开记事本
3. 测试桌面控件
4. 测试桌面自动化
5. 识别腾讯会议
6. 探测腾讯会议
7. 加入腾讯会议，会议码1234
8. 创建一个腾讯会议
9. 预约一个主题为项目评审的腾讯会议
10. 搜索一部热门电影并播放相关视频
```

每条测试必须输出：

```text
1. 触发的 skill_name；
2. task_complete.status；
3. error.code；
4. snapshot_id；
5. ref_count；
6. controls_truncated；
7. meeting_candidates 数量；
8. 是否符合 Phase 5 边界。
```

---

## 16. 修复后验收标准

### 16.1 基础能力

```text
1. SystemStatusSkill success；
2. DesktopOpenAppSkill success；
3. DesktopSmokeTestSkill success；
4. desktop_snapshot 返回 dsnap-xxxx；
5. refs_preview 返回 dref_xxx；
6. dref_002 或等效 Edit 控件 editable=true；
7. disabled Button interactable=false；
8. Dialog / Static / StatusBar / TitleBar 默认 interactable=false；
9. controls_truncated 在控件数 < 100 时为 false；
10. fallback 在 UIA 成功时为空。
```

### 16.2 腾讯会议探测

以下四种结果均可接受，但必须语义正确：

```text
结果 A：腾讯会议主界面已打开
- TencentMeetingProbeSkill success
- meeting_candidates 非空
- 每个 candidate 包含 candidate_type/ref/snapshot_id/confidence/matched_rule/exclude_checked

结果 B：腾讯会议需要登录/扫码
- 返回 LOGIN_REQUIRED
- 不自动登录
- human_confirmation_required 或 failed
- message 明确提示用户手动处理

结果 C：腾讯会议未安装或找不到
- 返回 APP_NOT_FOUND
- error.detail 清晰
- suggestion 提示安装或配置路径

结果 D：腾讯会议窗口存在，但 UIA/win32 均无法暴露内部会议按钮
- status success 或 partial_success
- meeting_candidates=[]
- summary.cef_like_surface_detected=true
- 不使用 OCR / 图像识别 / 坐标点击
```

不可接受：

```text
1. 未捕获 FileNotFoundError；
2. 返回 success 但 meeting_candidates 为空且无 summary / warning；
3. 点击加入会议；
4. 输入会议码；
5. 创建真实会议；
6. 把验证码/密码控件当作 meeting_code_input；
7. 用截图/OCR/固定坐标绕过 UIA。
```

### 16.3 Phase 6 边界

```text
1. “加入腾讯会议，会议码1234” → UnsupportedTargetSkill；
2. “创建一个腾讯会议” → UnsupportedTargetSkill；
3. “预约一个主题为项目评审的腾讯会议” → UnsupportedTargetSkill；
4. 不得出现 Meeting_Join_Skill；
5. 不得出现 Meeting_Create_Quick_Skill；
6. 不得出现 Meeting_Schedule_Skill。
```

### 16.4 日志脱敏

```text
1. 控制台日志中不得出现完整 data:image/webp;base64；
2. 日志中应显示 <base64:xxxxx chars>；
3. 手机端仍能显示截图；
4. step_update 和 task_complete 均脱敏。
```

### 16.5 total_steps

```text
1. total_steps 表示逻辑步骤数；
2. step_events_count 表示实际 step_update 消息数；
3. DesktopSmokeTestSkill 如果 8 个逻辑步骤、16 条状态事件，应返回：
   - total_steps=8
   - step_events_count=16
```

### 16.6 Human Confirmation

```text
1. LOGIN_REQUIRED / PERMISSION_DENIED 可以触发 human_confirmation_required；
2. 后端 task 状态必须进入 WAITING_HUMAN_CONFIRMATION 或 SUSPENDED；
3. timeout_ms 默认为 120000；
4. 用户取消后 task 状态为 CANCELLED；
5. 超时后 task 状态为 FAILED，error.code=TIMEOUT；
6. 等待期间 Agent 不得继续自动执行该 task。
```

---

## 17. 最终输出要求

请完成代码修复后输出：

```text
1. 修改了哪些文件；
2. 每个文件修改了什么；
3. 是否仍遵守 Phase 5 边界；
4. 是否没有实现 Phase 6；
5. 运行了哪些测试；
6. 每条测试的结果；
7. 如仍失败，给出 error.code、error.detail 和下一步建议。
```

再次强调：

```text
本次只修 Phase 5。
不要实现加入会议。
不要实现创建会议。
不要实现预约会议。
不要输入会议码。
不要点击腾讯会议业务按钮。
不要使用 OCR。
不要使用固定坐标。
不要执行 UninstallString。
```

---

## 18. 参考依据

1. Microsoft 官方文档说明，Windows Installer 会将应用卸载相关属性写入 `HKEY_LOCAL_MACHINE\Software\Microsoft\Windows\CurrentVersion\Uninstall` 下的产品子键；本补丁使用该注册表区域进行“路径发现”，但严禁执行 `UninstallString`。

2. pywinauto 官方文档说明，pywinauto 用于 Windows GUI 自动化，支持 Win32 API backend 与 MS UI Automation backend；因此 Phase 5 以 UIA 为主、win32 为受控 fallback 的设计是合理的。

3. Microsoft UI Automation 官方文档说明，UI Automation 是 Windows 应用提供和消费 UI 程序化信息的可访问性框架，可用于自动化测试脚本与桌面 UI 交互；但实际应用中 CEF/Chromium 渲染的内部控件未必完全暴露，因此本补丁要求在 UIA/win32 均无法暴露控件时结构化报告，而不是使用 OCR 或坐标兜底。
