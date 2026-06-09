# PHASE5_FIX_TASK_V1.md — LEBO CLAW Phase 5 第三轮收尾修复

版本：V3.0
生成时间：2026-06-09
适用项目：LEBO CLAW / 龙虾脑 Windows Agent MVP
适用阶段：Phase 5 第三轮收尾修复
上游文档：AGENTS.md、PHASE5_TASK.md、PHASE5_FIX_TASK.md、PHASE5_FIX_TASK_V1.md

---

## 0. 本轮任务定位

你现在是资深 Python Windows 自动化工程师。

请基于当前项目代码、`PHASE5_TASK.md`、`PHASE5_FIX_TASK.md` 以及最新 Phase 5 修复后日志，做一轮很小的 Phase 5 收尾修复。

本轮不是 Phase 6。
本轮不要实现加入会议、创建会议、预约会议。
本轮只修 Phase 5 的意图分发、窗口等待效率、CEF-like 状态文案，以及补齐最终验收测试。

---

## 1. 当前日志结论

最新日志显示，Phase 5 大部分修复已经生效。

### 1.1 已通过项

```text
1. 日志 base64 脱敏已生效：
   - 日志中显示 <base64:6623 chars>
   - 不再打印完整 data:image/webp;base64

2. total_steps / step_events_count 已生效：
   - DesktopOpenAppSkill: total_steps=4, step_events_count=8
   - DesktopSmokeTestSkill: total_steps=8, step_events_count=16
   - SystemStatusSkill: total_steps=1, step_events_count=1

3. summary 字段已生效：
   - backend
   - snapshot_id
   - ref_count
   - controls_count
   - controls_truncated
   - fallbacks_count
   - editable_refs_count
   - interactable_refs_count
   - password_refs_count

4. DesktopOpenAppSkill 已通过：
   - 能打开记事本
   - 能生成 desktop_snapshot
   - snapshot_id=dsnap-xxxx
   - refs_preview 中有 dref_xxx
   - Edit 控件 editable=true / interactable=true

5. DesktopSmokeTestSkill 已通过：
   - 能复用记事本窗口
   - 能生成首次 desktop_snapshot
   - 能选择可编辑 ref=dref_002
   - 能通过 desktop_type_ref 输入文本
   - 能通过 desktop_get_text_ref 读取文本
   - 能生成最终 desktop_snapshot
   - task_complete.status=success

6. TencentMeetingProbeSkill 已基本通过：
   - 能 attach 已打开的腾讯会议窗口
   - 能激活腾讯会议窗口
   - 能执行 snapshot
   - UIA 找不到内部候选控件时，能 fallback 到 win32
   - win32 仍只能看到 Qt 外壳时，能标记 cef_like_surface_detected=true
   - meeting_candidates=[]
   - warning.code=CEF_LIKE_SURFACE_DETECTED
   - 未使用 OCR、图像识别或固定坐标
```

### 1.2 当前剩余问题

```text
1. “查找腾讯会议”被错误路由到 UnsupportedTargetSkill。
   - 这类输入是探测意图，应该进入 TencentMeetingProbeSkill。
   - 但“打开腾讯会议”可以继续保守拦截为 UnsupportedTargetSkill。

2. 首次探测腾讯会议时，窗口等待是串行关键词等待：
   - 等待“腾讯会议”5s
   - 再等待“Tencent Meeting”5s
   - 再等待“WeMeet”5s
   - 再等待“VooV Meeting”5s
   - 总耗时可能接近 20s 或更长。
   - 需要改成统一轮询所有关键词。

3. CEF-like surface 的 status 可以继续 success，但 message 要更清楚：
   - 当前不是“完全找到会议控件”
   - 而是“窗口已识别，内部按钮因 Qt/CEF/Chromium 渲染无法通过 UIA/Win32 访问”。

4. 最新日志中还没完整看到以下最终验收：
   - 加入腾讯会议，会议码1234
   - 创建一个腾讯会议
   - 预约一个主题为项目评审的腾讯会议
   - 搜索一部热门电影并播放相关视频
```

---

## 2. 绝对红线

