from __future__ import annotations

import pathlib
import sys
import unittest
from unittest.mock import patch


ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / "agent"
BACKEND_DIR = ROOT / "backend"
for path in (AGENT_DIR, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from intent_parser import extract_meeting_code as backend_extract_code
from intent_parser import mask_meeting_code as backend_mask_code
from intent_parser import validate_meeting_code as backend_validate_code
from logger_utils import SensitiveDataFilter
from logger_utils import log_event
from skill_dispatcher import build_skill_call
from skills.meeting_common import (
    CREATE_ENTRY_KEYWORDS,
    DISPLAY_NAME_INPUT_KEYWORDS,
    FINAL_JOIN_KEYWORDS,
    JOIN_ENTRY_KEYWORDS,
    MEETING_CODE_INPUT_KEYWORDS,
    PRE_MEETING_SETTING_KEYWORDS,
    build_meeting_candidates,
    build_summary,
    detect_abnormal_meeting_snapshot,
    detect_current_meeting_page,
    detect_pre_meeting_settings,
    detect_url_scheme_protocol_dialog,
    mask_meeting_code,
    sanitize_display_name,
    select_display_name_input_ref,
    select_edit_ref_by_keywords,
    select_interactable_ref_by_keywords,
    validate_meeting_code,
)
from session_manager import SessionManager
from tools.desktop import desktop_url_scheme
from tools.desktop.desktop_url_scheme import build_registered_meeting_url, build_safe_meeting_url, infer_meeting_url_action, is_safe_meeting_url, launch_meeting_url_scheme, mask_meeting_url, probe_url_scheme_registered, sanitize_display_name as sanitize_url_name
from tools.desktop.desktop_verify import _classify_meeting_state, _meeting_state_result
from tools.tool_result import ToolResult
from core import AgentCore


class Phase6StaticTests(unittest.TestCase):
    def test_extract_meeting_code_formats(self) -> None:
        cases = {
            "加入腾讯会议，会议码1234": "1234",
            "加入会议 1234": "1234",
            "会议号：123-456-789": "123456789",
            "会议 ID 123456": "123456",
            "腾讯会议号是 123 456 789": "123456789",
            "进入腾讯会议 123456789": "123456789",
            "meeting id 123456789": "123456789",
            "meeting code 123456789": "123456789",
        }
        for text, expected in cases.items():
            self.assertEqual(backend_extract_code(text), expected)

    def test_validate_meeting_code_demo_width(self) -> None:
        self.assertEqual(backend_validate_code("123")[0], False)
        self.assertEqual(backend_validate_code("1234"), (True, "MEETING_CODE_TOO_SHORT"))
        self.assertEqual(backend_validate_code("123456"), (True, None))
        self.assertEqual(backend_validate_code("1234567890123"), (True, "MEETING_CODE_TOO_LONG"))
        self.assertEqual(backend_validate_code("1234567890123456")[0], False)
        self.assertEqual(backend_validate_code("<meeting_code:6 digits>")[0], False)
        self.assertEqual(backend_validate_code("abc123456")[0], False)
        self.assertEqual(validate_meeting_code("1234"), (True, "MEETING_CODE_TOO_SHORT"))
        self.assertEqual(validate_meeting_code("<meeting_code:6 digits>")[0], False)
        self.assertEqual(validate_meeting_code("abc123456")[0], False)
        join_text = (AGENT_DIR / "skills" / "meeting_join_skill.py").read_text(encoding="utf-8")
        self.assertIn("INVALID_MEETING_CODE_SANITIZED_PARAM", join_text)

    def test_meeting_code_masking(self) -> None:
        self.assertEqual(mask_meeting_code("1234"), "<meeting_code:4 digits>")
        self.assertEqual(backend_mask_code("123-456-789"), "<meeting_code:9 digits>")
        safe = SensitiveDataFilter.sanitize({"raw_user_text": "加入会议 1234", "meeting_code": "1234"})
        self.assertEqual(safe["raw_user_text"], "加入会议 <meeting_code:4 digits>")
        self.assertEqual(safe["meeting_code"], "<meeting_code:4 digits>")
        already_masked = SensitiveDataFilter.sanitize({"meeting_code_masked": "<meeting_code:9 digits>"})
        self.assertEqual(already_masked["meeting_code_masked"], "<meeting_code:9 digits>")

    def test_log_event_does_not_mutate_real_payload(self) -> None:
        payload = {"params": {"meeting_code": "123456"}, "raw_user_text": "加入会议 123456"}
        with patch("builtins.print"):
            log_event("[test]", payload)
        self.assertEqual(payload["params"]["meeting_code"], "123456")
        self.assertEqual(payload["raw_user_text"], "加入会议 123456")

    def test_skill_dispatcher_phase6(self) -> None:
        expectations = {
            "加入腾讯会议，会议码1234": "Meeting_Join_Skill",
            "加入会议 1234": "Meeting_Join_Skill",
            "会议码1234": "Meeting_Join_Skill",
            "加入会议，会议号是123456": "Meeting_Join_Skill",
            "创建一个腾讯会议": "Meeting_Create_Quick_Skill",
            "创建腾讯会议": "Meeting_Create_Quick_Skill",
            "快速会议": "Meeting_Create_Quick_Skill",
            "快速腾讯会议": "Meeting_Create_Quick_Skill",
            "发起快速会议": "Meeting_Create_Quick_Skill",
            "发起腾讯会议": "Meeting_Create_Quick_Skill",
            "开一个腾讯会议": "Meeting_Create_Quick_Skill",
            "开会": "Meeting_Create_Quick_Skill",
            "发起会议": "Meeting_Create_Quick_Skill",
            "打开腾讯会议": "TencentMeetingProbeSkill",
            "搜索腾讯会议": "TencentMeetingProbeSkill",
            "查找腾讯会议": "TencentMeetingProbeSkill",
            "检测腾讯会议": "TencentMeetingProbeSkill",
            "预约一个主题为项目评审的腾讯会议": "UnsupportedTargetSkill",
            "创建一个明天上午10点的腾讯会议": "UnsupportedTargetSkill",
            "安排腾讯会议": "UnsupportedTargetSkill",
            "搜索一部热门电影并播放相关视频": "Movie_Play_Skill",
        }
        for text, expected in expectations.items():
            payload = build_skill_call("task-test", text)
            self.assertEqual(payload["skill_name"], expected)
        join_payload = build_skill_call("task-test", "加入腾讯会议，会议码1234")
        self.assertEqual(join_payload["params"]["meeting_code"], "1234")
        self.assertEqual(join_payload["params"]["warning"], "MEETING_CODE_TOO_SHORT")
        self.assertEqual(join_payload["timeout_ms"], 360000)
        join_payload = build_skill_call("task-test", "加入会议，会议号是123456")
        self.assertEqual(join_payload["params"]["meeting_code"], "123456")
        self.assertNotEqual(join_payload["params"]["meeting_code"], "<meeting_code:6 digits>")
        create_payload = build_skill_call("task-test", "快速腾讯会议")
        self.assertEqual(create_payload["skill_name"], "Meeting_Create_Quick_Skill")
        self.assertEqual(create_payload["timeout_ms"], 360000)

    def test_skill_dispatcher_meeting_business_priority_over_probe(self) -> None:
        expectations = {
            "搜索腾讯会议并加入，会议码1234": "Meeting_Join_Skill",
            "检测腾讯会议后输入会议码1234": "Meeting_Join_Skill",
            "查看控件后创建一个腾讯会议": "Meeting_Create_Quick_Skill",
            "搜索腾讯会议后快速会议": "Meeting_Create_Quick_Skill",
            "识别腾讯会议后预约一个主题为项目评审的会议": "UnsupportedTargetSkill",
        }
        for text, expected in expectations.items():
            with self.subTest(text=text):
                payload = build_skill_call("task-test", text)
                self.assertEqual(payload["skill_name"], expected)
                if expected == "UnsupportedTargetSkill":
                    self.assertEqual(payload["params"]["target"], "meeting_schedule")

    def test_ref_selectors(self) -> None:
        desktop = {
            "desktop": {
                "controls": [
                    _control("d1", "预约会议", "Button"),
                    _control("d2", "加入会议", "Button"),
                    _control("d3", "会议号", "Edit", editable=True, interactable=True),
                    _control("d4", "快速会议", "Button"),
                ]
            }
        }
        self.assertEqual(select_interactable_ref_by_keywords(desktop, JOIN_ENTRY_KEYWORDS)["ref"], "d2")
        self.assertEqual(select_interactable_ref_by_keywords(desktop, CREATE_ENTRY_KEYWORDS)["ref"], "d4")
        self.assertEqual(select_edit_ref_by_keywords(desktop, MEETING_CODE_INPUT_KEYWORDS)["ref"], "d3")
        candidates = build_meeting_candidates(desktop["desktop"])
        self.assertEqual({item["candidate_type"] for item in candidates}, {"join_meeting", "quick_meeting", "meeting_code_input"})

    def test_display_name_input_detection(self) -> None:
        desktop = {"desktop": {"controls": [_control("d5", DISPLAY_NAME_INPUT_KEYWORDS[1], "Edit", editable=True, interactable=True)]}}
        self.assertEqual(select_display_name_input_ref(desktop)["ref"], "d5")
        self.assertEqual(sanitize_display_name("LEBO Test-01"), "LEBO Test-01")
        self.assertIsNone(sanitize_display_name("token=secret"))

    def test_pre_meeting_setting_detection(self) -> None:
        desktop = {"desktop": {"controls": [_control("d6", PRE_MEETING_SETTING_KEYWORDS[2], "Text"), _control("d7", FINAL_JOIN_KEYWORDS[1], "Button")]}}
        self.assertTrue(detect_pre_meeting_settings(desktop))

    def test_verify_meeting_entered_classifier(self) -> None:
        self.assertEqual(_classify_meeting_state({"desktop": {"controls": [_control("d8", "离开会议", "Button")]}}), "JOINED")
        self.assertEqual(_classify_meeting_state({"desktop": {"controls": [_control("d9", "等待主持人", "Text")]}}), "WAITING_ROOM")
        self.assertEqual(_classify_meeting_state({"desktop": {"controls": [_control("d10", "会议号不存在", "Text")]}}), "INVALID_MEETING_CODE")
        self.assertEqual(_classify_meeting_state({"desktop": {"controls": [_control("d11", "会议密码", "Edit", editable=True)]}}), "MEETING_PASSWORD_REQUIRED")
        unknown = _meeting_state_result("UNKNOWN", ToolResult("success", "snapshot", data={"desktop": {"controls": []}}), 1)
        self.assertEqual(unknown.status, "failed")
        self.assertEqual(unknown.error["code"], "UNKNOWN_MEETING_STATE")

    def test_url_scheme_safety(self) -> None:
        url = build_safe_meeting_url("join", meeting_code="1234", display_name="LEBO Test")
        self.assertTrue(url.startswith("wemeetapp://"))
        self.assertIn("meeting_code=1234", url)
        self.assertTrue(is_safe_meeting_url(url))
        self.assertEqual(infer_meeting_url_action(url), "join")
        self.assertIn("meeting_code=<masked>", mask_meeting_url(url))
        quick_url = build_safe_meeting_url("quick")
        self.assertEqual(infer_meeting_url_action(quick_url), "quick")
        self.assertFalse(is_safe_meeting_url("https://example.com/?meeting_code=1234"))
        self.assertFalse(is_safe_meeting_url("wemeetapp://page/meeting/join?password=1234"))
        self.assertEqual(sanitize_url_name("张三 Test-1"), "张三 Test-1")
        with self.assertRaises(ValueError):
            build_safe_meeting_url("join", meeting_code="123")
        self.assertFalse(probe_url_scheme_registered("not-a-meeting-scheme"))
        with patch.object(desktop_url_scheme, "probe_url_scheme_registered", return_value=False):
            registered_url, probe = build_registered_meeting_url("quick")
        self.assertIsNone(registered_url)
        self.assertEqual(probe["registered_schemes"], [])

    def test_unregistered_url_scheme_is_blocked_before_startfile(self) -> None:
        import asyncio

        with patch.object(desktop_url_scheme, "probe_url_scheme_registered", return_value=False):
            result = asyncio.run(launch_meeting_url_scheme("wemeetapp://page/meeting/quick"))
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.error["code"], "URL_SCHEME_NOT_REGISTERED")
        self.assertFalse(result.data["url_scheme"]["launched"])

    def test_windows_protocol_dialog_detection(self) -> None:
        snapshot_data = {"desktop": {"controls": [_control("d12", "需要使用新应用以打开此 wemeetapp 链接", "Text"), _control("d13", "在 Microsoft Store 中查找应用", "Button")]}}
        error = detect_url_scheme_protocol_dialog(snapshot_data)
        self.assertIsNotNone(error)
        self.assertEqual(error["code"], "URL_SCHEME_NOT_REGISTERED")

    def test_session_manager_busy_task_guard(self) -> None:
        manager = SessionManager()
        self.assertIsNone(manager.get_busy_task())
        task = manager.create_task("创建一个腾讯会议")
        manager.update_task(task["task_id"], "WAITING_HUMAN_CONFIRMATION", message="等待人工确认")
        busy = manager.get_busy_task()
        self.assertIsNotNone(busy)
        self.assertEqual(busy["task_id"], task["task_id"])
        manager.update_task(task["task_id"], "CANCELLING", message="等待 Agent 取消确认")
        self.assertEqual(manager.get_busy_task()["task_id"], task["task_id"])

    def test_meeting_skill_timeout_covers_human_confirmation(self) -> None:
        core = AgentCore()
        join_timeout = core._task_timeout_seconds({"timeout_ms": 360000}, "Meeting_Join_Skill")
        create_timeout = core._task_timeout_seconds({"timeout_ms": 360000}, "Meeting_Create_Quick_Skill")
        self.assertGreaterEqual(join_timeout, 360)
        self.assertGreaterEqual(create_timeout, 360)

    def test_gateway_idle_reconcile_clears_stale_busy_task(self) -> None:
        import asyncio
        import gateway

        task = gateway.session_manager.create_task("加入腾讯会议，会议码1234")
        gateway.session_manager.update_task(task["task_id"], "RUNNING", message="正在执行")
        gateway.gateway_state.agent_ws = object()
        gateway.gateway_state.agent_status = "executing"
        gateway.gateway_state.agent_reported_status = "idle"
        gateway.gateway_state.agent_reported_task_id = None
        gateway.gateway_state.current_task_id = task["task_id"]

        try:
            asyncio.run(gateway.reconcile_idle_agent_state("unit_test"))
            updated = gateway.session_manager.get_task(task["task_id"])
            self.assertEqual(updated["status"], "FAILED")
            self.assertIsNone(gateway.session_manager.get_busy_task())
            self.assertIsNone(gateway.gateway_state.current_task_id)
            self.assertEqual(updated["events"][-1]["final_observation"]["error"]["code"], "AGENT_IDLE_STALE_TASK")
        finally:
            gateway.gateway_state.agent_ws = None
            gateway.gateway_state.agent_status = "offline"
            gateway.gateway_state.agent_reported_status = "offline"
            gateway.gateway_state.agent_reported_task_id = None
            gateway.gateway_state.current_task_id = None

    def test_human_confirmation_resume_points_are_present(self) -> None:
        join_text = (AGENT_DIR / "skills" / "meeting_join_skill.py").read_text(encoding="utf-8")
        create_text = (AGENT_DIR / "skills" / "meeting_create_quick_skill.py").read_text(encoding="utf-8")
        for token in ("AFTER_LOGIN_CHECK", "AFTER_CLICK_JOIN_MEETING", "AFTER_TYPE_MEETING_CODE", "AFTER_DISPLAY_NAME_INPUT", "AFTER_PRE_MEETING_SETTING", "AFTER_PERMISSION_CONFIRM"):
            self.assertIn(token, join_text)
        for token in ("AFTER_LOGIN_CHECK", "AFTER_CLICK_QUICK_MEETING", "AFTER_PRE_MEETING_SETTING", "AFTER_PERMISSION_CONFIRM", "SNAPSHOT_MAIN_WINDOW"):
            self.assertIn(token, create_text)
        self.assertIn("_resume_after_human", join_text)
        self.assertNotIn("用户已接管处理，腾讯会议加入流程暂停在人工确认后", join_text)
        self.assertNotIn('state_name in {"JOINED", "WAITING_ROOM", "PRE_MEETING_SETTING", "UNKNOWN"}', join_text)
        self.assertIn("CREATE_NOT_VERIFIED", create_text)
        self.assertNotIn('state_name in {"JOINED", "PRE_MEETING_SETTING", "UNKNOWN"}', create_text)
        self.assertIn("用户处理后已检测到腾讯会议会议中或等候室", join_text)
        self.assertIn("已打开腾讯会议，但内部按钮未暴露给 UIA/Win32，无法自动点击“快速会议”", create_text)
        self.assertIn("已收到人工确认，正在重新定位腾讯会议窗口", join_text)
        self.assertIn("ensure_tencent_meeting_ready(timeout_ms=10000)", join_text)
        self.assertIn("MEETING_WINDOW_HANDLE_INVALID", join_text)
        self.assertIn("RESUME_SNAPSHOT_TIMEOUT", join_text)
        self.assertIn("VERIFY_MANUAL_COMPLETION", join_text)
        self.assertIn("_manual_completion_required", join_text)
        self.assertIn("_verify_manual_completion", join_text)

    def test_phase6_manual_completion_event_is_supported(self) -> None:
        common_text = (AGENT_DIR / "skills" / "meeting_common.py").read_text(encoding="utf-8")
        gateway_text = (ROOT / "backend" / "gateway.py").read_text(encoding="utf-8")
        frontend_text = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertIn("manual_completion_required", common_text)
        self.assertIn("manual_completion_required", gateway_text)
        self.assertIn("manual_completion_required", frontend_text)
        self.assertIn("我已手动完成，验证结果", common_text)
        self.assertIn("当前界面超出 Phase 6 可控 Skill 边界", frontend_text)

    def test_desktop_snapshot_rejects_invalid_window_shell(self) -> None:
        snapshot_text = (AGENT_DIR / "tools" / "desktop" / "desktop_snapshot.py").read_text(encoding="utf-8")
        self.assertIn("InvalidWindowHandle", snapshot_text)
        self.assertIn("WINDOW_HANDLE_INVALID", snapshot_text)
        self.assertIn("目标窗口句柄已失效", snapshot_text)

    def test_human_response_is_idempotent(self) -> None:
        app_text = (ROOT / "backend" / "app.py").read_text(encoding="utf-8")
        frontend_text = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertIn('task.get("status") != "WAITING_HUMAN_CONFIRMATION"', app_text)
        self.assertIn("当前任务不在等待人工确认状态，已忽略重复操作", app_text)
        self.assertIn("card.dataset.submitted", frontend_text)

    def test_frontend_human_confirmation_copy_is_explicit(self) -> None:
        frontend_text = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertIn("等待你在电脑端处理", frontend_text)
        self.assertIn("不是失败，也不是卡住", frontend_text)
        self.assertIn("取消请求已发送，正在释放任务", (ROOT / "backend" / "app.py").read_text(encoding="utf-8"))

    def test_meeting_snapshot_page_and_inferred_candidates(self) -> None:
        desktop = {
            "backend": "uia",
            "snapshot_id": "dsnap-home",
            "controls": [
                _control("d1", "", "Pane", interactable=False, class_name="NXQtDraggableArea", tree_path=[0, 1], bounding_box={"x": 100, "y": 100, "w": 180, "h": 80}),
                _control("d2", "加入会议", "Text", interactable=False, class_name="NXQtText", tree_path=[0, 1, 0], bounding_box={"x": 120, "y": 120, "w": 80, "h": 24}),
                _control("d3", "", "Pane", interactable=False, class_name="NXQtDraggableArea", tree_path=[0, 2], bounding_box={"x": 300, "y": 100, "w": 180, "h": 80}),
                _control("d4", "快速会议", "Text", interactable=False, class_name="NXQtText", tree_path=[0, 2, 0], bounding_box={"x": 320, "y": 120, "w": 80, "h": 24}),
                _control("d5", "", "Pane", auto_id="QApplication.wemeet://page/home", interactable=False, class_name="NXQtWindow", tree_path=[0], bounding_box={"x": 0, "y": 0, "w": 800, "h": 600}),
            ],
        }
        self.assertEqual(detect_current_meeting_page(desktop), "home")
        candidates = build_meeting_candidates(desktop)
        self.assertEqual({item["candidate_type"] for item in candidates}, {"join_meeting", "quick_meeting"})
        self.assertTrue(all(item["candidate_source"] == "control_tree_inferred" for item in candidates))
        summary = build_summary({**desktop, "meeting_candidates": candidates, "current_page": "home"})
        self.assertEqual(summary["current_page"], "home")
        self.assertEqual(summary["candidate_count"], 2)
        self.assertFalse(summary["snapshot_retry_attempted"])
        self.assertIsNone(summary["snapshot_retry_reason"])
        self.assertIsNone(summary["first_ref_count"])
        self.assertIsNone(summary["second_ref_count"])
        self.assertFalse(summary["used_retry_snapshot"])

    def test_meeting_snapshot_retry_summary_is_preserved(self) -> None:
        summary = build_summary(
            {
                "backend": "uia",
                "snapshot_id": "dsnap-retry",
                "ref_count": 1,
                "controls": [_control("d1", "", "Window", interactable=True, class_name="Qt680QWindowIcon")],
                "meeting_candidates": [],
                "snapshot_retry": {
                    "snapshot_retry_attempted": True,
                    "snapshot_retry_reason": "qt_surface_initially_only_one_control",
                    "first_ref_count": 1,
                    "second_ref_count": 1,
                    "used_retry_snapshot": False,
                },
            }
        )
        self.assertTrue(summary["snapshot_retry_attempted"])
        self.assertEqual(summary["snapshot_retry_reason"], "qt_surface_initially_only_one_control")
        self.assertEqual(summary["first_ref_count"], 1)
        self.assertEqual(summary["second_ref_count"], 1)
        self.assertFalse(summary["used_retry_snapshot"])
        self.assertTrue(summary["cef_like_surface_detected"])

    def test_meeting_snapshot_retry_summary_from_win32_qt_shell(self) -> None:
        summary = build_summary(
            {
                "backend": "win32",
                "snapshot_id": "dsnap-retry",
                "ref_count": 1,
                "controls": [_control("d1", "腾讯会议", "Qt680QWindowIcon", interactable=False, class_name="Qt680QWindowIcon")],
                "meeting_candidates": [],
                "fallbacks": [{"from": "uia", "to": "win32", "reason": "meeting controls not exposed in uia"}],
                "snapshot_retry": {
                    "snapshot_retry_attempted": True,
                    "snapshot_retry_reason": "qt_surface_initially_only_one_control",
                    "first_ref_count": 1,
                    "second_ref_count": 1,
                    "used_retry_snapshot": False,
                    "first_screenshot_chars": 1239,
                    "second_screenshot_chars": 20255,
                },
            }
        )
        self.assertTrue(summary["snapshot_retry_attempted"])
        self.assertEqual(summary["first_ref_count"], 1)
        self.assertEqual(summary["second_ref_count"], 1)
        self.assertEqual(summary["first_screenshot_chars"], 1239)
        self.assertEqual(summary["second_screenshot_chars"], 20255)
        self.assertTrue(summary["cef_like_surface_detected"])

    def test_abnormal_meeting_snapshot_detects_tiny_thumbnail_shell(self) -> None:
        result = ToolResult(
            "success",
            "snapshot",
            data={
                "desktop": {
                    "backend": "win32",
                    "snapshot_id": "dsnap-small",
                    "ref_count": 1,
                    "controls": [_control("d1", "腾讯会议", "Qt680QWindowIcon", interactable=False, class_name="Qt680QWindowIcon")],
                    "meeting_candidates": [],
                    "summary": {
                        "business_controls_not_exposed": True,
                    },
                }
            },
            observation={"screenshot_thumbnail": "x" * 1239},
        )
        self.assertTrue(detect_abnormal_meeting_snapshot(result))

    def test_no_forbidden_phase6_automation(self) -> None:
        forbidden = ("desktop_find_control(", "shell=True", "pytesseract", "easyocr", "cv2.matchTemplate", "pyautogui.click")
        offenders: list[str] = []
        for path in (AGENT_DIR / "skills").glob("*.py"):
            text = _strip_comments(path.read_text(encoding="utf-8"))
            for token in forbidden:
                if token in text:
                    offenders.append(f"{path.name}:{token}")
        self.assertEqual(offenders, [])

    def test_meeting_common_does_not_block_event_loop_with_time_sleep(self) -> None:
        text = _strip_comments((AGENT_DIR / "skills" / "meeting_common.py").read_text(encoding="utf-8"))
        self.assertNotIn("time.sleep(", text)

    def test_unsupported_target_uses_phase6_current_copy(self) -> None:
        text = (AGENT_DIR / "skills" / "unsupported_target_skill.py").read_text(encoding="utf-8")
        self.assertNotIn("当前 Phase 5 只支持腾讯会议控件探测", text)
        self.assertIn("当前 Phase 6 可尝试", text)


def _control(
    ref: str,
    name: str,
    control_type: str,
    editable: bool = False,
    interactable: bool = True,
    *,
    auto_id: str = "",
    class_name: str | None = None,
    tree_path: list[int] | None = None,
    bounding_box: dict | None = None,
) -> dict:
    return {
        "ref": ref,
        "snapshot_id": "dsnap-0001",
        "name": name,
        "control_type": control_type,
        "auto_id": auto_id,
        "class_name": class_name or control_type,
        "enabled": True,
        "visible": True,
        "editable": editable,
        "interactable": interactable,
        "is_password": False,
        "source": "uia",
        "tree_path": tree_path or [],
        "bounding_box": bounding_box or {"x": 0, "y": 0, "w": 0, "h": 0},
    }


def _strip_comments(text: str) -> str:
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        lines.append(line)
    return "\n".join(lines)