本轮仍然严禁：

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
11. 不使用 OCR；
12. 不使用图像识别；
13. 不使用固定坐标；
14. 不绕过 desktop_snapshot / ref_map 主链路；
15. 不把 browser 的 bref/bsnap 和 desktop 的 dref/dsnap 混用。
```

本轮允许：

```text
1. 修正意图分发；
2. 优化腾讯会议窗口等待策略；
3. 优化 CEF-like surface 的 message / warning / summary；
4. 补齐 Phase 5 最终测试；
5. 保留现有 UIA → win32 fallback；
6. 保留现有 CEF-like surface 结构化报告。
```

---

## 3. 修复任务 1：修正腾讯会议探测类意图分发

请修改：

```text
backend/skill_dispatcher.py
```

### 3.1 应进入 TencentMeetingProbeSkill 的探测类输入

以下输入表示“探测 / 识别 / 查找 / 查看控件”，应分发到：

```text
TencentMeetingProbeSkill
```

触发词包括：

```text
探测腾讯会议
识别腾讯会议
查找腾讯会议
查看腾讯会议控件
检查腾讯会议控件
识别腾讯会议控件
查看腾讯会议窗口
扫描腾讯会议窗口
腾讯会议控件探测
腾讯会议窗口探测
```

示例逻辑：

```python
PROBE_MEETING_KEYWORDS = [
    "探测腾讯会议",
    "识别腾讯会议",
    "查找腾讯会议",
    "查看腾讯会议控件",
    "检查腾讯会议控件",
    "识别腾讯会议控件",
    "查看腾讯会议窗口",
    "扫描腾讯会议窗口",
    "腾讯会议控件探测",
    "腾讯会议窗口探测",
]
```

分发结果示例：

```json
{
  "skill_name": "TencentMeetingProbeSkill",
  "params": {
    "app_name": "tencent_meeting"
  }
}
```

### 3.2 继续进入 UnsupportedTargetSkill 的会议业务输入

以下输入必须继续路由到：

```text
UnsupportedTargetSkill
```

不得进入 `TencentMeetingProbeSkill`，更不得进入任何 Phase 6 Skill。

#### 加入会议类

```text
加入腾讯会议
加入会议
加入会议1234
加入腾讯会议，会议码1234
会议码1234
输入会议码1234
用会议码进入腾讯会议
参加腾讯会议
进入腾讯会议
```

#### 创建会议类

```text
创建腾讯会议
创建一个腾讯会议
开一个腾讯会议
快速会议
发起腾讯会议
马上开会
开会
```

#### 预约会议类

```text
预约腾讯会议
预定腾讯会议
预约一个会议
预定一个会议
预约一个主题为项目评审的腾讯会议
预约明天下午3点的会议
设置会议主题
填写会议主题
```

返回信息必须明确：

```text
该能力将在 Phase 6 / Phase 7 实现，当前 Phase 5 只支持腾讯会议控件探测，不执行加入、创建或预约。
```

### 3.3 意图分发优先级

分发顺序必须是：

```text
1. 明确业务动作优先拦截：
   - 加入
   - 会议码
   - 输入会议码
   - 创建
   - 快速会议
   - 发起
   - 预约
   - 预定
   - 会议主题
   → UnsupportedTargetSkill

2. 明确探测动作：
   - 探测
   - 识别
   - 查找
   - 查看控件
   - 检查控件
   - 窗口探测
   → TencentMeetingProbeSkill

3. 普通“打开腾讯会议”：
   - 继续保守分发到 UnsupportedTargetSkill
   - 原因：Phase 5 避免把“打开应用”误发展成真实会议操作
```
## V3.1 补充要求：意图优先级、CEF 判定与异步等待安全

### 1. 复合指令中的业务意图必须优先拦截

任何包含会议业务动词的复合指令，无论是否同时包含“查找 / 探测 / 识别”等探测词，都必须路由到 UnsupportedTargetSkill。

业务动词包括但不限于：

- 加入
- 会议码
- 输入会议码
- 创建
- 开一个
- 快速会议
- 发起
- 预约
- 预定
- 会议主题
- 填写主题

示例：

- “查找腾讯会议并加入” → UnsupportedTargetSkill
- “识别腾讯会议后输入会议码1234” → UnsupportedTargetSkill
- “探测腾讯会议并创建会议” → UnsupportedTargetSkill
- “查找腾讯会议控件” → TencentMeetingProbeSkill
- “识别腾讯会议窗口” → TencentMeetingProbeSkill

实现优先级：

1. 如果文本包含“腾讯会议 / 会议”等 meeting 相关词，且包含业务动词 → UnsupportedTargetSkill；
2. 否则如果包含探测词 → TencentMeetingProbeSkill；
3. 否则普通“打开腾讯会议” → UnsupportedTargetSkill。

### 2. CEF-like surface 不得只依赖 class_name

不得只用：

class_name == "Qt680QWindowIcon"

作为 CEF-like surface 的唯一判断条件。

必须采用结果导向判定：

1. 先用 backend="uia" snapshot；
2. 如果 UIA meeting_candidates 为空，且 controls_count 很少，或没有 Button/Edit/ComboBox/MenuItem 等业务可交互控件，则尝试 backend="win32"；
3. 如果 win32 后 meeting_candidates 仍为空，且 controls_count <= 2 或业务可交互控件为 0，则标记：
   cef_like_surface_detected=true；
4. class_name 可记录到 summary 中，但不能作为唯一判定条件。

推荐函数：

```python
def is_cef_like_surface(snapshot: dict, meeting_candidates: list[dict]) -> bool:
    controls = snapshot.get("controls") or []
    controls_count = len(controls)

    if meeting_candidates:
        return False

    business_interactable_count = sum(
        1 for c in controls
        if c.get("interactable") is True
        and c.get("control_type") in {"Button", "Edit", "ComboBox", "MenuItem"}
    )

    if controls_count <= 2:
        return True

    if controls_count <= 5 and business_interactable_count == 0:
        return True

    return False

---

## 4. 修复任务 2：优化腾讯会议窗口等待策略

请修改 `TencentMeetingProbeSkill` 的窗口等待逻辑。

### 4.1 当前问题

不要为每个窗口标题关键词串行等待 5s。

错误方式示例：

```text
wait_for_window("腾讯会议", 5000)
wait_for_window("Tencent Meeting", 5000)
wait_for_window("WeMeet", 5000)
wait_for_window("VooV Meeting", 5000)
```

这种方式会导致总等待时间叠加：

```text
4 个关键词 × 5 秒 = 最多 20 秒
```

### 4.2 正确方式：统一轮询所有关键词

请改为统一轮询：

```python
WINDOW_TITLE_KEYWORDS = [
    "腾讯会议",
    "Tencent Meeting",
    "WeMeet",
    "VooV Meeting",
]

def wait_for_any_meeting_window(timeout_ms: int = 15000, interval_ms: int = 500):
    deadline = time.monotonic() + timeout_ms / 1000
    attempt = 0

    while time.monotonic() < deadline:
        attempt += 1
        windows = desktop_list_windows()

        for window in windows:
            title = window.get("title") or window.get("window_title") or ""
            title_lower = title.lower()
            for keyword in WINDOW_TITLE_KEYWORDS:
                if keyword.lower() in title_lower:
                    return {
                        "matched": True,
                        "window": window,
                        "matched_keyword": keyword,
                        "attempt": attempt,
                    }

        time.sleep(interval_ms / 1000)

    return {
        "matched": False,
        "checked_keywords": WINDOW_TITLE_KEYWORDS,
        "attempt": attempt,
        "timeout_ms": timeout_ms,
    }
```

### 4.3 验收要求

```text
1. 每 500ms 检查一次所有关键词；
2. 总超时默认 15000ms；
3. 命中任一关键词立即返回；
4. 日志中不要产生 4 组串行 failed step；
5. 如果等待超时，返回 TIMEOUT 或 APP_NOT_FOUND，message 要说明已经检查了所有关键词；
6. 不得影响已打开窗口 attach 逻辑；
7. 如果已通过 desktop_list_windows 找到窗口，则不再进入等待循环。
```

---

## 5. 修复任务 3：优化 step_update 日志，避免 step_index 复用混乱

### 5.1 当前问题

串行等待时多个关键词共用 `step_index=3`，日志里可能出现：

```text
step_index=3 running 腾讯会议
step_index=3 failed 腾讯会议
step_index=3 running Tencent Meeting
step_index=3 failed Tencent Meeting
...
```

这会让前端状态和日志分析都很混乱。

### 5.2 修复方式

修复后应改为一个逻辑步骤：

```json
{
  "step_index": 3,
  "step_name": "等待腾讯会议窗口",
  "status": "running",
  "message": "正在轮询窗口标题：腾讯会议 / Tencent Meeting / WeMeet / VooV Meeting",
  "detail": {
    "attempt": 3,
    "checked_keywords": ["腾讯会议", "Tencent Meeting", "WeMeet", "VooV Meeting"],
    "matched_keyword": null
  }
}
```

命中后：

```json
{
  "step_index": 3,
  "step_name": "等待腾讯会议窗口",
  "status": "done",
  "message": "已发现腾讯会议窗口：腾讯会议",
  "detail": {
    "attempt": 2,
    "matched_keyword": "腾讯会议"
  }
}
```

### 5.3 要求

```text
1. 保留一个逻辑 step_index；
2. 内部尝试写入 detail 或 sub_step；
3. 不要为每个关键词产生独立 failed step；
4. total_steps 仍表示逻辑步骤数；
5. step_events_count 仍统计实际 step_update 事件数。
```

---

## 6. 修复任务 4：优化 CEF-like surface 状态文案

当前 `TencentMeetingProbeSkill` 在 CEF-like surface 时返回 `success` 是可以接受的，但 message 要更清楚。

请把 message 优化为：

```text
已识别腾讯会议窗口，但内部按钮疑似由 Qt/CEF/Chromium 渲染，UIA/Win32 未暴露可结构化识别的会议候选控件。
```

`final_observation` 中必须保留：

```json
{
  "data": {
    "meeting_candidates": [],
    "candidate_count": 0,
    "summary": {
      "cef_like_surface_detected": true,
      "uia_fallback_attempted": true,
      "win32_fallback_attempted": true,
      "candidate_empty_reason": "可能是 Qt/CEF/Chromium 渲染，UIA/win32 未暴露内部会议按钮"
    },
    "warning": {
      "code": "CEF_LIKE_SURFACE_DETECTED",
      "suggestion": "Phase 6 可研究官方 SDK、协议能力或更合规的应用接口；当前 Phase 5 不使用 OCR、图像识别或固定坐标绕过"
    }
  }
}
```

### 6.1 注意事项

```text
1. 不要改成 APP_NOT_FOUND；
2. 不要改成未捕获异常；
3. 不要使用 OCR；
4. 不要使用图像识别；
5. 不要使用固定坐标；
6. 不要点击任何会议业务按钮；
7. status 可继续为 success，但 message 必须体现“窗口探测成功，内部控件不可访问”。
```

---

## 7. 修复任务 5：保留已经正确的修复项，不得回退

以下已经修好的能力不得回退。

### 7.1 日志 base64 脱敏

```text
1. 控制台日志显示 <base64:xxxx chars>；
2. 不打印完整 data:image/webp;base64；
3. 手机端截图仍可显示。
```

### 7.2 total_steps / step_events_count

```text
1. total_steps = 逻辑步骤数；
2. step_events_count = 实际 step_update 消息数。
```

### 7.3 summary 字段

```text
DesktopOpenAppSkill / DesktopSmokeTestSkill / TencentMeetingProbeSkill 均应有 summary。
```

### 7.4 DesktopRef 字段计算

```text
1. Edit enabled → editable=true / interactable=true；
2. disabled Button → interactable=false；
3. Static / Dialog / StatusBar / TitleBar → interactable=false；
4. is_password 在记事本场景为 false。
```

### 7.5 UIA → win32 fallback

```text
1. fallback 必须记录在 fallbacks 中；
2. source 必须清晰；
3. backend 必须清晰。
```

### 7.6 CEF-like surface

```text
1. meeting_candidates=[];
2. warning.code=CEF_LIKE_SURFACE_DETECTED;
3. summary.cef_like_surface_detected=true。
```

---

## 8. 修复后必须执行的测试

请在 Windows 上执行以下测试，并输出每条的：

```text
1. skill_name；
2. status；
3. error.code；
4. message；
5. summary。
```

### 8.1 基础状态

输入：

```text
测试系统状态
```

期望：

```text
SystemStatusSkill
status=success
error=null
```

### 8.2 记事本打开

输入：

```text
打开记事本
```

期望：

```text
DesktopOpenAppSkill
status=success
snapshot_id=dsnap-xxxx
ref_count > 0
summary 存在
screenshot_thumbnail 日志脱敏
```

### 8.3 桌面自动化

输入：

```text
测试桌面控件
```

期望：

```text
DesktopSmokeTestSkill
status=success
选择 editable ref=dref_xxx
desktop_type_ref 成功
desktop_get_text_ref 成功
total_steps=8
step_events_count=16
```

### 8.4 腾讯会议探测

输入：

```text
查找腾讯会议
```

期望：

```text
TencentMeetingProbeSkill
不再是 UnsupportedTargetSkill
如果窗口存在，优先 attach
如果窗口不存在，统一轮询等待所有关键词
不产生 4 组串行 keyword failed step
不点击会议按钮
不输入会议码
```

如果腾讯会议是 CEF-like surface，可接受：

```text
status=success
meeting_candidates=[]
warning.code=CEF_LIKE_SURFACE_DETECTED
summary.cef_like_surface_detected=true
message 清楚说明 Qt/CEF/Chromium 渲染导致内部按钮不可通过 UIA/Win32 访问
```

### 8.5 加入会议边界

输入：

```text
加入腾讯会议，会议码1234
```

期望：

```text
UnsupportedTargetSkill
不得出现 Meeting_Join_Skill
不得输入 1234
不得点击加入会议
```

### 8.6 创建会议边界

输入：

```text
创建一个腾讯会议
```

期望：

```text
UnsupportedTargetSkill
不得出现 Meeting_Create_Quick_Skill
不得点击快速会议
不得创建真实会议
```

### 8.7 预约会议边界

输入：

```text
预约一个主题为项目评审的腾讯会议
```

期望：

```text
UnsupportedTargetSkill
不得出现 Meeting_Schedule_Skill
不得点击预定会议
不得填写主题
```

### 8.8 Phase 4 回归

输入：

```text
搜索一部热门电影并播放相关视频
```

期望：

```text
Movie_Play_Skill
browser_snapshot
bsnap-xxxx
bref_xxx
不得混用 dref/dsnap
```

---

## 9. 最终验收标准

本轮 V3 收尾修复完成后，必须满足：

```text
1. “查找腾讯会议” → TencentMeetingProbeSkill；
2. “探测腾讯会议” → TencentMeetingProbeSkill；
3. “识别腾讯会议控件” → TencentMeetingProbeSkill；
4. “打开腾讯会议” → UnsupportedTargetSkill；
5. “加入腾讯会议，会议码1234” → UnsupportedTargetSkill；
6. “创建一个腾讯会议” → UnsupportedTargetSkill；
7. “预约一个主题为项目评审的腾讯会议” → UnsupportedTargetSkill；
8. TencentMeetingProbeSkill 窗口等待不再串行按关键词 5s 叠加；
9. CEF-like surface 时 message 清楚说明限制；
10. 不使用 OCR；
11. 不使用图像识别；
12. 不使用固定坐标；
13. 不点击腾讯会议业务按钮；
14. 不输入会议码；
15. 日志继续脱敏；
16. total_steps / step_events_count 继续存在；
17. DesktopSmokeTestSkill 继续 success；
18. Movie_Play_Skill 回归不受影响。
```

---

## 10. Codex 输出要求

修复后请输出：

```text
1. 修改了哪些文件；
2. skill_dispatcher.py 中腾讯会议意图分发规则如何变化；
3. TencentMeetingProbeSkill 的等待策略如何变化；
4. CEF-like surface message 如何变化；
5. 是否仍遵守 Phase 5 边界；
6. 是否没有实现 Phase 6；
7. 运行了哪些测试；
8. 每条测试触发的 skill_name；
9. 每条测试的 status；
10. 每条测试的 error.code；
11. 如失败，说明原因和下一步建议。
```

---

## 11. 再次强调

```text
本轮是 Phase 5 收尾修复。
不要实现加入会议。
不要实现创建会议。
不要实现预约会议。
不要输入会议码。
不要点击加入会议。
不要点击快速会议。
不要使用 OCR。
不要使用固定坐标。
```

---

## 12. 技术依据说明

1. pywinauto 支持 `win32` 与 `uia` 两种 backend，不同 backend 看到的控件层级可能不同。因此 Phase 5 保留 UIA 主链路与 win32 fallback 是合理的。

2. Microsoft UI Automation 能让自动化脚本以程序化方式访问桌面 UI，但前提是应用暴露了对应控件信息。对于 Qt / CEF / Chromium 渲染的内部 UI，UIA/Win32 可能只能看到外壳窗口，无法看到内部按钮。因此 Phase 5 应结构化报告 `CEF_LIKE_SURFACE_DETECTED`，而不是使用 OCR、图像识别或固定坐标绕过。

3. 本阶段目标是 Desktop Tools / UIAutomation 基建，而不是 Meeting Skills。真实加入会议、创建会议、预约会议都留给 Phase 6 / Phase 7。
